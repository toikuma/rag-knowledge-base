from .base import BaseParser


def get_parser(name: str) -> BaseParser:
    if name == "mineru":
        from .mineru import MinerUParser

        return MinerUParser()
    if name == "minicpm":
        from .minicpm import MiniCPMParser

        return MiniCPMParser()
    raise ValueError(f"未知解析器: {name}")
