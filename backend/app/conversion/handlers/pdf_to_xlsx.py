import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.conversion.formats import ConversionError
from app.conversion.handlers.common import (
    HandlerResult,
    normalize_instructions,
    require_output,
    safe_sheet_title,
)
from app.schemas.converter import ConversionOptions

HEADER_FILL = PatternFill("solid", fgColor="7357E8")
HEADER_FONT = Font(color="FFFFFF", bold=True)
_SPLIT_RE = re.compile(r"\t+|\s{2,}|\s*\|\s*")


def _read_pages(path: Path) -> list[str]:
    try:
        reader = PdfReader(str(path))
    except (PdfReadError, ValueError, OSError) as exc:
        raise ConversionError("The PDF is corrupted or could not be opened.") from exc
    if reader.is_encrypted:
        try:
            unlocked = reader.decrypt("")
        except Exception as exc:  # noqa: BLE001
            raise ConversionError("Password-protected PDFs are not supported.") from exc
        if not unlocked:
            raise ConversionError("Password-protected PDFs are not supported.")
    pages: list[str] = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001
            pages.append("")
    return pages


def _style_header(worksheet) -> None:
    for cell in worksheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center")
    worksheet.freeze_panes = "A2"


def _autofit(worksheet) -> None:
    for column_cells in worksheet.columns:
        longest = max((len(str(cell.value or "")) for cell in column_cells), default=8)
        worksheet.column_dimensions[get_column_letter(column_cells[0].column)].width = min(
            max(longest + 2, 10), 70
        )


def _looks_tabular(lines: list[str]) -> bool:
    tabular = [line for line in lines if _SPLIT_RE.search(line)]
    return len(tabular) >= 3 and len(tabular) >= len(lines) * 0.5


def convert(
    source: Path,
    output: Path,
    options: ConversionOptions,
    *,
    instructions: str | None,
    source_name: str,
) -> HandlerResult:
    pages = _read_pages(source)
    notes = normalize_instructions(instructions)
    workbook = Workbook()
    workbook.remove(workbook.active)
    warnings: list[str] = []
    worksheets: list[str] = []
    detected_tables = 0
    total_lines = 0
    skipped_lines = 0

    for index, text in enumerate(pages, start=1):
        lines = [line.rstrip() for line in text.splitlines() if line.strip()]
        total_lines += len(lines)
        title = safe_sheet_title(f"Page {index}", worksheets)
        worksheet = workbook.create_sheet(title)
        worksheets.append(title)
        if not lines:
            worksheet.append(["Note"])
            worksheet.append(["No extractable text was found on this page."])
            _style_header(worksheet)
            continue

        if options.detect_tables and _looks_tabular(lines):
            tabular_lines = [line for line in lines if _SPLIT_RE.search(line)]
            skipped_lines += len(lines) - len(tabular_lines)
            rows = [_SPLIT_RE.split(line.strip()) for line in tabular_lines]
            for row in rows:
                worksheet.append([cell.strip() for cell in row])
            detected_tables += 1
        else:
            worksheet.append(["Line", "Content"])
            for line_index, line in enumerate(lines, start=1):
                worksheet.append([line_index, line])
            _style_header(worksheet)
        _autofit(worksheet)

    if not worksheets:
        title = safe_sheet_title("Document", worksheets)
        worksheet = workbook.create_sheet(title)
        worksheets.append(title)
        worksheet.append(["Note"])
        worksheet.append(["The PDF did not contain any extractable text."])
        _style_header(worksheet)
        warnings.append("The PDF did not contain any extractable text.")

    if total_lines == 0:
        warnings.append(
            "No text layer was found. The PDF may be scanned; OCR is not performed."
        )
    if options.detect_tables and detected_tables:
        warnings.append(
            f"Simple tables were detected on {detected_tables} page(s). "
            "Complex layouts, merged cells and images are not preserved."
        )
        if skipped_lines:
            warnings.append(
                f"{skipped_lines} non-tabular line(s) were not included because the page "
                "was treated as a table."
            )
    else:
        warnings.append(
            "Text was exported line-by-line because no reliable table structure was detected."
        )
    warnings.append("PDF images, charts and complex layouts are not preserved in Excel output.")

    notes_sheet = workbook.create_sheet(safe_sheet_title("Conversion Notes", worksheets))
    notes_sheet["A1"] = "Source file"
    notes_sheet["A1"].font = Font(bold=True)
    notes_sheet["A2"] = Path(source_name).name
    notes_sheet["A3"] = "Limitations"
    notes_sheet["A3"].font = Font(bold=True)
    notes_sheet["A4"] = " ".join(warnings)
    if notes:
        notes_sheet["A5"] = "Requested instructions"
        notes_sheet["A5"].font = Font(bold=True)
        notes_sheet["A6"] = notes
    notes_sheet.column_dimensions["A"].width = 110

    workbook.save(output)
    require_output(output, "Excel")

    return HandlerResult(
        summary=(
            f"Created {len(worksheets)} worksheet(s) from {len(pages)} PDF page(s) "
            f"and {total_lines} text line(s)."
        ),
        warnings=warnings,
        details={
            "pages": len(pages),
            "worksheets": worksheets,
            "lines": total_lines,
            "detected_table_pages": detected_tables,
            "instructions_applied": bool(notes),
        },
    )
