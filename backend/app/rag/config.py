import tomllib
from pathlib import Path


class RagConfig:
    def __init__(self, path: str | None = None):
        p = Path(path or Path(__file__).resolve().parent.parent.parent / "rag_config.toml")
        with open(p, "rb") as f:
            data = tomllib.load(f)
        chunk = data.get("chunk", {})
        self.split_type = chunk.get("split_type", "sentence")
        self.chunk_size = chunk.get("chunk_size", 512)
        self.chunk_overlap = chunk.get("chunk_overlap", 50)
        self.chunk_sizes = chunk.get("chunk_sizes", [2048, 512, 128])
        self.window_size = chunk.get("window_size", 3)
        self.breakpoint_percentile_threshold = chunk.get("breakpoint_percentile_threshold", 95)

        r = data.get("retrieval", {})
        self.retriever = r.get("retriever", "fusion")
        self.fusion_mode = r.get("fusion_mode", "relative_score")
        self.vector_weight = r.get("vector_weight", 0.3)
        self.bm25_weight = r.get("bm25_weight", 0.7)
        self.similarity_top_k = r.get("similarity_top_k", 20)
        self.enable_mmr = r.get("enable_mmr", False)
        self.enable_query_expansion = r.get("enable_query_expansion", False)
        self.num_queries = r.get("num_queries", 4)

        pp = data.get("postprocess", {})
        self.rerank_enabled = pp.get("rerank_enabled", False)
        self.rerank_type = pp.get("rerank_type", "http")  # http / jev / llm
        self.rerank_top_n = pp.get("rerank_top_n", 8)
        self.score_threshold = pp.get("score_threshold", 0.0)
        self.relative_score_gap = pp.get("relative_score_gap", 0.0)
        self.long_context_reorder = pp.get("long_context_reorder", False)

        self.query_transform = data.get("query_transform", {}).get("type", "none")


def load_rag_config() -> RagConfig:
    return RagConfig()
