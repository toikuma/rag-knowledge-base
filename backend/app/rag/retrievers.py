from llama_index.core.retrievers import QueryFusionRetriever, VectorIndexRetriever
from llama_index.core.retrievers.fusion_retriever import FUSION_MODES
from llama_index.core.vector_stores import FilterOperator, MetadataFilter, MetadataFilters
from llama_index.core.vector_stores.types import VectorStoreQueryMode

from .bm25 import JiebaBM25Retriever
from .config import RagConfig

FUSION_MODE_MAP = {
    "relative_score": FUSION_MODES.RELATIVE_SCORE,
    "reciprocal_rank": FUSION_MODES.RECIPROCAL_RANK,
    "dist_based_score": FUSION_MODES.DIST_BASED_SCORE,
    "simple": FUSION_MODES.SIMPLE,
}


def build_retriever(index, all_nodes, cfg: RagConfig, doc_ids: list[str] | None):
    filters = None
    if doc_ids:
        filters = MetadataFilters(
            filters=[MetadataFilter(key="kb_doc", value=doc_ids, operator=FilterOperator.IN)]
        )
    vector_r = VectorIndexRetriever(
        index=index,
        similarity_top_k=cfg.similarity_top_k,
        filters=filters,
        vector_store_query_mode=(
            VectorStoreQueryMode.MMR if cfg.enable_mmr else VectorStoreQueryMode.DEFAULT
        ),
    )
    if cfg.retriever == "vector":
        return vector_r
    bm25_r = JiebaBM25Retriever(all_nodes, similarity_top_k=cfg.similarity_top_k, doc_ids=doc_ids)
    if cfg.retriever == "bm25":
        return bm25_r
    return QueryFusionRetriever(
        retrievers=[vector_r, bm25_r],
        mode=FUSION_MODE_MAP.get(cfg.fusion_mode, FUSION_MODES.RELATIVE_SCORE),
        retriever_weights=[cfg.vector_weight, cfg.bm25_weight],
        similarity_top_k=cfg.similarity_top_k,
        num_queries=cfg.num_queries if cfg.enable_query_expansion else 1,
        use_async=False,
    )
