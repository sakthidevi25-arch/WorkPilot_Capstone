from pathlib import Path
from typing import Iterable

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from app.conversion.formats import ConversionError

BRAND = RGBColor(0x73, 0x57, 0xE8)
BRAND_DARK = RGBColor(0x5B, 0x21, 0xB6)
DARK = RGBColor(0x28, 0x24, 0x3D)
MUTED = RGBColor(0x77, 0x73, 0x8D)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LAVENDER = RGBColor(0xF6, 0xF4, 0xFC)
LAVENDER_ALT = RGBColor(0xF8, 0xF7, 0xFF)

SLIDE_WIDTH = Inches(13.333)
SLIDE_HEIGHT = Inches(7.5)


def new_presentation() -> Presentation:
    presentation = Presentation()
    presentation.slide_width = SLIDE_WIDTH
    presentation.slide_height = SLIDE_HEIGHT
    return presentation


def read_presentation(path: Path) -> Presentation:
    try:
        return Presentation(str(path))
    except Exception as exc:  # noqa: BLE001
        raise ConversionError(
            "The PowerPoint file is corrupted or uses an unsupported format."
        ) from exc


def _blank_slide(presentation: Presentation):
    layout = presentation.slide_layouts[6]
    return presentation.slides.add_slide(layout)


def _add_textbox(slide, left, top, width, height, text, *, size, bold=False, color=DARK):
    box = slide.shapes.add_textbox(left, top, width, height)
    frame = box.text_frame
    frame.word_wrap = True
    frame.margin_left = 0
    frame.margin_right = 0
    frame.margin_top = 0
    frame.margin_bottom = 0
    paragraph = frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = "Calibri"
    return box


def add_title_slide(presentation: Presentation, title: str, subtitle: str = "") -> None:
    slide = _blank_slide(presentation)
    background = slide.background
    background.fill.solid()
    background.fill.fore_color.rgb = LAVENDER

    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Emu(0), Inches(2.55), SLIDE_WIDTH, Inches(0.09)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = BRAND
    bar.line.fill.background()

    _add_textbox(
        slide,
        Inches(0.9),
        Inches(1.5),
        Inches(11.5),
        Inches(1.0),
        title,
        size=40,
        bold=True,
        color=BRAND_DARK,
    )
    if subtitle:
        _add_textbox(
            slide,
            Inches(0.9),
            Inches(2.85),
            Inches(11.5),
            Inches(1.1),
            subtitle,
            size=18,
            color=MUTED,
        )
    _add_textbox(
        slide,
        Inches(0.9),
        Inches(6.6),
        Inches(11.5),
        Inches(0.4),
        "Converted locally by WorkPilot AI",
        size=11,
        color=MUTED,
    )


def add_section_slide(presentation: Presentation, title: str, subtitle: str = "") -> None:
    slide = _blank_slide(presentation)
    accent = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Emu(0), Emu(0), Inches(0.14), SLIDE_HEIGHT
    )
    accent.fill.solid()
    accent.fill.fore_color.rgb = BRAND
    accent.line.fill.background()

    _add_textbox(
        slide,
        Inches(0.7),
        Inches(2.7),
        Inches(11.9),
        Inches(1.0),
        title,
        size=34,
        bold=True,
        color=DARK,
    )
    if subtitle:
        _add_textbox(
            slide,
            Inches(0.7),
            Inches(3.75),
            Inches(11.9),
            Inches(1.2),
            subtitle,
            size=16,
            color=MUTED,
        )


def _slide_heading(slide, title: str, subtitle: str = "") -> None:
    _add_textbox(
        slide,
        Inches(0.6),
        Inches(0.4),
        Inches(12.1),
        Inches(0.7),
        title,
        size=26,
        bold=True,
        color=DARK,
    )
    line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(1.08), Inches(12.1), Inches(0.03)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = BRAND
    line.line.fill.background()
    if subtitle:
        _add_textbox(
            slide,
            Inches(0.6),
            Inches(1.16),
            Inches(12.1),
            Inches(0.35),
            subtitle,
            size=11,
            color=MUTED,
        )


def add_bullets_slide(
    presentation: Presentation,
    title: str,
    bullets: Iterable[tuple[str, int]],
    *,
    subtitle: str = "",
    font_size: int = 17,
) -> None:
    slide = _blank_slide(presentation)
    _slide_heading(slide, title, subtitle)
    box = slide.shapes.add_textbox(Inches(0.7), Inches(1.7), Inches(11.9), Inches(5.3))
    frame = box.text_frame
    frame.word_wrap = True
    items = list(bullets)
    for index, (text, level) in enumerate(items):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.level = min(max(level, 0), 4)
        paragraph.space_after = Pt(7)
        run = paragraph.add_run()
        prefix = "" if level else "\u2022 "
        run.text = f"{prefix}{text}"
        run.font.size = Pt(font_size if level == 0 else max(font_size - 3, 11))
        run.font.color.rgb = DARK
        run.font.name = "Calibri"


def _style_table(table, header: bool = True) -> None:
    for row_index, row in enumerate(table.rows):
        for cell in row.cells:
            cell.margin_left = Inches(0.06)
            cell.margin_right = Inches(0.06)
            cell.margin_top = Inches(0.03)
            cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            fill = cell.fill
            fill.solid()
            if header and row_index == 0:
                fill.fore_color.rgb = BRAND
            else:
                fill.fore_color.rgb = WHITE if row_index % 2 else LAVENDER_ALT
            for paragraph in cell.text_frame.paragraphs:
                paragraph.alignment = PP_ALIGN.LEFT
                for run in paragraph.runs:
                    run.font.size = Pt(10 if not (header and row_index == 0) else 11)
                    run.font.name = "Calibri"
                    run.font.bold = header and row_index == 0
                    run.font.color.rgb = WHITE if (header and row_index == 0) else DARK


def add_table_slide(
    presentation: Presentation,
    title: str,
    rows: list[list[str]],
    *,
    subtitle: str = "",
    max_columns: int = 8,
) -> None:
    if not rows:
        return
    slide = _blank_slide(presentation)
    _slide_heading(slide, title, subtitle)
    columns = min(max(len(row) for row in rows), max_columns)
    padded = [row[:columns] + [""] * (columns - len(row[:columns])) for row in rows]
    shape = slide.shapes.add_table(
        len(padded),
        columns,
        Inches(0.6),
        Inches(1.65),
        Inches(12.1),
        Inches(min(5.3, 0.4 * len(padded) + 0.3)),
    )
    table = shape.table
    available = 12.1
    width = available / columns
    for column in table.columns:
        column.width = Inches(width)
    for row_index, row in enumerate(padded):
        for column_index, value in enumerate(row):
            cell = table.cell(row_index, column_index)
            cell.text = value
    _style_table(table)


def add_chart_slide(
    presentation: Presentation,
    title: str,
    categories: list[str],
    values: list[float],
    *,
    series_name: str,
    subtitle: str = "",
) -> None:
    slide = _blank_slide(presentation)
    _slide_heading(slide, title, subtitle)
    chart_data = CategoryChartData()
    chart_data.categories = categories
    chart_data.add_series(series_name, values)
    graphic = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        Inches(0.8),
        Inches(1.7),
        Inches(11.7),
        Inches(5.1),
        chart_data,
    )
    chart = graphic.chart
    chart.has_legend = len(values) > 0
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    chart.font.size = Pt(10)
    chart.font.name = "Calibri"
    try:
        plot = chart.plots[0]
        plot.gap_width = 60
        plot.has_data_labels = True
        plot.data_labels.font.size = Pt(9)
    except (AttributeError, IndexError):
        pass


def add_empty_slide(presentation: Presentation, title: str, message: str) -> None:
    add_bullets_slide(presentation, title, [(message, 0)])
