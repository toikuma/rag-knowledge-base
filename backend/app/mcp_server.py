from mcp.server.fastmcp import FastMCP

from .config import get_settings
from .rag.engine import get_engine
from .s3store import document_url
from .storage import storage

mcp = FastMCP("rag-knowledge-base", streamable_http_path="/")


def chunk_payload(chunk, score: float | None = None) -> dict:
    payload = {
        "chunk_id": chunk.chunk_id,
        "doc_id": chunk.doc_id,
        "filename": chunk.filename,
        "text": chunk.text,
        "parent_text": chunk.parent_text,
        "page_idx": chunk.page_idx,
        "bboxes": chunk.bboxes,
        "pdf_url": document_url(chunk.doc_id),
    }
    if score is not None:
        payload["score"] = score
    return payload


@mcp.tool()
def list_documents() -> list[dict]:
    """列出知识库中的所有文档，返回doc_id、文件名、状态、页数与切块数。"""
    return [m.model_dump() for m in storage.list_docs()]


@mcp.tool()
def search_knowledge(query: str, doc_ids: list[str] | None = None, top_k: int = 8) -> list[dict]:
    """在知识库中检索与问题相关的文档片段（向量+BM25混合检索+RRF融合）。
    每个结果包含文本、来源页码page_idx（0起）、归一化bboxes坐标和可渲染的pdf_url。"""
    hits = get_engine().retrieve(query, doc_ids)[:top_k]
    return [chunk_payload(chunk, score) for chunk, score in hits]


@mcp.tool()
def get_document_url(doc_id: str, expires: int = 3600) -> dict:
    """获取文档PDF的访问地址（MinIO预签名URL或本服务文件地址），供外部服务渲染PDF。
    预签名URL有过期时间，expires单位为秒。"""
    storage.load_meta(doc_id)
    return {"doc_id": doc_id, "url": document_url(doc_id, expires), "expires": expires}


@mcp.tool()
def get_citation(chunk_id: str) -> dict:
    """根据chunk_id获取完整引用数据包：pdf_url + page_idx + bboxes + 原文文本，
    外部服务可直接用PDF.js加载pdf_url并按bbox高亮（left=x0*页宽, top=y0*页高）。"""
    for meta in storage.list_docs():
        if meta.status != "ready":
            continue
        for chunk in storage.load_chunks(meta.doc_id):
            if chunk.chunk_id == chunk_id:
                return chunk_payload(chunk)
    raise ValueError(f"chunk不存在: {chunk_id}")


def http_app():
    app = mcp.streamable_http_app()
    api_key = get_settings().mcp_api_key
    if not api_key:
        return app

    async def guarded(scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            if headers.get(b"authorization", b"").decode() != f"Bearer {api_key}":
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await send({"type": "http.response.body", "body": b'{"error":"unauthorized"}'})
                return
        await app(scope, receive, send)

    return guarded


if __name__ == "__main__":
    mcp.run()
