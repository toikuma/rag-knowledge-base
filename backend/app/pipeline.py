import logging
from .bm25 import bm25_index
from .chunking import chunk_document
from .embedding import embed_texts
from .models import DocumentMeta
from .parsers import get_parser
from .storage import storage
from .vectorstore import vectorstore

logger = logging.getLogger(__name__)


def process_document(doc_id: str):
    meta = storage.load_meta(doc_id)
    try:
        if (storage.doc_dir(doc_id) / "parsed.json").exists():
            parsed = storage.load_parsed(doc_id)
        else:
            parser = get_parser(meta.parser)
            parsed = parser.parse(storage.pdf_path(doc_id))
            storage.save_parsed(doc_id, parsed)
        chunks = chunk_document(parsed, doc_id, meta.filename)
        if not chunks:
            raise RuntimeError("解析结果为空，未能生成任何文本块")
        storage.save_chunks(doc_id, chunks)
        vectors = embed_texts([c.text for c in chunks])
        vectorstore.upsert(chunks, vectors)
        meta.chunk_count = len(chunks)
        meta.page_count = len(parsed.pages)
        meta.status = "ready"
        storage.save_meta(meta)
        bm25_index.rebuild(storage.all_chunks())
    except Exception as e:
        logger.exception("document processing failed: %s", doc_id)
        meta.status = "error"
        meta.error = str(e)
        storage.save_meta(meta)


def delete_document(doc_id: str):
    vectorstore.delete_doc(doc_id)
    storage.delete_doc(doc_id)
    bm25_index.rebuild(storage.all_chunks())
