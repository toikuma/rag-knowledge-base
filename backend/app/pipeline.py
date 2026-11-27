import logging

from .parsers import get_parser
from .rag.engine import get_engine
from .s3store import get_s3store
from .storage import storage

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
        chunk_count = get_engine().index_document(doc_id)
        if chunk_count == 0:
            raise RuntimeError("解析结果为空，未能生成任何文本块")
        meta.chunk_count = chunk_count
        meta.page_count = len(parsed.pages)
        meta.status = "ready"
        storage.save_meta(meta)
    except Exception as e:
        logger.exception("document processing failed: %s", doc_id)
        meta.status = "error"
        meta.error = str(e)
        storage.save_meta(meta)


def delete_document(doc_id: str):
    get_engine().delete_document(doc_id)
    try:
        store = get_s3store()
        if store.enabled:
            store.client.delete_object(Bucket=store.bucket, Key=f"{doc_id}/source.pdf")
    except Exception:
        logger.warning("s3 delete failed for %s", doc_id)
    storage.delete_doc(doc_id)
