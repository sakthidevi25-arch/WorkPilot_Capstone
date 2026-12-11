from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import load_workbook
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

from app.conversion.formats import ConversionError
from app.conversion.handlers.common import (
    HandlerResult,
    format_cell,
    normalize_instructions,
    require_output,
)
from app.conversion.handlers.pdf_helpers import data_table, make_footer, pdf_styles
from app.schemas.converter import ConversionOptions

MARGIN = 14 * mm
PAGE_SIZE = landscape(A4)


def _sheet_rows(worksheet) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in worksheet.iter_rows(values_only=True):
        values = [format_cell(value) for value in row]
        while values and not values[-1]:
            values.pop()
        if any(value for value in values):
            rows.append(values)
    return rows


def convert(
    source: Path,
    output: Path,
    options: ConversionOptions,
    *,
    instructions: str | None,
    source_name: str,
) -> HandlerResult:
    try:
        workbook = load_workbook(source, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ConversionError(
            "The Excel workbook is corrupted or uses an unsupported format."
        ) from exc

    styles = pdf_styles()
    notes = normalize_instructions(instructions)
    story = [Paragraph(escape(Path(source_name).stem), styles["title"])]
    if notes:
        story.append(Paragraph(escape(notes), styles["subtitle"]))
    story.append(
        Paragraph(
            "Converted deterministically from an Excel workbook. Each worksheet is "
            "rendered as a landscape table; very wide sheets may use small text.",
            styles["subtitle"],
        )
    )
    story.append(Spacer(1, 4))

    warnings: list[str] = []
    tables = 0
    total_rows = 0
    for index, worksheet in enumerate(workbook.worksheets):
        if index:
            story.append(PageBreak())
        story.append(Paragraph(escape(worksheet.title), styles["heading1"]))
        rows = _sheet_rows(worksheet)
        if not rows:
            story.append(Paragraph("This worksheet did not contain any data.", styles["body"]))
            warnings.append(f"Worksheet '{worksheet.title}' was empty.")
            continue
        columns = max(len(row) for row in rows)
        total_rows += len(rows)
        story.append(
            Paragraph(
                f"{max(len(rows) - 1, 0)} data row(s) across {columns} column(s).",
                styles["body"],
            )
        )
        if columns > 10:
            warnings.append(
                f"Worksheet '{worksheet.title}' has {columns} columns; text may be small "
                "in the PDF. Consider splitting the sheet."
            )
        story.append(
            data_table(
                rows,
                available_width=PAGE_SIZE[0] - 2 * MARGIN,
                font_size=6 if columns > 10 else 7,
                long=True,
            )
        )
        tables += 1

    if tables == 0:
        story.append(
            Paragraph("No worksheet data was found in this workbook.", styles["body"])
        )
        warnings.append("The workbook contained no data.")

    footer = make_footer(options.page_numbers)
    pdf = SimpleDocTemplate(
        str(output),
        pagesize=PAGE_SIZE,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=Path(source_name).stem,
        author="WorkPilot AI",
    )
    pdf.build(story, onFirstPage=footer, onLaterPages=footer)
    require_output(output, "PDF")

    return HandlerResult(
        summary=(
            f"Rendered {len(workbook.worksheets)} worksheet(s), {tables} table(s) "
            f"and {total_rows} source row(s) into a PDF."
        ),
        warnings=warnings,
        details={
            "worksheets": [worksheet.title for worksheet in workbook.worksheets],
            "tables": tables,
            "rows": total_rows,
            "instructions_applied": bool(notes),
        },
    )
