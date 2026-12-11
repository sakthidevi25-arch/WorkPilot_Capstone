from dataclasses import dataclass, field
from pathlib import Path

from pptx.enum.shapes import MSO_SHAPE_TYPE
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas

from app.conversion.handlers.common import HandlerResult, normalize_instructions, require_output
from app.conversion.handlers.pdf_helpers import BRAND, DARK, MUTED
from app.conversion.handlers.pptx_helpers import read_presentation
from app.schemas.converter import ConversionOptions

PAGE_SIZE = landscape(A4)
MARGIN = 16 * mm
TITLE_HEIGHT = 22 * mm


@dataclass
class SlideContent:
    title: str
    lines: list[str] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)
    notes: str = ""
    non_text_shapes: int = 0


def _table_rows(shape) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in shape.table.rows:
        cells = [cell.text.strip() for cell in row.cells]
        if any(cells):
            rows.append(cells)
    return rows


def _collect(slide, index: int, include_notes: bool) -> SlideContent:
    title = ""
    try:
        if slide.shapes.title is not None and slide.shapes.title.text.strip():
            title = slide.shapes.title.text.strip()
    except (AttributeError, ValueError):
        title = ""
    content = SlideContent(title=title or f"Slide {index}")
    for shape in slide.shapes:
        try:
            if shape == slide.shapes.title:
                continue
        except (AttributeError, ValueError):
            pass
        if shape.has_text_frame:
            for paragraph in shape.text_frame.paragraphs:
                text = paragraph.text.strip()
                if text:
                    content.lines.append(("  " * paragraph.level) + text)
        elif shape.has_table:
            content.tables.append(_table_rows(shape))
        elif shape.shape_type in {MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.CHART}:
            content.non_text_shapes += 1
    if include_notes:
        try:
            notes = slide.notes_slide.notes_text_frame.text.strip()
        except (AttributeError, ValueError):
            notes = ""
        content.notes = notes
    return content


def _wrap(text: str, font: str, size: float, max_width: float) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if stringWidth(candidate, font, size) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _draw_header(pdf, title: str, continuation: bool = False) -> float:
    width, height = PAGE_SIZE
    pdf.setFillColor(BRAND)
    pdf.rect(0, height - TITLE_HEIGHT, width, TITLE_HEIGHT, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 16)
    label = f"{title} (continued)" if continuation else title
    pdf.drawString(MARGIN, height - TITLE_HEIGHT + 7 * mm, label[:110])
    return height - TITLE_HEIGHT - 10 * mm


def convert(
    source: Path,
    output: Path,
    options: ConversionOptions,
    *,
    instructions: str | None,
    source_name: str,
) -> HandlerResult:
    presentation = read_presentation(source)
    notes = normalize_instructions(instructions)
    slides = [
        _collect(slide, index, options.include_notes)
        for index, slide in enumerate(presentation.slides, start=1)
    ]

    pdf = pdf_canvas.Canvas(str(output), pagesize=PAGE_SIZE)
    width, height = PAGE_SIZE
    text_width = width - 2 * MARGIN
    images_not_rendered = 0
    overflow_pages = 0

    for index, slide in enumerate(slides, start=1):
        title = notes if index == 1 and notes else slide.title
        y = _draw_header(pdf, title)
        pdf.setFillColor(DARK)

        def ensure_space(current_y: float, needed: float) -> tuple[float, bool]:
            nonlocal overflow_pages
            if current_y - needed >= 14 * mm:
                return current_y, False
            pdf.setFillColor(MUTED)
            pdf.setFont("Helvetica-Oblique", 8)
            pdf.drawString(MARGIN, 9 * mm, f"Slide {index} continued")
            pdf.showPage()
            overflow_pages += 1
            new_y = _draw_header(pdf, slide.title, continuation=True)
            pdf.setFillColor(DARK)
            return new_y, True

        for line in slide.lines:
            indent = len(line) - len(line.lstrip())
            text = line.strip()
            bullet = "\u2022 " if indent == 0 else "\u2013 "
            available = text_width - indent * 4 * mm
            wrapped = _wrap(bullet + text, "Helvetica", 11, available)
            for part in wrapped:
                y, _ = ensure_space(y, 5.5 * mm)
                pdf.setFont("Helvetica", 11)
                pdf.drawString(MARGIN + indent * 4 * mm, y, part)
                y -= 5.5 * mm
            y -= 1.5 * mm

        for rows in slide.tables:
            for row in rows:
                text = " | ".join(cell for cell in row if cell)
                wrapped = _wrap(text, "Helvetica", 9, text_width)
                for part in wrapped:
                    y, _ = ensure_space(y, 4.5 * mm)
                    pdf.setFont("Helvetica", 9)
                    pdf.drawString(MARGIN, y, part)
                    y -= 4.5 * mm
            y -= 2 * mm

        if slide.notes:
            y, _ = ensure_space(y, 8 * mm)
            pdf.setFillColor(MUTED)
            pdf.setFont("Helvetica-Oblique", 9)
            for part in _wrap(f"Speaker notes: {slide.notes}", "Helvetica-Oblique", 9, text_width):
                y, _ = ensure_space(y, 4.5 * mm)
                pdf.setFont("Helvetica-Oblique", 9)
                pdf.drawString(MARGIN, y, part)
                y -= 4.5 * mm
            pdf.setFillColor(DARK)

        if not slide.lines and not slide.tables:
            pdf.setFillColor(MUTED)
            pdf.setFont("Helvetica-Oblique", 10)
            pdf.drawString(MARGIN, y, "This slide contained no extractable text or tables.")
            pdf.setFillColor(DARK)

        pdf.setFillColor(MUTED)
        pdf.setFont("Helvetica", 8)
        pdf.drawRightString(width - MARGIN, 9 * mm, f"Slide {index} of {len(slides)}")
        images_not_rendered += slide.non_text_shapes
        pdf.showPage()

    pdf.save()
    require_output(output, "PDF")

    warnings: list[str] = []
    if images_not_rendered:
        warnings.append(
            f"{images_not_rendered} image/chart shape(s) were not rendered in the PDF."
        )
    if not slides:
        warnings.append("The presentation contained no slides.")
    if overflow_pages:
        warnings.append(
            f"Long slide content required {overflow_pages} additional PDF page(s)."
        )

    return HandlerResult(
        summary=(
            f"Rendered {len(slides)} slide(s) into a PDF, including text, tables"
            + (" and speaker notes." if options.include_notes else ".")
        ),
        warnings=warnings,
        details={
            "slides": len(slides),
            "images_not_rendered": images_not_rendered,
            "extra_pages": overflow_pages,
            "instructions_applied": bool(notes),
        },
    )
