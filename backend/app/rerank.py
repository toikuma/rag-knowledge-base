import json
import math
import re
import time

import httpx

from .config import get_settings


def rerank_http(query: str, texts: list[str]) -> list[tuple[int, float]] | None:
    settings = get_settings()
    if not settings.rerank_base_url:
        return None
    has_key = bool(settings.rerank_api_key) and not settings.rerank_api_key.startswith("your-")
    headers = {"Authorization": f"Bearer {settings.rerank_api_key}"} if has_key else {}
    with httpx.Client(timeout=60, trust_env=False) as client:
        resp = client.post(
            f"{settings.rerank_base_url.rstrip('/')}/rerank",
            headers=headers,
            json={
                "model": settings.rerank_model,
                "query": query,
                "documents": texts,
                "top_n": len(texts),
            },
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
    return [(r["index"], float(r["relevance_score"])) for r in results]


JEV_INSTRUCTIONS = (
    "Would this source excerpt be useful evidence for answering the original question? "
    "It may establish the requested fact or identify an intermediate entity "
    "needed to connect evidence. "
    "Use the other excerpts as context but require support in THIS excerpt. "
    "Distinguish relevant evidence from incidental keyword overlap and unrelated content. "
    "Judge usefulness, not whether this excerpt alone answers everything."
)
JEV_CRITERIA = {
    "true": "The excerpt supplies a fact needed to answer the question "
    "or a necessary intermediate link.",
    "false": "The excerpt only shares a topic or keyword and does not supply a needed fact.",
}


def _tok_len(enc, obj) -> int:
    return len(enc.encode(json.dumps(obj, ensure_ascii=False), disallowed_special=()))


def rerank_jev(query: str, texts: list[str]) -> list[tuple[int, float]] | None:
    settings = get_settings()
    if not settings.jev_base_url or not settings.jev_api_key:
        return None
    import tiktoken

    enc = tiktoken.get_encoding("cl100k_base")
    state = {
        "question": query,
        "candidate_graph": "\n".join(f"[{i}] {t}" for i, t in enumerate(texts)),
    }
    questions = {
        f"r{i}": {
            "type": "noul",
            "instructions": JEV_INSTRUCTIONS + f"\nTarget excerpt [{i}]: {t}",
            "criteria": dict(JEV_CRITERIA),
        }
        for i, t in enumerate(texts)
    }
    state_tokens = _tok_len(enc, state)
    batches, current = [], {}
    used = state_tokens + 1024
    for key, q in questions.items():
        cost = _tok_len(enc, {key: q}) + 16
        if current and used + cost > settings.jev_batch_tokens:
            batches.append(current)
            current = {}
            used = state_tokens + 1024
        current[key] = q
        used += cost
    if current:
        batches.append(current)
    payloads = [{"model": settings.jev_model, "state": state, "questions": b} for b in batches]

    headers = {
        "Authorization": f"Bearer {settings.jev_api_key}",
        "Content-Type": "application/json",
    }
    scores: dict[str, float] = {}
    with httpx.Client(timeout=120, trust_env=False) as client:
        for payload in payloads:
            result = None
            for attempt in range(3):
                try:
                    resp = client.post(
                        settings.jev_base_url.rstrip("/") + "/systemone",
                        json=payload,
                        headers=headers,
                    )
                    if resp.status_code in {429, 500, 502, 503, 504, 529} and attempt < 2:
                        time.sleep(2**attempt)
                        continue
                    resp.raise_for_status()
                    result = resp.json()
                    break
                except (httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError):
                    if attempt < 2:
                        time.sleep(2**attempt)
            if result is None:
                continue
            answers = result.get("answers", {})
            for key, answer in answers.items():
                value = answer.get("noul") if isinstance(answer, dict) else None
                if (
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and math.isfinite(value)
                    and 0 <= value <= 1
                ):
                    scores[key] = float(value)
    pairs = []
    for key, score in scores.items():
        m = re.match(r"r(\d+)$", key)
        if m:
            pairs.append((int(m.group(1)), score))
    return pairs if pairs else None


LLM_RERANK_PROMPT = """I will provide you with a question and a set of document excerpts. \
Select exactly {top_n} excerpts most useful for answering the question.

Return a JSON object with "thought_process" (brief reasoning) and "useful_documents" \
(an array of the excerpt numbers, most useful first, as integers). \
Use only the supplied excerpt numbers.

Question:
{question}

Document excerpts:
{documents}
"""


def rerank_llm(query: str, texts: list[str], top_n: int = 8) -> list[tuple[int, float]] | None:
    settings = get_settings()
    if not settings.llm_api_key or settings.llm_api_key.startswith("your-"):
        return None
    documents = "\n".join(f"[{i}] {t}" for i, t in enumerate(texts))
    prompt = LLM_RERANK_PROMPT.format(
        top_n=min(top_n, len(texts)), question=query, documents=documents
    )
    with httpx.Client(timeout=120, trust_env=False) as client:
        resp = client.post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json={
                "model": settings.llm_model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", content, re.DOTALL)
    if not m:
        return None
    data = json.loads(m.group(0))
    indices = data.get("useful_documents") or data.get("useful_docs") or []
    pairs = []
    n = len(indices)
    for rank, idx in enumerate(indices):
        idx = int(idx)
        if 0 <= idx < len(texts):
            pairs.append((idx, float(n - rank)))
    return pairs if pairs else None


def rerank(
    query: str, texts: list[str], mode: str = "http", top_n: int = 8
) -> list[tuple[int, float]] | None:
    if mode == "jev":
        return rerank_jev(query, texts)
    if mode == "llm":
        return rerank_llm(query, texts, top_n)
    return rerank_http(query, texts)
