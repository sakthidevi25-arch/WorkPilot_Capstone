import math
from pathlib import Path

from openpyxl import load_workbook

from app.conversion.formats import ConversionError
from app.conversion.handlers.common import HandlerResult, format_cell, normalize_instructions
from app.conversion.handlers.pptx_helpers import (
    add_chart_slide,
    add_empty_slide,
    add_section_slide,
    add_table_slide,
    add_title_slide,
    new_presentation,
    read_presentation,
)
from app.schemas.converter import ConversionOptions

ROWS_PER_SLIDE = 12
COLUMNS_PER_SLIDE = 8
MAX_CHART_POINTS = 12


def _sheet_rows(worksheet) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in worksheet.iter_rows(values_only=True):
        values = [format_cell(value) for value in row]
        while values and not values[-1]:
            values.pop()
        if any(value for value in values):
            rows.append(values)
    return rows


def _numeric_values(rows: list[list[str]], column: int) -> list[float]:
    return [value for _, value in _numeric_series(rows, column)]


def _numeric_series(rows: list[list[str]], column: int) -> list[tuple[str, float]]:
    series: list[tuple[str, float]] = []
    for index, row in enumerate(rows[1:]):
        if column >= len(row):
            continue
        raw = row[column].replace(",", "").replace("%", "").strip()
        if not raw:
            continue
        try:
            value = float(raw)
        except ValueError:
            continue
        label = row[0] if row and row[0] else f"Row {index + 2}"
        series.append((label, value))
    return series


def _numeric_columns(rows: list[list[str]]) -> list[int]:
    if len(rows) < 2:
        return []
    width = max(len(row) for row in rows)
    columns: list[int] = []
    for column in range(width):
        if len(_numeric_values(rows, column)) >= 2:
            columns.append(column)
    return columns


def _sheet_summary(rows: list[list[str]], numeric_columns: list[int]) -> list[tuple[str, int]]:
    width = max((len(row) for row in rows), default=0)
    bullets: list[tuple[str, int]] = [
        (f"{len(rows) - 1} data row(s) across {width} column(s).", 0)
    ]
    if numeric_columns:
        totals = []
        for column in numeric_columns[:4]:
            values = _numeric_values(rows, column)
            header = rows[0][column] if column < len(rows[0]) and rows[0][column] else f"Column {column + 1}"
            totals.append(f"{header}: {sum(values):,.2f}")
        bullets.append(("Numeric totals: " + "; ".join(totals), 1))
    else:
        bullets.append(("No numeric columns were detected for charting.", 0))
    return bullets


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

    notes = normalize_instructions(instructions)
    presentation = new_presentation()
    add_title_slide(
        presentation,
        notes or Path(source_name).stem,
        f"Generated from {len(workbook.worksheets)} worksheet(s)",
    )

    warnings: list[str] = []
    table_slides = 0
    chart_slides = 0
    empty_sheets: list[str] = []

    for worksheet in workbook.worksheets:
        rows = _sheet_rows(worksheet)
        if not rows:
            empty_sheets.append(worksheet.title)
            add_empty_slide(
                presentation,
                worksheet.title,
                "This worksheet did not contain any data.",
            )
            continue

        add_section_slide(
            presentation,
            worksheet.title,
            f"{max(len(row) for row in rows)} column(s), {max(len(rows) - 1, 0)} data row(s)",
        )
        numeric_columns = _numeric_columns(rows)
        add_section_slide(
            presentation,
            f"{worksheet.title} — key metrics",
            " | ".join(
                f"{text}" for text, level in _sheet_summary(rows, numeric_columns) if level == 0
            ),
        )

        max_columns = max(len(row) for row in rows)
        max_rows = len(rows)
        column_chunks = max(1, math.ceil(max_columns / COLUMNS_PER_SLIDE))
        row_chunks = max(1, math.ceil(max_rows / ROWS_PER_SLIDE))
        for column_index in range(column_chunks):
            for row_index in range(row_chunks):
                row_start = row_index * ROWS_PER_SLIDE
                row_end = min(row_start + ROWS_PER_SLIDE, max_rows)
                column_start = column_index * COLUMNS_PER_SLIDE
                column_end = min(column_start + COLUMNS_PER_SLIDE, max_columns)
                chunk = [row[column_start:column_end] for row in rows[row_start:row_end]]
                suffix_parts = []
                if row_chunks > 1:
                    suffix_parts.append(f"rows {row_start + 1}–{row_end}")
                if column_chunks > 1:
                    suffix_parts.append(f"columns {column_start + 1}–{column_end}")
                suffix = f" ({', '.join(suffix_parts)})" if suffix_parts else ""
                add_table_slide(
                    presentation,
                    f"{worksheet.title}{suffix}",
                    chunk,
                    subtitle=f"Source sheet: {worksheet.title}",
                )
                table_slides += 1

        if options.include_charts and numeric_columns:
            chart_column = numeric_columns[0]
            series = _numeric_series(rows, chart_column)
            categories = [label for label, _ in series]
            values = [value for _, value in series]
            if len(values) > MAX_CHART_POINTS:
                values = values[:MAX_CHART_POINTS]
                categories = categories[:MAX_CHART_POINTS]
                warnings.append(
                    f"Chart for '{worksheet.title}' uses the first {MAX_CHART_POINTS} data points."
                )
            header = (
                rows[0][chart_column]
                if chart_column < len(rows[0]) and rows[0][chart_column]
                else "Value"
            )
            add_chart_slide(
                presentation,
                f"{worksheet.title} — {header} chart",
                categories,
                values,
                series_name=header,
                subtitle="Deterministic chart from numeric data",
            )
            chart_slides += 1

    if empty_sheets:
        warnings.append(
            "Empty worksheet(s) were represented with a placeholder slide: "
            + ", ".join(empty_sheets)
            + "."
        )

    presentation.save(output)
    read_presentation(output)

    summary = (
        f"Created {len(presentation.slides)} slide(s) with {table_slides} data table slide(s) "
        f"and {chart_slides} chart slide(s)."
    )
    return HandlerResult(
        summary=summary,
        warnings=warnings,
        details={
            "worksheets": [worksheet.title for worksheet in workbook.worksheets],
            "slides": len(presentation.slides),
            "table_slides": table_slides,
            "chart_slides": chart_slides,
            "instructions_applied": bool(notes),
        },
    )
