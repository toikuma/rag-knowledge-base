import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from .chat import answer_question
from .config import get_settings
from .models import ChatRequest, ChatResponse, DocumentMeta
from .pipeline import delete_document, process_document
from .s3store import document_url, get_s3store, migrate_local_files
from .storage import storage

from .mcp_server import http_app as mcp_http_app
from .mcp_server import mcp as mcp_instance


@asynccontextmanager
async def lifespan(_: FastAPI):
    base = storage.root / "documents"
    if base.exists():
        try:
            migrate_local_files([d for d in base.iterdir() if d.is_dir()])
        except Exception:
            import logging
            logging.getLogger(__name__).warning("s3 migration skipped", exc_info=True)
    async with mcp_instance.session_manager.run():
        yield


app = FastAPI(title="RAG Knowledge Base", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])


@app.post("/api/documents")
def upload_document(background_tasks: BackgroundTasks, file: UploadFile = File(...),
                    parser: str | None = None):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "仅支持PDF文件")
    doc_id = uuid.uuid4().hex[:12]
    data = file.file.read()
    storage.save_pdf(doc_id, data)
    try:
        get_s3store().upload_pdf(doc_id, data)
    except Exception:
        import logging
        logging.getLogger(__name__).warning("s3 upload failed, local only", exc_info=True)
    meta = DocumentMeta(doc_id=doc_id, filename=file.filename,
                        parser=parser or get_settings().parser_default,
                        created_at=datetime.now(timezone.utc).isoformat())
    storage.save_meta(meta)
    background_tasks.add_task(process_document, doc_id)
    return {"doc_id": doc_id, "status": "processing"}


@app.get("/api/documents")
def list_documents() -> list[DocumentMeta]:
    return storage.list_docs()


@app.delete("/api/documents/{doc_id}")
def remove_document(doc_id: str):
    storage.load_meta(doc_id)
    delete_document(doc_id)
    return {"ok": True}


@app.post("/api/documents/{doc_id}/retry")
def retry_document(doc_id: str, background_tasks: BackgroundTasks):
    meta = storage.load_meta(doc_id)
    meta.status = "processing"
    meta.error = ""
    storage.save_meta(meta)
    background_tasks.add_task(process_document, doc_id)
    return {"doc_id": doc_id, "status": "processing"}


@app.get("/api/documents/{doc_id}/url")
def get_document_url(doc_id: str, expires: int = 3600):
    storage.load_meta(doc_id)
    return {"url": document_url(doc_id, expires)}


@app.get("/api/documents/{doc_id}/file")
def get_pdf(doc_id: str):
    path = storage.pdf_path(doc_id)
    if not path.exists():
        raise HTTPException(404, "文件不存在")
    return FileResponse(path, media_type="application/pdf")


@app.post("/api/chat")
def chat(req: ChatRequest) -> ChatResponse:
    try:
        answer, citations = answer_question(req.question, req.doc_ids)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return ChatResponse(answer=answer, citations=citations)


_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
app.mount("/mcp", mcp_http_app(), name="mcp")
if _dist.exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
