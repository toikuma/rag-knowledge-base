import json
import shutil
from pathlib import Path

from .config import get_settings
from .models import Chunk, DocumentMeta, ParsedDocument


class Storage:
    def __init__(self):
        self.root = Path(get_settings().storage_dir)
        self.root.mkdir(parents=True, exist_ok=True)

    def doc_dir(self, doc_id: str) -> Path:
        d = self.root / "documents" / doc_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save_pdf(self, doc_id: str, data: bytes) -> Path:
        p = self.doc_dir(doc_id) / "source.pdf"
        p.write_bytes(data)
        return p

    def pdf_path(self, doc_id: str) -> Path:
        return self.doc_dir(doc_id) / "source.pdf"

    def save_parsed(self, doc_id: str, parsed: ParsedDocument):
        (self.doc_dir(doc_id) / "parsed.json").write_text(
            parsed.model_dump_json(indent=1), encoding="utf-8"
        )

    def load_parsed(self, doc_id: str) -> ParsedDocument:
        return ParsedDocument.model_validate_json(
            (self.doc_dir(doc_id) / "parsed.json").read_text(encoding="utf-8")
        )

    def save_chunks(self, doc_id: str, chunks: list[Chunk]):
        (self.doc_dir(doc_id) / "chunks.json").write_text(
            json.dumps([c.model_dump() for c in chunks], ensure_ascii=False, indent=1),
            encoding="utf-8",
        )

    def load_chunks(self, doc_id: str) -> list[Chunk]:
        p = self.doc_dir(doc_id) / "chunks.json"
        if not p.exists():
            return []
        return [Chunk.model_validate(c) for c in json.loads(p.read_text(encoding="utf-8"))]

    def save_meta(self, meta: DocumentMeta):
        (self.doc_dir(meta.doc_id) / "meta.json").write_text(
            meta.model_dump_json(indent=1), encoding="utf-8"
        )

    def load_meta(self, doc_id: str) -> DocumentMeta:
        return DocumentMeta.model_validate_json(
            (self.doc_dir(doc_id) / "meta.json").read_text(encoding="utf-8")
        )

    def list_docs(self) -> list[DocumentMeta]:
        docs = []
        base = self.root / "documents"
        if not base.exists():
            return []
        for d in sorted(base.iterdir()):
            meta_file = d / "meta.json"
            if meta_file.exists():
                try:
                    docs.append(
                        DocumentMeta.model_validate_json(meta_file.read_text(encoding="utf-8"))
                    )
                except Exception:
                    continue
        return sorted(docs, key=lambda m: m.created_at, reverse=True)

    def all_chunks(self) -> list[Chunk]:
        chunks = []
        for meta in self.list_docs():
            if meta.status == "ready":
                chunks.extend(self.load_chunks(meta.doc_id))
        return chunks

    def delete_doc(self, doc_id: str):
        d = self.root / "documents" / doc_id
        if d.exists():
            shutil.rmtree(d)


storage = Storage()
