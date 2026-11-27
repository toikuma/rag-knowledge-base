from llama_index.core.schema import QueryBundle

from ..models import Chunk
from ..storage import storage
from .config import load_rag_config
from .indexing import IndexManager
from .nodes import node_to_chunk, parsed_to_documents
from .postprocess import build_postprocessors
from .query_transform import transform_query
from .retrievers import build_retriever


class RagEngine:
    def __init__(self):
        self.cfg = load_rag_config()
        self.manager = IndexManager(self.cfg)
        self._parsed_cache = {}

    def _parent_text(self, doc_id: str, block_idx: int) -> str:
        if doc_id not in self._parsed_cache:
            self._parsed_cache[doc_id] = storage.load_parsed(doc_id)
        parsed = self._parsed_cache[doc_id]
        if 0 <= block_idx < len(parsed.blocks):
            return parsed.blocks[block_idx].text
        return ""

    def index_document(self, doc_id: str) -> int:
        meta = storage.load_meta(doc_id)
        parsed = storage.load_parsed(doc_id)
        self._parsed_cache[doc_id] = parsed
        docs = parsed_to_documents(parsed, doc_id, meta.filename)
        parser = self.manager.node_parser()
        nodes = parser.get_nodes_from_documents(docs)
        for n in nodes:
            n.metadata.setdefault("kb_doc", doc_id)
        self.manager.add_nodes(nodes)
        chunks = []
        for i, n in enumerate(nodes):
            block_idx = n.metadata.get("block_idx", 0)
            chunks.append(node_to_chunk(n, i, parent_text=self._parent_text(doc_id, block_idx)))
        storage.save_chunks(doc_id, chunks)
        return len(chunks)

    def delete_document(self, doc_id: str):
        self.manager.delete_document(doc_id)
        self._parsed_cache.pop(doc_id, None)

    def retrieve(
        self, question: str, doc_ids: list[str] | None = None
    ) -> list[tuple[Chunk, float]]:
        query = transform_query(question, self.cfg)
        retriever = build_retriever(self.manager.index, self.manager.all_nodes(), self.cfg, doc_ids)
        nodes = retriever.retrieve(query)
        for pp in build_postprocessors(self.cfg):
            nodes = pp.postprocess_nodes(nodes, query_bundle=QueryBundle(query))
        results = []
        for i, n in enumerate(nodes):
            md = n.node.metadata
            parent_text = self._parent_text(md["kb_doc"], md.get("block_idx", 0))
            results.append(
                (node_to_chunk(n.node, i, parent_text=parent_text), float(n.score or 0.0))
            )
        return results


_engine = None


def get_engine() -> RagEngine:
    global _engine
    if _engine is None:
        _engine = RagEngine()
    return _engine
