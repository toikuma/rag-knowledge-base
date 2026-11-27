from pathlib import Path

from ..config import get_settings
from ..models import Block, PageInfo, ParsedDocument
from .base import BaseParser

LABEL_TYPE = {
    "title": "title",
    "doc_title": "title",
    "paragraph_title": "title",
    "table": "table",
    "image": "image",
    "figure": "image",
    "chart": "image",
    "formula": "equation",
    "equation": "equation",
    "seal": "image",
}


class MiniCPMParser(BaseParser):
    name = "minicpm"

    def parse(self, pdf_path: Path) -> ParsedDocument:
        settings = get_settings()
        if not settings.minicpm_api_url:
            raise RuntimeError("未配置 MINICPM_API_URL（MiniCPM-OCR 识别服务地址）")
        try:
            from importlib.resources import files

            from minicpmvocr import load_config, stream_pages
            from minicpmvocr.layouts.download import ensure_layout_model
        except ImportError:
            raise RuntimeError(
                "MiniCPM-OCR SDK 未安装，请执行 pip install minicpm-ocr，"
                "并参考 https://github.com/OpenBMB/MiniCPM-OCR 部署识别服务"
            )
        layout_model = ensure_layout_model(Path("models/PP-DocLayoutV3_infer"))
        config_path = files("minicpmvocr").joinpath("configs/minicpmvocr.yaml")
        cfg = load_config(
            str(config_path),
            overrides={
                "input": {"file_path": str(pdf_path.resolve())},
                "engine": {
                    "server_url": settings.minicpm_api_url,
                    "model_name": settings.minicpm_model_name,
                    "max_model_len": 40960,
                },
                "layout": {
                    "model_dir": str(layout_model),
                    "device": settings.minicpm_layout_device,
                },
                "pipeline": {"overlap_layout": True},
            },
        )
        markdown_pages: list[str] = []
        blocks: list[Block] = []
        pages: list[PageInfo] = []
        for event in stream_pages(cfg, ordered=True):
            page_idx = event["page_index"]
            markdown_pages.append(event.get("markdown") or "")
            page = event.get("page") or {}
            ocr = page.get("ocr") or {}
            width = float(ocr.get("image_width") or 0)
            height = float(ocr.get("image_height") or 0)
            pages.append(PageInfo(page_idx=page_idx, width=width, height=height))
            for b in ocr.get("blocks") or []:
                if b.get("status") not in (None, "ok"):
                    continue
                content = (b.get("content") or "").strip()
                if not content:
                    continue
                label = str(b.get("label") or "text").lower()
                btype = LABEL_TYPE.get(label, "text")
                level = 1 if btype == "title" else 0
                bbox = b.get("bbox") or []
                blocks.append(
                    Block(
                        type=btype,
                        text=content,
                        page_idx=page_idx,
                        bbox=[float(v) for v in bbox] if len(bbox) == 4 else [],
                        level=level,
                    )
                )
            if event.get("status") == "failed":
                raise RuntimeError(f"MiniCPM-OCR 第{page_idx + 1}页解析失败: {event.get('error')}")
        return ParsedDocument(markdown="\n\n".join(markdown_pages), blocks=blocks, pages=pages)
