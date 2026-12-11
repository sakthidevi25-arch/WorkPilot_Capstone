"""Convert generated Markdown into a Word (.docx) document."""

from __future__ import annotations

import io
import re

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

DOCX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)

_FENCE_RE = re.compile(r"^\s*```\s*([\w#+.-]*)\s*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_HR_RE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_BULLET_RE = re.compile(r"^\s*[-*+]\s+(.*)$")
_NUMBER_RE = re.compile(r"^\s*\d+[.)]\s+(.*)$")
_TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")

_INLINE_RE = re.compile(
    r"(?P<bold>\*\*[^*]+?\*\*)"
    r"|(?P<bold_alt>__[^_]+?__)"
    r"|(?P<code>`[^`]+?`)"
    r"|(?P<link>\[[^\]]+\]\([^)]+\))"
    r"|(?P<italic>(?<!\*)\*(?!\*)[^*]+?\*(?!\*))"
)


def _configure_styles(document) -> None:
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15


def _shade(element, fill: str) -> None:
    properties = element.get_or_add_pPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    properties.append(shading)


def _shade_cell(cell, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    properties.append(shading)


def _add_bottom_border(paragraph, color: str = "C9C4E0") -> None:
    properties = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), color)
    borders.append(bottom)
    properties.append(borders)


def _add_inline_runs(paragraph, text: str, *, bold: bool = False) -> None:
    position = 0
    for match in _INLINE_RE.finditer(text):
        if match.start() > position:
            run = paragraph.add_run(text[position : match.start()])
            run.bold = bold or None
        token = match.group(0)
        if match.group("bold") or match.group("bold_alt"):
            run = paragraph.add_run(token[2:-2])
            run.bold = True
        elif match.group("code"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0x8B, 0x1A, 0x4A)
        elif match.group("link"):
            label = re.match(r"\[([^\]]+)\]", token)
            run = paragraph.add_run(label.group(1) if label else token)
            run.font.color.rgb = RGBColor(0x5B, 0x3F, 0xD6)
            run.underline = True
        elif match.group("italic"):
            run = paragraph.add_run(token[1:-1])
            run.italic = True
        position = match.end()
    if position < len(text):
        run = paragraph.add_run(text[position:])
        run.bold = bold or None


def _add_code_block(document, code: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(8)
    paragraph.paragraph_format.left_indent = Pt(12)
    _shade(paragraph._p, "F4F4F7")
    lines = code.rstrip("\n").split("\n") or [""]
    for index, line in enumerate(lines):
        run = paragraph.add_run(line)
        run.font.name = "Consolas"
        run.font.size = Pt(9)
        if index < len(lines) - 1:
            run.add_break()


def _add_table(document, rows: list[list[str]]) -> None:
    columns = max(len(row) for row in rows)
    table = document.add_table(rows=len(rows), cols=columns)
    try:
        table.style = "Table Grid"
    except KeyError:  # pragma: no cover - default template always ships it
        table.style = "Normal Table"
    for row_index, row in enumerate(rows):
        for column_index in range(columns):
            cell = table.cell(row_index, column_index)
            cell.text = ""
            paragraph = cell.paragraphs[0]
            value = row[column_index] if column_index < len(row) else ""
            _add_inline_runs(paragraph, value, bold=row_index == 0)
            if row_index == 0:
                _shade_cell(cell, "ECE9FA")
    document.add_paragraph()


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip().replace("\\|", "|") for cell in stripped.split("|")]


def _starts_block(lines: list[str], index: int) -> bool:
    line = lines[index]
    if not line.strip():
        return True
    if _FENCE_RE.match(line) or _HEADING_RE.match(line) or _HR_RE.match(line):
        return True
    if _BULLET_RE.match(line) or _NUMBER_RE.match(line) or line.lstrip().startswith(">"):
        return True
    if line.lstrip().startswith("|") and index + 1 < len(lines):
        if _TABLE_SEPARATOR_RE.match(lines[index + 1]):
            return True
    return False


def markdown_to_docx(markdown: str, *, title: str | None = None) -> bytes:
    """Render Markdown into a Word document and return the .docx bytes."""

    document = Document()
    _configure_styles(document)

    resolved_title = (title or "").strip()
    if not resolved_title:
        for line in markdown.splitlines():
            heading = _HEADING_RE.match(line)
            if heading:
                resolved_title = heading.group(2).strip()
                break
    if resolved_title:
        document.core_properties.title = resolved_title

    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    index = 0
    while index < len(lines):
        line = lines[index]

        fence = _FENCE_RE.match(line)
        if fence:
            index += 1
            code_lines: list[str] = []
            while index < len(lines) and not _FENCE_RE.match(lines[index]):
                code_lines.append(lines[index])
                index += 1
            index += 1
            _add_code_block(document, "\n".join(code_lines))
            continue

        if not line.strip():
            index += 1
            continue

        if _HR_RE.match(line) and not _BULLET_RE.match(line):
            paragraph = document.add_paragraph()
            _add_bottom_border(paragraph)
            index += 1
            continue

        heading = _HEADING_RE.match(line)
        if heading:
            level = min(len(heading.group(1)), 6)
            paragraph = document.add_heading(level=level)
            _add_inline_runs(paragraph, heading.group(2))
            index += 1
            continue

        if (
            line.lstrip().startswith("|")
            and index + 1 < len(lines)
            and _TABLE_SEPARATOR_RE.match(lines[index + 1])
        ):
            rows = [_split_table_row(line)]
            index += 2
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                rows.append(_split_table_row(lines[index]))
                index += 1
            _add_table(document, rows)
            continue

        if line.lstrip().startswith(">"):
            quote_lines: list[str] = []
            while index < len(lines) and lines[index].lstrip().startswith(">"):
                quote_lines.append(lines[index].lstrip()[1:].lstrip())
                index += 1
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Pt(18)
            paragraph.paragraph_format.space_after = Pt(8)
            _add_bottom_border(paragraph, color="D8D2EE")
            _add_inline_runs(paragraph, " ".join(item for item in quote_lines if item))
            continue

        bullet = _BULLET_RE.match(line)
        if bullet:
            paragraph = document.add_paragraph(style="List Bullet")
            _add_inline_runs(paragraph, bullet.group(1))
            index += 1
            continue

        number = _NUMBER_RE.match(line)
        if number:
            paragraph = document.add_paragraph(style="List Number")
            _add_inline_runs(paragraph, number.group(1))
            index += 1
            continue

        paragraph_lines = [line.strip()]
        index += 1
        while index < len(lines) and not _starts_block(lines, index):
            paragraph_lines.append(lines[index].strip())
            index += 1
        paragraph = document.add_paragraph()
        _add_inline_runs(paragraph, " ".join(paragraph_lines))

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
