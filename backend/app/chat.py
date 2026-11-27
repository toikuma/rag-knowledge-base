import re

import httpx

from .config import get_settings
from .models import Chunk, Citation
from .rag.engine import get_engine

SYSTEM_PROMPT = (
    "你是知识库问答助手。仅根据下面提供的参考片段回答用户问题。\n"
    "规则：\n"
    "1. 每个参考片段以 [n] 编号开头，回答中引用其内容时必须在对应语句后标注 [n]。\n"
    '2. 如果参考片段无法回答问题，明确说明"根据现有资料无法回答"，不要编造。\n'
    "3. 回答使用中文，简洁准确，不要在末尾单独罗列来源列表。"
)


def build_context(hits: list[tuple[Chunk, float]]) -> tuple[str, list[Citation]]:
    seen_parents: dict[str, int] = {}
    lines = []
    citations: list[Citation] = []
    for chunk, score in hits:
        if chunk.parent_id in seen_parents:
            continue
        seen_parents[chunk.parent_id] = len(citations) + 1
        n = len(citations) + 1
        header = f"[{n}] 来源《{chunk.filename}》第{chunk.page_idx + 1}页"
        lines.append(f"{header}\n{chunk.parent_text}")
        citations.append(
            Citation(
                id=n,
                chunk_id=chunk.chunk_id,
                doc_id=chunk.doc_id,
                filename=chunk.filename,
                page_idx=chunk.page_idx,
                bboxes=chunk.bboxes,
                text=chunk.text,
                score=score,
            )
        )
    return "\n\n".join(lines), citations


def answer_question(question: str, doc_ids: list[str] | None) -> tuple[str, list[Citation]]:
    settings = get_settings()
    hits = get_engine().retrieve(question, doc_ids)
    if not hits:
        return "知识库中未检索到相关内容，请先上传文档或换个问题。", []
    context, citations = build_context(hits)
    if not settings.llm_api_key or settings.llm_api_key.startswith("your-"):
        return "（未配置 LLM_API_KEY，以下为检索到的相关片段，点击编号可查看原文）\n\n" + "\n".join(
            f"[{c.id}] 《{c.filename}》第{c.page_idx + 1}页" for c in citations
        ), citations
    with httpx.Client(timeout=180, trust_env=False) as client:
        resp = client.post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json={
                "model": settings.llm_model,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"参考片段：\n{context}\n\n用户问题：{question}"},
                ],
            },
        )
        resp.raise_for_status()
        answer = resp.json()["choices"][0]["message"]["content"]
    used = {int(m) for m in re.findall(r"\[(\d+)\]", answer)}
    filtered = [c for c in citations if c.id in used] or citations
    return answer, filtered
