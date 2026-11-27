from typing import List

import jieba
from llama_index.core.base.base_retriever import BaseRetriever
from llama_index.core.schema import BaseNode, NodeWithScore, QueryBundle
from rank_bm25 import BM25Okapi


def tokenize(text: str) -> list[str]:
    return [t for t in jieba.lcut(text.lower()) if t.strip()]


class JiebaBM25Retriever(BaseRetriever):
    def __init__(
        self, nodes: List[BaseNode], similarity_top_k: int = 10, doc_ids: list[str] | None = None
    ):
        if doc_ids:
            nodes = [n for n in nodes if n.metadata.get("kb_doc") in set(doc_ids)]
        self._nodes = list(nodes)
        self._top_k = similarity_top_k
        corpus = [tokenize(n.get_content()) for n in self._nodes]
        self._bm25 = BM25Okapi(corpus) if corpus else None
        super().__init__()

    def _retrieve(self, query_bundle: QueryBundle) -> List[NodeWithScore]:
        if not self._bm25 or not self._nodes:
            return []
        scores = self._bm25.get_scores(tokenize(query_bundle.query_str))
        ranked = sorted(zip(self._nodes, scores), key=lambda x: x[1], reverse=True)
        results = []
        for node, score in ranked:
            if score <= 0:
                break
            results.append(NodeWithScore(node=node, score=float(score)))
            if len(results) >= self._top_k:
                break
        return results
