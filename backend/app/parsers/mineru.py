import io
import json
import time
import zipfile
from pathlib import Path

import httpx

from ..config import get_settings
from ..models import Block, PageInfo, ParsedDocument
from .base import BaseParser

API_BASE = "https://mineru.net/api/v4"


def extract_text(node) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(extract_text(n) for n in node)
    if isinstance(node, dict):
        for key in (
            "text",
            "content",
            "title_content",
            "paragraph_content",
            "table_body",
            "equation_content",
        ):
            if key in node:
                return extract_text(node[key])
        return ""
    return ""


def with_retries(fn, attempts=4, delay=5):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except (
            httpx.ConnectError,
            httpx.ReadError,
            httpx.RemoteProtocolError,
            httpx.ConnectTimeout,
            httpx.ReadTimeout,
        ) as e:
            last = e
            time.sleep(delay * (i + 1))
    raise last


class MinerUParser(BaseParser):
    name = "mineru"

    def __init__(self):
        token = get_settings().mineru_api_token
        if not token:
            raise RuntimeError("未配置 MINERU_API_TOKEN")
        self.headers = {"Authorization": f"Bearer {token}"}

    def parse(self, pdf_path: Path) -> ParsedDocument:
        with httpx.Client(timeout=60, trust_env=False) as client:
            resp = client.post(
                f"{API_BASE}/file-urls/batch",
                headers=self.headers,
                json={
                    "files": [
                        {"name": pdf_path.name, "is_ocr": True, "data_id": pdf_path.parent.name}
                    ],
                    "model_version": "vlm",
                    "enable_formula": True,
                    "enable_table": True,
                    "language": "ch",
                },
            )
            result = resp.json()
            if result.get("code") != 0:
                raise RuntimeError(f"MinerU申请上传链接失败: {result.get('msg')}")
            batch_id = result["data"]["batch_id"]
            upload_url = result["data"]["file_urls"][0]
            with open(pdf_path, "rb") as f:
                pdf_bytes = f.read()
            up = with_retries(lambda: client.put(upload_url, content=pdf_bytes, timeout=300))
            if up.status_code != 200:
                raise RuntimeError(f"MinerU文件上传失败: HTTP {up.status_code}")

            deadline = time.time() + 1800
            while True:
                if time.time() > deadline:
                    raise RuntimeError("MinerU解析超时")
                time.sleep(8)
                try:
                    r = client.get(
                        f"{API_BASE}/extract-results/batch/{batch_id}", headers=self.headers
                    )
                    data = r.json()
                except (httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError, ValueError):
                    continue
                if data.get("code") != 0:
                    raise RuntimeError(f"MinerU查询任务失败: {data.get('msg')}")
                item = data["data"]["extract_result"][0]
                state = item.get("state")
                if state == "done":
                    zip_url = item["full_zip_url"]
                    break
                if state == "failed":
                    raise RuntimeError(f"MinerU解析失败: {item.get('err_msg')}")
            z = with_retries(lambda: client.get(zip_url, timeout=300))
            z.raise_for_status()
            return self._from_zip(io.BytesIO(z.content))

    def _from_zip(self, buf: io.BytesIO) -> ParsedDocument:
        with zipfile.ZipFile(buf) as zf:
            names = zf.namelist()
            content_name = next(n for n in names if n.endswith("content_list.json"))
            content_list = json.loads(zf.read(content_name))
            markdown = ""
            for n in names:
                if n.endswith("full.md"):
                    markdown = zf.read(n).decode("utf-8")
                    break
            pages = []
            middle_name = next(
                (n for n in names if n.endswith("middle.json") or n.endswith("layout.json")), None
            )
            if middle_name:
                middle = json.loads(zf.read(middle_name))
                for p in middle.get("pdf_info", []):
                    size = p.get("page_size") or [0, 0]
                    pages.append(
                        PageInfo(
                            page_idx=p.get("page_idx", len(pages)),
                            width=float(size[0]),
                            height=float(size[1]),
                        )
                    )
            return parsed_from_content_list(content_list, pages, markdown)


def parsed_from_content_list(
    content_list, pages: list[PageInfo], markdown: str = ""
) -> ParsedDocument:
    if isinstance(content_list, list) and content_list and isinstance(content_list[0], list):
        flat = []
        for page_idx, page_items in enumerate(content_list):
            for item in page_items:
                item.setdefault("page_idx", page_idx)
                flat.append(item)
        content_list = flat
    page_map = {p.page_idx: p for p in pages}
    blocks = []
    for item in content_list:
        if not isinstance(item, dict):
            continue
        page_idx = int(item.get("page_idx", 0))
        if page_idx not in page_map:
            page_map[page_idx] = PageInfo(page_idx=page_idx, width=0, height=0)
        page = page_map[page_idx]
        bbox = item.get("bbox") or []
        if len(bbox) == 4 and page.width > 0 and page.height > 0:
            x0, top, x1, bott = [float(v) for v in bbox]
            x0, x1 = min(x0, x1), max(x0, x1)
            top, bott = min(top, bott), max(top, bott)
            bbox = [
                x0 / 1000.0 * page.width,
                top / 1000.0 * page.height,
                x1 / 1000.0 * page.width,
                bott / 1000.0 * page.height,
            ]
        else:
            bbox = []
        itype = item.get("type", "text")
        level = 0
        if itype in ("text", "paragraph"):
            level = int(item.get("text_level") or 0)
            text = extract_text(item.get("text") or item.get("content") or "")
            btype = "title" if level > 0 else "text"
        elif itype == "title":
            content = item.get("content") or {}
            level = int(item.get("level") or content.get("level") or 1)
            text = extract_text(item.get("text") or content)
            btype = "title"
        elif itype == "table":
            parts = [
                extract_text(item.get("table_caption") or ""),
                item.get("table_body") or extract_text(item.get("content") or ""),
            ]
            text = "\n".join(p for p in parts if p)
            btype = "table"
        elif itype == "equation":
            text = extract_text(item.get("text") or item.get("content") or "")
            btype = "equation"
        elif itype in ("image", "chart"):
            text = extract_text(item.get("image_caption") or item.get("content") or "")
            btype = "image"
        else:
            text = extract_text(item.get("text") or item.get("content") or "")
            btype = "text"
        if not str(text).strip():
            continue
        blocks.append(Block(type=btype, text=str(text), page_idx=page_idx, bbox=bbox, level=level))
    ordered_pages = [page_map[k] for k in sorted(page_map)]
    return ParsedDocument(markdown=markdown, blocks=blocks, pages=ordered_pages)
