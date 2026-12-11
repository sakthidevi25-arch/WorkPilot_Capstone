from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Table, TableStyle

BRAND = colors.HexColor("#7357E8")
BRAND_LIGHT = colors.HexColor("#F0EDFF")
DARK = colors.HexColor("#28243D")
MUTED = colors.HexColor("#77738D")
BORDER = colors.HexColor("#E5E0F5")


def pdf_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "WPTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=DARK,
            spaceAfter=8,
        ),
        "subtitle": ParagraphStyle(
            "WPSubtitle",
            parent=base["BodyText"],
            fontName="Helvetica-Oblique",
            fontSize=10,
            leading=14,
            textColor=MUTED,
            spaceAfter=10,
        ),
        "heading1": ParagraphStyle(
            "WPHeading1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=19,
            textColor=BRAND,
            spaceBefore=10,
            spaceAfter=6,
        ),
        "heading2": ParagraphStyle(
            "WPHeading2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=16,
            textColor=DARK,
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "WPBody",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=DARK,
            spaceAfter=5,
        ),
        "bullet": ParagraphStyle(
            "WPBullet",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=DARK,
            leftIndent=14,
            bulletIndent=4,
            spaceAfter=3,
        ),
        "cell": ParagraphStyle(
            "WPCell",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=DARK,
        ),
        "cell_header": ParagraphStyle(
            "WPCellHeader",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.white,
        ),
    }


def make_footer(page_numbers: bool):
    def _footer(canvas, doc) -> None:
        if not page_numbers:
            return
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(
            doc.pagesize[0] - 18 * mm, 10 * mm, f"Page {doc.page}"
        )
        canvas.restoreState()

    return _footer


def _column_widths(rows: list[list[str]], available: float, font_size: int) -> list[float]:
    columns = max(len(row) for row in rows)
    longest = [8.0] * columns
    for row in rows:
        for index, value in enumerate(row):
            if index < columns:
                longest[index] = max(longest[index], min(len(str(value)), 40))
    total = sum(longest) or 1
    widths = [max(available * (value / total), font_size * 2.2) for value in longest]
    scale = available / sum(widths) if sum(widths) > available else 1
    return [width * scale for width in widths]


def data_table(
    rows: list[list[str]],
    *,
    available_width: float,
    font_size: int = 8,
    repeat_rows: int = 1,
    long: bool = False,
) -> Table:
    styles = pdf_styles()
    columns = max(len(row) for row in rows)
    padded = [
        [str(row[index]) if index < len(row) else "" for index in range(columns)]
        for row in rows
    ]
    cell_style = ParagraphStyle(
        "WPCellDynamic",
        parent=styles["cell"],
        fontSize=font_size,
        leading=font_size + 2,
    )
    header_style = ParagraphStyle(
        "WPCellHeaderDynamic",
        parent=styles["cell_header"],
        fontSize=font_size,
        leading=font_size + 2,
    )
    data = []
    for row_index, row in enumerate(padded):
        style = header_style if row_index == 0 else cell_style
        data.append([Paragraph(escape(value), style) for value in row])

    table_class = Table
    if long:
        from reportlab.platypus import LongTable

        table_class = LongTable
    table = table_class(
        data,
        colWidths=_column_widths(padded, available_width, font_size),
        repeatRows=repeat_rows,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table
