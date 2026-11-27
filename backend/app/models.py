from typing import Literal

from pydantic import BaseModel, Field


class PageInfo(BaseModel):
    page_idx: int
    width: float
    height: float


class Block(BaseModel):
    type: Literal["title", "text", "table", "image", "equation"]
    text: str
    page_idx: int
    bbox: list[float] = Field(default_factory=list)
    level: int = 0
    bboxes: list[dict] = Field(default_factory=list)


class ParsedDocument(BaseModel):
    markdown: str = ""
    blocks: list[Block] = Field(default_factory=list)
    pages: list[PageInfo] = Field(default_factory=list)


class ChunkPosition(BaseModel):
    page_idx: int
    bbox: list[float]


class Chunk(BaseModel):
    chunk_id: str
    doc_id: str
    filename: str
    seq: int
    text: str
    parent_id: str
    parent_text: str
    page_idx: int
    bboxes: list[list[float]] = Field(default_factory=list)
    positions: list[ChunkPosition] = Field(default_factory=list)
    headings: list[str] = Field(default_factory=list)
    token_count: int = 0


class DocumentMeta(BaseModel):
    doc_id: str
    filename: str
    status: Literal["processing", "ready", "error"] = "processing"
    parser: str = "mineru"
    chunk_count: int = 0
    page_count: int = 0
    error: str = ""
    created_at: str = ""


class Citation(BaseModel):
    id: int
    chunk_id: str
    doc_id: str
    filename: str
    page_idx: int
    bboxes: list[list[float]] = Field(default_factory=list)
    text: str
    score: float = 0.0


class ChatRequest(BaseModel):
    question: str
    doc_ids: list[str] | None = None


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation] = Field(default_factory=list)
