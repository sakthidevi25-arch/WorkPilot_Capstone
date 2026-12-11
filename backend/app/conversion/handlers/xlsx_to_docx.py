from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Pt, RGBColor

from app.conversion.formats import ConversionError
from app.conversion.handlers.common import (
    HandlerResult,
    format_cell,
    normalize_instructions,
    require_output,
)
from app.schemas.converter import ConversionOptions

MAX_ROWS_PER_SHEET = 5_000


def _sheet_rows(worksheet) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in worksheet.iter_rows(values_only=True):
        values = [format_cell(value) for value in row]
        while values and not values[-1]:
            values.pop()
        if any(value for value in values):
            rows.append(values)
    return rows


def _add_table(document, rows: list[list[str]]) -> None:
    columns = max(len(row) for row in rows)
    table = document.add_table(rows=len(rows), cols=columns)
    table.style = "Table Grid"
    for row_index, row in enumerate(rows):
        cells = table.rows[row_index].cells
        for column_index in range(columns):
            value = row[column_index] if column_index < len(row) else ""
            cells[column_index].text = value
            for paragraph in cells[column_index].paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9)
                    if row_index == 0:
                        run.font.bold = True
                        run.font.color.rgb = RGBColor(0x28, 0x24, 0x3D)
        if row_index == 0:
            for cell in table.rows[0].cells:
                shading = cell._tc.get_or_add_tcPr()
                element = OxmlElement("w:shd")
                element.set(
                    "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill",
                    "F0EDFF",
                )
                shading.append(element)


def convert(
    source: Path,
    output: Path,
    options: ConversionOptions,
    *,
    instructions: str | None,
    source_name: str,
) -> HandlerResult:
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(source, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ConversionError(
            "The Excel workbook is corrupted or uses an unsupported format."
        ) from exc

    notes = normalize_instructions(instructions)
    document = Document()
    document.add_heading(Path(source_name).stem, level=0)
    if notes:
        paragraph = document.add_paragraph(notes)
        paragraph.runs[0].italic = True
    document.add_paragraph(
        "Converted deterministically from an Excel workbook. "
        "Worksheet names become headings and each data table is reproduced in full."
    )

    warnings: list[str] = []
    total_rows = 0
    tables = 0
    for index, worksheet in enumerate(workbook.worksheets):
        if index:
            document.add_page_break()
        document.add_heading(worksheet.title, level=1)
        rows = _sheet_rows(worksheet)
        if not rows:
            document.add_paragraph("This worksheet did not contain any data.")
            warnings.append(f"Worksheet '{worksheet.title}' was empty.")
            continue

        total_rows += len(rows)
        columns = max(len(row) for row in rows)
        document.add_paragraph(
            f"{max(len(rows) - 1, 0)} data row(s) across {columns} column(s)."
        )
        if len(rows) > MAX_ROWS_PER_SHEET:
            rows = rows[:MAX_ROWS_PER_SHEET]
            warnings.append(
                f"Worksheet '{worksheet.title}' was limited to the first "
                f"{MAX_ROWS_PER_SHEET} rows. Split the workbook to convert the remaining rows."
            )
        _add_table(document, rows)
        tables += 1

    if tables == 0:
        document.add_paragraph("No worksheet data was found in this workbook.")
        warnings.append("The workbook contained no data.")

    document.save(output)
    require_output(output, "Word")

    return HandlerResult(
        summary=(
            f"Created a Word document with {len(workbook.worksheets)} worksheet section(s), "
            f"{tables} table(s) and {total_rows} source row(s)."
        ),
        warnings=warnings,
        details={
            "worksheets": [worksheet.title for worksheet in workbook.worksheets],
            "tables": tables,
            "rows": total_rows,
            "instructions_applied": bool(notes),
        },
    )
