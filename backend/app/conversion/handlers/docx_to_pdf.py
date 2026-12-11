from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.conversion.handlers.common import (
    HandlerResult,
    iter_docx_blocks,
    normalize_instructions,
    read_docx,
    require_output,
)
from app.conversion.handlers.pdf_helpers import data_table, make_footer, pdf_styles
from app.schemas.converter import ConversionOptions

MARGIN = 18 * mm


def convert(
    source: Path,
    output: Path,
    options: ConversionOptions,
    *,
    instructions: str | None,
    source_name: str,
) -> HandlerResult:
    document = read_docx(source)
    blocks = list(iter_docx_blocks(document))
    styles = pdf_styles()
    notes = normalize_instructions(instructions)

    story = [Paragraph(escape(Path(source_name).stem), styles["title"])]
    if notes:
        story.append(Paragraph(escape(notes), styles["subtitle"]))
    story.append(
        Paragraph(
            "Converted deterministically from a Word document. "
            "Images and advanced layout are not reproduced in this PDF.",
            styles["subtitle"],
        )
    )
    story.append(Spacer(1, 6))

    tables = 0
    for block in blocks:
        if block.kind == "heading":
            style = styles["heading1"] if block.level <= 2 else styles["heading2"]
            story.append(Paragraph(escape(block.text), style))
        elif block.kind == "list":
            story.append(Paragraph(escape(block.text), styles["bullet"], bulletText="\u2022"))
        elif block.kind == "table":
            story.append(
                data_table(
                    block.rows,
                    available_width=A4[0] - 2 * MARGIN,
                    font_size=7 if max(len(row) for row in block.rows) > 7 else 8,
                    long=True,
                )
            )
            story.append(Spacer(1, 8))
            tables += 1
        else:
            story.append(Paragraph(escape(block.text), styles["body"]))

    if not blocks:
        story.append(
            Paragraph(
                "No extractable paragraphs, lists or tables were found in this document.",
                styles["body"],
            )
        )

    footer = make_footer(options.page_numbers)
    pdf = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=Path(source_name).stem,
        author="WorkPilot AI",
    )
    pdf.build(story, onFirstPage=footer, onLaterPages=footer)
    require_output(output, "PDF")

    warnings: list[str] = []
    if document.inline_shapes:
        warnings.append(
            f"{len(document.inline_shapes)} inline image(s) were not rendered in the PDF."
        )
    if not blocks:
        warnings.append("The Word document contained no extractable content.")

    return HandlerResult(
        summary=(
            f"Rendered {len(blocks)} content block(s) and {tables} table(s) into a PDF."
        ),
        warnings=warnings,
        details={
            "blocks": len(blocks),
            "tables": tables,
            "images_not_rendered": len(document.inline_shapes),
            "instructions_applied": bool(notes),
        },
    )
