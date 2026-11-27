from pathlib import Path

from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.node_parser import (
    HierarchicalNodeParser,
    SemanticSplitterNodeParser,
    SentenceSplitter,
    SentenceWindowNodeParser,
)
from llama_index.core.schema import BaseNode
from llama_index.core.storage.docstore import SimpleDocumentStore
from llama_index.vector_stores.qdrant import QdrantVectorStore
from qdrant_client import QdrantClient

from ..config import get_settings
from .config import RagConfig
from .settings import init_llama_settings

COLLECTION = "chunks"


class IndexManager:
    def __init__(self, cfg: RagConfig):
        init_llama_settings()
        self.cfg = cfg
        s = get_settings()
        if s.qdrant_url:
            self.qdrant = QdrantClient(url=s.qdrant_url)
        else:
            self.qdrant = QdrantClient(path=s.qdrant_path)
        self.vector_store = QdrantVectorStore(client=self.qdrant, collection_name=COLLECTION)
        docstore_path = Path(s.storage_dir) / "docstore.json"
        if docstore_path.exists():
            self.docstore = SimpleDocumentStore.from_persist_path(str(docstore_path))
        else:
            self.docstore = SimpleDocumentStore()
        self._docstore_path = docstore_path
        self.storage_context = StorageContext.from_defaults(
            vector_store=self.vector_store, docstore=self.docstore
        )
        self.index = VectorStoreIndex(
            [], storage_context=self.storage_context, embed_model=self._embed_model()
        )

    def _embed_model(self):
        from llama_index.core import Settings

        return Settings.embed_model

    def node_parser(self):
        cfg = self.cfg
        if cfg.split_type == "hierarchical":
            return HierarchicalNodeParser.from_defaults(chunk_sizes=cfg.chunk_sizes)
        if cfg.split_type == "semantic":
            return SemanticSplitterNodeParser(
                embed_model=self._embed_model(),
                breakpoint_percentile_threshold=cfg.breakpoint_percentile_threshold,
            )
        if cfg.split_type == "sentence_window":
            return SentenceWindowNodeParser.from_defaults(
                window_size=cfg.window_size,
                window_metadata_key="window",
                original_text_metadata_key="original_text",
            )
        return SentenceSplitter(chunk_size=cfg.chunk_size, chunk_overlap=cfg.chunk_overlap)

    def all_nodes(self) -> list[BaseNode]:
        return list(self.docstore.docs.values())

    def add_nodes(self, nodes: list[BaseNode]):
        if not nodes:
            return
        self.index.insert_nodes(nodes)
        self.docstore.add_documents(nodes)
        self.docstore.persist(str(self._docstore_path))

    def delete_document(self, doc_id: str):
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        try:
            self.qdrant.delete(
                collection_name=COLLECTION,
                points_selector=Filter(
                    must=[FieldCondition(key="kb_doc", match=MatchValue(value=doc_id))]
                ),
            )
        except Exception:
            pass
        for node_id, node in list(self.docstore.docs.items()):
            if node.metadata.get("kb_doc") == doc_id:
                self.docstore.delete_document(node_id)
        self.docstore.persist(str(self._docstore_path))

    def get_node(self, chunk_id: str) -> BaseNode | None:
        return self.docstore.get_node(chunk_id, raise_error=False)
