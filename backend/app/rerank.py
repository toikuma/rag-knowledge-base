import httpx
from .config import get_settings


def rerank(query: str, texts: list[str]) -> list[tuple[int, float]] | None:
    settings = get_settings()
    if not settings.rerank_base_url or not settings.rerank_api_key:
        return None
    with httpx.Client(timeout=60, trust_env=False) as client:
        resp = client.post(
            f"{settings.rerank_base_url.rstrip('/')}/rerank",
            headers={"Authorization": f"Bearer {settings.rerank_api_key}"},
            json={"model": settings.rerank_model, "query": query,
                  "documents": texts, "top_n": len(texts)})
        resp.raise_for_status()
        results = resp.json().get("results", [])
    return [(r["index"], float(r["relevance_score"])) for r in results]
