import tiktoken
from .config import get_settings
from .models import Block, Chunk, ChunkPosition, ParsedDocument

_enc = tiktoken.get_encoding("cl100k_base")


def num_tokens(text: str) -> int:
    return len(_enc.encode(text))


def split_text(text: str, max_tokens: int, overlap: int) -> list[str]:
    if not text.strip():
        return []
    if num_tokens(text) <= max_tokens:
        return [text]
    pieces: list[str] = []
    for sep in ["\n\n", "\n", "。", "；", "，", " "]:
        if sep not in text:
            continue
        buf = ""
        for seg in text.split(sep):
            candidate = buf + sep + seg if buf else seg
            if num_tokens(candidate) > max_tokens and buf:
                pieces.append(buf)
                buf = seg
            else:
                buf = candidate
        if buf:
            pieces.append(buf)
        break
    if not pieces:
        tokens = _enc.encode(text)
        pieces = [_enc.decode(tokens[i:i + max_tokens])
                  for i in range(0, len(tokens), max_tokens)]
        return [p for p in pieces if p.strip()]
    result: list[str] = []
    for p in pieces:
        if num_tokens(p) > max_tokens:
            result.extend(split_text(p, max_tokens, 0))
        else:
            result.append(p)
    if overlap > 0:
        overlapped = [result[0]]
        for i in range(1, len(result)):
            prev_tokens = _enc.encode(result[i - 1])
            overlapped.append(_enc.decode(prev_tokens[-overlap:]) + result[i])
        result = overlapped
    return [p for p in result if p.strip()]


def chunk_document(parsed: ParsedDocument, doc_id: str, filename: str) -> list[Chunk]:
    settings = get_settings()
    page_sizes = {p.page_idx: p for p in parsed.pages}
    chunks: list[Chunk] = []
    headings: list[str] = []
    parent_blocks: list[Block] = []
    parent_headings: list[str] = []
    seq = 0
    parent_seq = 0

    def norm_bbox(block: Block) -> ChunkPosition | None:
        if len(block.bbox) != 4:
            return None
        page = page_sizes.get(block.page_idx)
        if not page or page.width <= 0 or page.height <= 0:
            return None
        x0, y0, x1, y1 = block.bbox
        return ChunkPosition(page_idx=block.page_idx, bbox=[
            max(0.0, x0 / page.width), max(0.0, y0 / page.height),
            min(1.0, x1 / page.width), min(1.0, y1 / page.height)])

    def flush_parent():
        nonlocal seq, parent_seq, parent_blocks, parent_headings
        if not parent_blocks:
            return
        parent_id = f"{doc_id}:p{parent_seq}"
        parent_seq += 1
        parent_text = "\n\n".join(b.text for b in parent_blocks if b.text.strip())
        if not parent_text.strip():
            parent_blocks = []
            return
        child_units: list[list[Block]] = []
        buf: list[Block] = []
        buf_tokens = 0
        for b in parent_blocks:
            t = num_tokens(b.text)
            if t > settings.child_chunk_tokens:
                if buf:
                    child_units.append(buf)
                    buf, buf_tokens = [], 0
                for piece in split_text(b.text, settings.child_chunk_tokens,
                                        settings.chunk_overlap_tokens):
                    child_units.append([Block(type=b.type, text=piece,
                                              page_idx=b.page_idx, bbox=b.bbox)])
            elif buf_tokens + t > settings.child_chunk_tokens and buf:
                child_units.append(buf)
                buf, buf_tokens = [b], t
            else:
                buf.append(b)
                buf_tokens += t
        if buf:
            child_units.append(buf)
        heading_prefix = " > ".join(parent_headings)
        for unit in child_units:
            text = "\n\n".join(b.text for b in unit if b.text.strip()
                               and not (b.type == "title" and b.text.strip() in heading_prefix))
            if not text.strip():
                continue
            positions = [p for p in (norm_bbox(b) for b in unit) if p]
            first_page = positions[0].page_idx if positions else unit[0].page_idx
            page_bboxes = [p.bbox for p in positions if p.page_idx == first_page]
            chunks.append(Chunk(
                chunk_id=f"{doc_id}:{seq}", doc_id=doc_id, filename=filename,
                seq=seq,
                text=(heading_prefix + "\n" + text) if heading_prefix else text,
                parent_id=parent_id, parent_text=parent_text,
                page_idx=first_page, bboxes=page_bboxes, positions=positions,
                headings=list(parent_headings), token_count=num_tokens(text)))
            seq += 1
        parent_blocks = []
        parent_headings = []

    parent_tokens = 0
    for block in parsed.blocks:
        if not block.text.strip():
            continue
        if block.type == "title":
            level = max(1, block.level)
            if parent_blocks and (level <= 2 or
                                  parent_tokens >= settings.parent_chunk_tokens):
                flush_parent()
                parent_tokens = 0
            headings = headings[:level - 1]
            while len(headings) < level - 1:
                headings.append("")
            headings.append(block.text.strip())
            if not parent_blocks:
                parent_headings = [h for h in headings if h]
        parent_blocks.append(block)
        parent_tokens += num_tokens(block.text)
        if parent_tokens >= settings.parent_chunk_tokens * 1.5:
            flush_parent()
            parent_tokens = 0
    flush_parent()
    return chunks
