from abc import ABC, abstractmethod
from pathlib import Path
from ..models import ParsedDocument


class BaseParser(ABC):
    name: str

    @abstractmethod
    def parse(self, pdf_path: Path) -> ParsedDocument:
        ...
