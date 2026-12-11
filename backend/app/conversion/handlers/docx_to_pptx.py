from pathlib import Path
from typing import Iterable

from app.conversion.handlers.common import (
    DocxBlock,
    HandlerResult,
    iter_docx_blocks,
    normalize_instructions,
    read_docx,
)
from app.conversion.handlers.pptx_helpers import (
    add_bullets_slide,
    add_empty_slide,
    add_table_slide,
    add_title_slide,
    new_presentation,
    read_presentation,
)
from app.schemas.converter import ConversionOptions

MAX_BULLETS_PER_SLIDE = 7
MAX_TABLE_ROWS = 10
MAX_TABLE_COLUMNS = 6
LONG_PARAGRAPH = 240


def _split_long_text(text: str) -> list[str]:
    if len(text) <= LONG_PARAGRAPH:
        return [text]
    parts: list[str] = []
    remaining = text
    while len(remaining) > LONG_PARAGRAPH:
        window = remaining[:LONG_PARAGRAPH]
        split_at = max(window.rfind(". "), window.rfind("; "), window.rfind(" "))
        if split_at < 60:
            split_at = LONG_PARAGRAPH
        parts.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    if remaining:
        parts.append(remaining)
    return parts


def _text_bullets(blocks: Iterable[DocxBlock]) -> list[tuple[str, int]]:
    bullets: list[tuple[str, int]] = []
    for block in blocks:
        if block.kind == "list":
            bullets.append((block.text, 1))
        else:
            for part in _split_long_text(block.text):
                bullets.append((part, 0))
    return bullets


def _add_text_chunks(
    presentation,
    title: str,
    bullets: list[tuple[str, int]],
    *,
    warnings: list[str],
) -> int:
    if not bullets:
        return 0
    added = 0
    for index in range(0, len(bullets), MAX_BULLETS_PER_SLIDE):
        chunk = bullets[index : index + MAX_BULLETS_PER_SLIDE]
        suffix = " (continued)" if index else ""
        add_bullets_slide(presentation, f"{title}{suffix}", chunk)
        added += 1
    if added > 1:
        warnings.append(
            f"'{title}' was split across {added} slides to keep text readable."
        )
    return added


def _add_tables(
    presentation,
    title: str,
    tables: list[DocxBlock],
    *,
    warnings: list[str],
) -> int:
    added = 0
    for table_index, table in enumerate(tables, start=1):
        rows = table.rows
        max_columns = max(len(row) for row in rows)
        row_chunks = max(1, (len(rows) + MAX_TABLE_ROWS - 1) // MAX_TABLE_ROWS)
        column_chunks = max(1, (max_columns + MAX_TABLE_COLUMNS - 1) // MAX_TABLE_COLUMNS)
        for column_index in range(column_chunks):
            for row_index in range(row_chunks):
                row_start = row_index * MAX_TABLE_ROWS
                row_end = min(row_start + MAX_TABLE_ROWS, len(rows))
                column_start = column_index * MAX_TABLE_COLUMNS
                column_end = min(column_start + MAX_TABLE_COLUMNS, max_columns)
                chunk = [row[column_start:column_end] for row in rows[row_start:row_end]]
                parts = [f"Table {table_index}"] if len(tables) > 1 else ["Table"]
                if row_chunks > 1:
                    parts.append(f"rows {row_start + 1}–{row_end}")
                if column_chunks > 1:
                    parts.append(f"columns {column_start + 1}–{column_end}")
                add_table_slide(
                    presentation,
                    f"{title} — {', '.join(parts)}",
                    chunk,
                    subtitle="Converted from a Word table",
                )
                added += 1
        if row_chunks * column_chunks > 1:
            warnings.append(
                f"Table {table_index} in '{title}' was split across "
                f"{row_chunks * column_chunks} slide(s) so no rows or columns were dropped."
            )
    return added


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
    notes = normalize_instructions(instructions)

    headings = [block for block in blocks if block.kind == "heading"]
    warnings: list[str] = []
    if not headings and blocks:
        warnings.append(
            "No heading styles were found; content was grouped into an 'Overview' slide."
        )

    title = headings[0].text if headings else Path(source_name).stem
    presentation = new_presentation()
    add_title_slide(
        presentation,
        title,
        notes or f"Converted from {Path(source_name).name}",
    )

    if not blocks:
        add_empty_slide(
            presentation,
            "No content found",
            "The Word document did not contain extractable paragraphs, lists or tables.",
        )
        warnings.append("The Word document contained no extractable content.")
        presentation.save(output)
        read_presentation(output)
        return HandlerResult(
            summary="Created a presentation with a single placeholder slide.",
            warnings=warnings,
            details={"slides": 1, "headings": 0, "tables": 0},
        )

    sections: list[tuple[str, int, list[DocxBlock]]] = []
    current_title = "Overview"
    current_level = 1
    current_items: list[DocxBlock] = []
    has_heading = False
    for block in blocks:
        if block.kind == "heading":
            if has_heading or current_items:
                sections.append((current_title, current_level, current_items))
            current_title = block.text
            current_level = block.level
            current_items = []
            has_heading = True
        else:
            current_items.append(block)
    if has_heading or current_items:
        sections.append((current_title, current_level, current_items))

    slides = 1
    table_slides = 0
    for section_title, _level, items in sections:
        text_blocks = [item for item in items if item.kind != "table"]
        table_blocks = [item for item in items if item.kind == "table"]
        bullets = _text_bullets(text_blocks)
        if bullets:
            slides += _add_text_chunks(presentation, section_title, bullets, warnings=warnings)
        if table_blocks:
            slides += _add_tables(presentation, section_title, table_blocks, warnings=warnings)
            table_slides += len(table_blocks)
        if not bullets and not table_blocks:
            add_bullets_slide(
                presentation,
                section_title,
                [("This heading was not followed by body content.", 0)],
            )
            slides += 1

    presentation.save(output)
    read_presentation(output)

    return HandlerResult(
        summary=(
            f"Created {len(presentation.slides)} slide(s) from {len(headings)} heading(s) "
            f"and {table_slides} table(s)."
        ),
        warnings=warnings,
        details={
            "slides": len(presentation.slides),
            "headings": len(headings),
            "tables": table_slides,
            "instructions_applied": bool(notes),
        },
    )
