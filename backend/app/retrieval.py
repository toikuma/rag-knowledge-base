from .bm25 import bm25_index
from .config import get_settings
from .embedding import embed_query
from .models import Chunk
from .rerank import rerank
from .storage import storage
from .vectorstore import vectorstore

RRF_K = 60


def reciprocal_rank_fusion(rankings: list[list[tuple[str, float]]],
                           weights: list[float]) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking, weight in zip(rankings, weights):
        for rank, (chunk_id, _) in enumerate(ranking):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (RRF_K + rank + 1)
    return scores


def hybrid_retrieve(question: str, doc_ids: list[str] | None = None) -> list[tuple[Chunk, float]]:
    settings = get_settings()
    vector_hits = vectorstore.search(embed_query(question),
                                     settings.vector_top_k, doc_ids)
    bm25_hits = bm25_index.search(question, settings.bm25_top_k,
                                  set(doc_ids) if doc_ids else None)
    fused = reciprocal_rank_fusion([vector_hits, bm25_hits], [0.7, 0.3])
    ranked_ids = sorted(fused, key=fused.get, reverse=True)
    candidates = ranked_ids[:max(settings.vector_top_k, settings.final_top_k)]

    chunks = {c.chunk_id: c for c in storage.all_chunks()}
    ordered = [(chunks[cid], fused[cid]) for cid in candidates if cid in chunks]
    if not ordered:
        return []

    rerank_input = ordered[:settings.vector_top_k]
    try:
        reranked = rerank(question, [c.text for c, _ in rerank_input])
    except Exception:
        reranked = None
    if reranked is not None:
        result = []
        for idx, score in sorted(reranked, key=lambda x: x[1], reverse=True):
            if score < settings.rerank_score_threshold:
                continue
            result.append((rerank_input[idx][0], score))
            if len(result) >= settings.final_top_k:
                break
        return result
    return ordered[:settings.final_top_k]
