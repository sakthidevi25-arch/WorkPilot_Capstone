from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Pt
from pptx.enum.shapes import MSO_SHAPE_TYPE

from app.conversion.handlers.common import HandlerResult, normalize_instructions, require_output
from app.conversion.handlers.pptx_helpers import read_presentation
from app.schemas.converter import ConversionOptions


def _add_table(document, rows: list[list[str]]) -> None:
    columns = max(len(row) for row in rows)
    table = document.add_table(rows=len(rows), cols=columns)
    table.style = "Table Grid"
    for row_index, row in enumerate(rows):
        for column_index in range(columns):
            value = row[column_index] if column_index < len(row) else ""
            cell = table.rows[row_index].cells[column_index]
            cell.text = value
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9)
                    if row_index == 0:
                        run.font.bold = True
        if row_index == 0:
            for cell in table.rows[0].cells:
                shading = cell._tc.get_or_add_tcPr()
                element = OxmlElement("w:shd")
                element.set(
                    "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill",
                    "F0EDFF",
                )
                shading.append(element)


def _table_rows(shape) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in shape.table.rows:
        cells = [cell.text.strip() for cell in row.cells]
        if any(cells):
            rows.append(cells)
    return rows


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
    document = Document()

    slides = list(presentation.slides)
    title = ""
    if slides:
        try:
            if slides[0].shapes.title is not None:
                title = slides[0].shapes.title.text.strip()
        except (AttributeError, ValueError):
            title = ""
    document.add_heading(title or Path(source_name).stem, level=0)
    if notes:
        document.add_paragraph(notes).runs[0].italic = True
    document.add_paragraph(
        "Converted from a PowerPoint presentation. Each slide becomes a heading with its "
        "text and tables; images, charts and animations are not reproduced."
    )

    warnings: list[str] = []
    table_count = 0
    images_not_preserved = 0

    for index, slide in enumerate(slides, start=1):
        slide_title = ""
        title_shape = None
        try:
            title_shape = slide.shapes.title
            if title_shape is not None:
                slide_title = title_shape.text.strip()
        except (AttributeError, ValueError):
            title_shape = None
        document.add_heading(
            f"Slide {index}: {slide_title}" if slide_title else f"Slide {index}",
            level=1,
        )

        for shape in slide.shapes:
            if title_shape is not None and shape == title_shape:
                continue
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    text = paragraph.text.strip()
                    if not text:
                        continue
                    if paragraph.level:
                        document.add_paragraph(text, style="List Bullet")
                    else:
                        document.add_paragraph(text)
            elif shape.has_table:
                rows = _table_rows(shape)
                if rows:
                    _add_table(document, rows)
                    table_count += 1
                    document.add_paragraph()
            elif shape.shape_type in {MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.CHART}:
                images_not_preserved += 1

        if options.include_notes:
            try:
                speaker_notes = slide.notes_slide.notes_text_frame.text.strip()
            except (AttributeError, ValueError):
                speaker_notes = ""
            if speaker_notes:
                document.add_heading("Speaker notes", level=2)
                for line in speaker_notes.splitlines():
                    if line.strip():
                        document.add_paragraph(line.strip())

    if not slides:
        document.add_paragraph("The presentation did not contain any slides.")
        warnings.append("The presentation contained no slides.")
    if images_not_preserved:
        warnings.append(
            f"{images_not_preserved} image/chart shape(s) were not preserved in Word output."
        )
    warnings.append("Slide layouts, animations and transitions are not preserved.")

    document.save(output)
    require_output(output, "Word")

    return HandlerResult(
        summary=(
            f"Created a Word document with {len(slides)} slide section(s) and "
            f"{table_count} table(s)."
        ),
        warnings=warnings,
        details={
            "slides": len(slides),
            "tables": table_count,
            "images_not_preserved": images_not_preserved,
            "instructions_applied": bool(notes),
        },
    )
