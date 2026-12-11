from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.conversion.handlers.common import (
    HandlerResult,
    iter_docx_blocks,
    normalize_instructions,
    read_docx,
    require_output,
    safe_sheet_title,
)
from app.schemas.converter import ConversionOptions

HEADER_FILL = PatternFill("solid", fgColor="7357E8")
HEADER_FONT = Font(color="FFFFFF", bold=True)
TITLE_FONT = Font(bold=True, size=13, color="28243D")


def _write_rows(worksheet, rows: list[list[str]]) -> None:
    for row in rows:
        worksheet.append(row)
    if worksheet.max_row >= 1:
        for cell in worksheet[1]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(vertical="center")
        worksheet.freeze_panes = "A2"


def _autofit(worksheet) -> None:
    for column_cells in worksheet.columns:
        longest = max((len(str(cell.value or "")) for cell in column_cells), default=8)
        worksheet.column_dimensions[get_column_letter(column_cells[0].column)].width = min(
            max(longest + 2, 10), 60
        )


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
    tables = [block for block in blocks if block.kind == "table"]
    text_blocks = [block for block in blocks if block.kind != "table"]

    workbook = Workbook()
    workbook.remove(workbook.active)
    warnings: list[str] = []
    worksheets: list[str] = []

    for index, table in enumerate(tables, start=1):
        title = safe_sheet_title(f"Table {index}", worksheets)
        worksheet = workbook.create_sheet(title)
        worksheets.append(title)
        _write_rows(worksheet, table.rows)
        _autofit(worksheet)

    if text_blocks and options.include_text:
        title = safe_sheet_title("Document Text", worksheets)
        worksheet = workbook.create_sheet(title)
        worksheets.append(title)
        worksheet.append(["Type", "Level", "Content"])
        for block in text_blocks:
            worksheet.append([block.kind.title(), block.level or "", block.text])
        _write_rows(worksheet, [])
        for cell in worksheet[1]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
        worksheet.freeze_panes = "A2"
        worksheet.column_dimensions["A"].width = 14
        worksheet.column_dimensions["B"].width = 8
        worksheet.column_dimensions["C"].width = 90
    elif text_blocks and not options.include_text:
        warnings.append(
            f"{len(text_blocks)} paragraph/list block(s) were not exported because "
            "'Include document text' was disabled."
        )

    if not worksheets:
        title = safe_sheet_title("Document", worksheets)
        worksheet = workbook.create_sheet(title)
        worksheets.append(title)
        worksheet["A1"] = "No extractable tables or text were found in this document."
        worksheet["A1"].font = TITLE_FONT
        warnings.append("The Word document contained no extractable tables or text.")

    notes = normalize_instructions(instructions)
    if notes:
        worksheet = workbook.create_sheet(safe_sheet_title("Conversion Notes", worksheets))
        worksheets.append(worksheet.title)
        worksheet["A1"] = "Requested instructions"
        worksheet["A1"].font = TITLE_FONT
        worksheet["A2"] = notes
        worksheet.column_dimensions["A"].width = 100

    workbook.save(output)
    require_output(output, "Excel")

    summary = (
        f"Created {len(worksheets)} worksheet(s) from {len(tables)} table(s) and "
        f"{len(text_blocks)} text block(s)."
    )
    return HandlerResult(
        summary=summary,
        warnings=warnings,
        details={
            "worksheets": worksheets,
            "tables": len(tables),
            "text_blocks": len(text_blocks),
            "instructions_applied": bool(notes),
        },
    )
