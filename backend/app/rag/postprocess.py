from typing import Optional

from llama_index.core.postprocessor import LongContextReorder, MetadataReplacementPostProcessor
from llama_index.core.postprocessor.types import BaseNodePostprocessor
from llama_index.core.schema import NodeWithScore, QueryBundle

from ..rerank import rerank as do_rerank
from .config import RagConfig


class RerankPostprocessor(BaseNodePostprocessor):
    top_n: int = 8
    mode: str = "http"

    def _postprocess_nodes(
        self, nodes: list[NodeWithScore], query_bundle: Optional[QueryBundle] = None
    ) -> list[NodeWithScore]:
        if not nodes:
            return nodes
        query = query_bundle.query_str if query_bundle else ""
        pairs = do_rerank(
            query, [n.node.get_content() for n in nodes], mode=self.mode, top_n=self.top_n
        )
        if pairs is None:
            return nodes[: self.top_n]
        out = []
        for idx, score in sorted(pairs, key=lambda x: x[1], reverse=True)[: self.top_n]:
            out.append(NodeWithScore(node=nodes[idx].node, score=score))
        return out


class ScoreCutoffPostprocessor(BaseNodePostprocessor):
    threshold: float = 0.0
    relative_gap: float = 0.0

    def _postprocess_nodes(
        self, nodes: list[NodeWithScore], query_bundle: Optional[QueryBundle] = None
    ) -> list[NodeWithScore]:
        if not nodes:
            return nodes
        nodes = sorted(nodes, key=lambda n: n.score or 0.0, reverse=True)
        top = nodes[0].score or 0.0
        out = []
        for n in nodes:
            s = n.score or 0.0
            if s < self.threshold:
                continue
            if self.relative_gap > 0 and top > 0 and (top - s) / abs(top) > self.relative_gap:
                continue
            out.append(n)
        return out


def build_postprocessors(cfg: RagConfig) -> list[BaseNodePostprocessor]:
    pps: list[BaseNodePostprocessor] = []
    if cfg.split_type == "sentence_window":
        pps.append(MetadataReplacementPostProcessor(target_metadata_key="window"))
    if cfg.long_context_reorder:
        pps.append(LongContextReorder())
    if cfg.rerank_enabled:
        pps.append(RerankPostprocessor(top_n=cfg.rerank_top_n, mode=cfg.rerank_type))
    if cfg.score_threshold > 0 or cfg.relative_score_gap > 0:
        pps.append(
            ScoreCutoffPostprocessor(
                threshold=cfg.score_threshold, relative_gap=cfg.relative_score_gap
            )
        )
    return pps
