from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from docx import Document as open_docx
from docx.document import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.conversion.formats import ConversionError

CONTROL_CHARS = {chr(code) for code in range(32) if chr(code) not in "\n\t"}


@dataclass
class HandlerResult:
    summary: str
    warnings: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class DocxBlock:
    kind: str
    text: str = ""
    level: int = 0
    rows: list[list[str]] = field(default_factory=list)


def clean_text(value: Any) -> str:
    text = "" if value is None else str(value)
    for char in CONTROL_CHARS:
        text = text.replace(char, " ")
    return text.strip()


def format_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return clean_text(value)


def table_rows(table: Table) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            text = "\n".join(
                clean_text(paragraph.text)
                for paragraph in cell.paragraphs
                if paragraph.text.strip()
            )
            cells.append(text)
        if any(cell.strip() for cell in cells):
            rows.append(cells)
    return rows


def iter_docx_blocks(document: DocxDocument) -> Iterator[DocxBlock]:
    body = document.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            paragraph = Paragraph(child, document)
            text = clean_text(paragraph.text)
            if not text:
                continue
            style_name = paragraph.style.name if paragraph.style is not None else ""
            lowered = (style_name or "").lower()
            if lowered.startswith("heading"):
                digits = "".join(char for char in style_name if char.isdigit())
                level = int(digits) if digits else 1
                yield DocxBlock("heading", text=text, level=min(max(level, 1), 6))
            elif "list" in lowered:
                yield DocxBlock("list", text=text, level=1)
            else:
                yield DocxBlock("paragraph", text=text)
        elif child.tag == qn("w:tbl"):
            table = Table(child, document)
            rows = table_rows(table)
            if rows:
                yield DocxBlock("table", rows=rows)


def read_docx(path: Path) -> DocxDocument:
    try:
        return open_docx(str(path))
    except Exception as exc:  # noqa: BLE001
        raise ConversionError(
            "The Word document is corrupted or uses an unsupported format."
        ) from exc


def safe_sheet_title(title: str, existing: list[str]) -> str:
    invalid = set('[]:*?/\\')
    cleaned = "".join("_" if char in invalid else char for char in title).strip() or "Sheet"
    cleaned = cleaned[:31]
    candidate = cleaned
    counter = 2
    while candidate in existing:
        suffix = f" ({counter})"
        candidate = f"{cleaned[: 31 - len(suffix)]}{suffix}"
        counter += 1
    return candidate


def normalize_instructions(instructions: str | None) -> str:
    text = clean_text(instructions)
    return text[:500]


def require_output(path: Path, label: str) -> None:
    if not path.exists() or path.stat().st_size == 0:
        raise ConversionError(f"The {label} converter did not produce any output.")
