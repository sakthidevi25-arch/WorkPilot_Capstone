from collections.abc import Callable
from pathlib import Path

from app.conversion.handlers import (
    docx_to_pdf,
    docx_to_pptx,
    docx_to_xlsx,
    pdf_to_docx,
    pdf_to_xlsx,
    pptx_to_docx,
    pptx_to_pdf,
    xlsx_to_docx,
    xlsx_to_pdf,
    xlsx_to_pptx,
)
from app.conversion.handlers.common import HandlerResult
from app.schemas.converter import ConversionOptions

ConversionHandler = Callable[..., HandlerResult]

HANDLERS: dict[tuple[str, str], ConversionHandler] = {
    ("docx", "xlsx"): docx_to_xlsx.convert,
    ("xlsx", "pptx"): xlsx_to_pptx.convert,
    ("docx", "pptx"): docx_to_pptx.convert,
    ("xlsx", "docx"): xlsx_to_docx.convert,
    ("pptx", "pdf"): pptx_to_pdf.convert,
    ("docx", "pdf"): docx_to_pdf.convert,
    ("xlsx", "pdf"): xlsx_to_pdf.convert,
    ("pdf", "docx"): pdf_to_docx.convert,
    ("pdf", "xlsx"): pdf_to_xlsx.convert,
    ("pptx", "docx"): pptx_to_docx.convert,
}


def get_handler(source: str, target: str) -> ConversionHandler | None:
    return HANDLERS.get((source, target))


__all__ = ["HANDLERS", "ConversionHandler", "HandlerResult", "get_handler"]
