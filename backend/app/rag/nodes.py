import json
from collections import Counter

from llama_index.core import Document

from ..models import Chunk, ChunkPosition, ParsedDocument


def _norm_positions(block, page_sizes: dict) -> list[ChunkPosition]:
    if len(block.bbox) != 4:
        return []
    page = page_sizes.get(block.page_idx)
    if not page or page.width <= 0 or page.height <= 0:
        return []
    x0, y0, x1, y1 = block.bbox
    return [
        ChunkPosition(
            page_idx=block.page_idx,
            bbox=[
                max(0.0, x0 / page.width),
                max(0.0, y0 / page.height),
                min(1.0, x1 / page.width),
                min(1.0, y1 / page.height),
            ],
        )
    ]


def parsed_to_documents(parsed: ParsedDocument, doc_id: str, filename: str) -> list[Document]:
    page_sizes = {p.page_idx: p for p in parsed.pages}
    texts = [b.text.strip() for b in parsed.blocks if b.text.strip()]
    freq = Counter(texts)
    noise_threshold = max(3, len(parsed.pages) // 2)
    noise = {t for t, c in freq.items() if c >= noise_threshold and len(t) < 120}

    docs = []
    headings: list[str] = []
    for idx, block in enumerate(parsed.blocks):
        text = block.text.strip()
        if not text or text in noise:
            continue
        if block.type == "title":
            level = max(1, block.level)
            headings = headings[: level - 1]
            while len(headings) < level - 1:
                headings.append("")
            headings.append(text)
        current = [h for h in headings if h]
        positions = _norm_positions(block, page_sizes)
        metadata = {
            "kb_doc": doc_id,
            "filename": filename,
            "page_idx": block.page_idx,
            "positions": json.dumps([p.model_dump() for p in positions], ensure_ascii=False),
            "headings": json.dumps(current, ensure_ascii=False),
            "block_type": block.type,
            "level": block.level,
            "block_idx": idx,
        }
        content = (" > ".join(current) + "\n" + text) if current and block.type != "title" else text
        docs.append(Document(id_=f"{doc_id}:b{idx}", text=content, metadata=metadata))
    return docs


def node_to_chunk(node, seq: int, parent_text: str | None = None) -> Chunk:
    md = node.metadata
    positions = [ChunkPosition(**p) for p in json.loads(md.get("positions", "[]"))]
    first_page = positions[0].page_idx if positions else md.get("page_idx", 0)
    page_bboxes = [p.bbox for p in positions if p.page_idx == first_page]
    return Chunk(
        chunk_id=node.node_id,
        doc_id=md["kb_doc"],
        filename=md["filename"],
        seq=seq,
        text=node.get_content(),
        parent_id=f"{md['kb_doc']}:b{md.get('block_idx', 0)}",
        parent_text=parent_text if parent_text is not None else node.get_content(),
        page_idx=first_page,
        bboxes=page_bboxes,
        positions=positions,
        headings=json.loads(md.get("headings", "[]")),
        token_count=0,
    )
