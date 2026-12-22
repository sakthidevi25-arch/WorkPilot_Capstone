"""Generate the WorkPilot AI capstone demo presentation.

Run from the repository root:
    backend\\.venv\\Scripts\\python.exe docs\\generate_workpilot_ppt.py

Output: docs/WorkPilot_AI_Demo.pptx
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

FONT = "Segoe UI"
MONO = "Consolas"

BG = RGBColor(0xF8, 0xF7, 0xFF)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
SOFT = RGBColor(0xF0, 0xED, 0xFF)
MUTED_SURF = RGBColor(0xF6, 0xF4, 0xFC)
PRIMARY = RGBColor(0x73, 0x57, 0xE8)
PRIMARY_DARK = RGBColor(0x5B, 0x41, 0xD6)
SOFT_PURPLE = RGBColor(0xED, 0xE9, 0xFF)
INK = RGBColor(0x28, 0x24, 0x3D)
MUTED = RGBColor(0x77, 0x73, 0x8D)
LINE = RGBColor(0xE5, 0xE0, 0xF5)
TEAL = RGBColor(0x1F, 0x8A, 0x78)
TEAL_SOFT = RGBColor(0xE8, 0xF8, 0xF4)
AMBER = RGBColor(0xB4, 0x5D, 0x06)
AMBER_SOFT = RGBColor(0xFF, 0xF6, 0xE5)
ROSE = RGBColor(0xB4, 0x44, 0x3D)
ROSE_SOFT = RGBColor(0xFF, 0xF1, 0xF0)

SLIDE_W = 13.333
SLIDE_H = 7.5
MARGIN = 0.7
CONTENT_W = 11.93


def hex_text(color: RGBColor) -> str:
    return f"#{color[0]:02X}{color[1]:02X}{color[2]:02X}"


def new_slide(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG
    return slide


def add_text(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    *,
    size: float = 12,
    color: RGBColor = INK,
    bold: bool = False,
    italic: bool = False,
    font: str = FONT,
    align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP,
    line_spacing: float | None = None,
    margins: float = 0.02,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(margins)
    tf.margin_top = tf.margin_bottom = Inches(margins)
    tf.vertical_anchor = anchor
    for index, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.alignment = align
        if line_spacing is not None:
            p.line_spacing = line_spacing
        run = p.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.name = font
        run.font.color.rgb = color
    return box


def add_bullets(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    items: list,
    *,
    size: float = 11.5,
    color: RGBColor = MUTED,
    lead_color: RGBColor = INK,
    bullet_color: RGBColor = PRIMARY,
    space_after: float = 5,
    line_spacing: float = 1.05,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.01)
    for index, item in enumerate(items):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after)
        lead: str | None = None
        rest: str
        if isinstance(item, tuple):
            lead, rest = item
        else:
            rest = str(item)
        bullet = p.add_run()
        bullet.text = "•  "
        bullet.font.size = Pt(size)
        bullet.font.bold = True
        bullet.font.name = FONT
        bullet.font.color.rgb = bullet_color
        if lead:
            lead_run = p.add_run()
            lead_run.text = lead
            lead_run.font.size = Pt(size)
            lead_run.font.bold = True
            lead_run.font.name = FONT
            lead_run.font.color.rgb = lead_color
            if rest:
                spacer = p.add_run()
                spacer.text = " "
                spacer.font.size = Pt(size)
                spacer.font.name = FONT
        if rest:
            rest_run = p.add_run()
            rest_run.text = rest
            rest_run.font.size = Pt(size)
            rest_run.font.name = FONT
            rest_run.font.color.rgb = color
    return box


def add_card(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: RGBColor = WHITE,
    line: RGBColor = LINE,
    radius: float = 0.07,
    width: float = 1.0,
):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    shape.adjustments[0] = radius
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = line
    shape.line.width = Pt(width)
    shape.shadow.inherit = False
    return shape


def add_circle(slide, x: float, y: float, d: float, text: str, *, fill=PRIMARY, color=WHITE, size=12):
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    shape.shadow.inherit = False
    tf = shape.text_frame
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = True
    run.font.name = FONT
    run.font.color.rgb = color
    return shape


def add_chip(slide, x: float, y: float, w: float, text: str, *, fill=SOFT_PURPLE, color=PRIMARY_DARK, size=10):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.34)
    )
    shape.adjustments[0] = 0.5
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    shape.shadow.inherit = False
    tf = shape.text_frame
    tf.margin_left = tf.margin_right = Inches(0.06)
    tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = True
    run.font.name = FONT
    run.font.color.rgb = color
    return shape


def add_arrow(slide, x: float, y: float, w: float, h: float, *, direction="down"):
    shape_type = MSO_SHAPE.DOWN_ARROW if direction == "down" else MSO_SHAPE.RIGHT_ARROW
    shape = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(0xC9, 0xBC, 0xF7)
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def add_header(slide, eyebrow: str, title: str, subtitle: str | None = None):
    bar = add_card(slide, 0.48, 0.44, 0.08, 0.82, fill=PRIMARY, line=PRIMARY, radius=0.5)
    bar.line.fill.background()
    add_text(slide, 0.75, 0.38, 11.8, 0.25, eyebrow.upper(), size=9.5, color=PRIMARY, bold=True)
    add_text(slide, 0.75, 0.63, 11.8, 0.55, title, size=25, color=INK, bold=True)
    if subtitle:
        add_text(slide, 0.75, 1.22, 11.8, 0.35, subtitle, size=11.5, color=MUTED)


def add_footer(slide, number: int):
    line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(MARGIN), Inches(6.98), Inches(CONTENT_W), Inches(0.012)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = LINE
    line.line.fill.background()
    line.shadow.inherit = False
    add_text(slide, MARGIN, 7.08, 7, 0.22, "WorkPilot AI  ·  Capstone Project Demo", size=8.5, color=MUTED)
    add_text(slide, 11.6, 7.08, 1.03, 0.22, f"{number:02d}", size=8.5, color=MUTED, align=PP_ALIGN.RIGHT)


def add_notes(slide, text: str):
    slide.notes_slide.notes_text_frame.text = text


def feature_card(slide, x, y, w, h, number: str, title: str, lines: list, *, accent=PRIMARY, accent_soft=SOFT_PURPLE):
    add_card(slide, x, y, w, h)
    add_circle(slide, x + 0.2, y + 0.2, 0.38, number, fill=accent_soft, color=accent, size=11)
    add_text(slide, x + 0.68, y + 0.2, w - 0.86, 0.32, title, size=13, color=INK, bold=True)
    add_bullets(slide, x + 0.2, y + 0.68, w - 0.4, h - 0.78, lines, size=10.5, space_after=3)


def build() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    slide_no = 0

    # 1. Title slide -------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    hero = add_card(slide, 0.7, 1.25, 11.93, 5.0, fill=WHITE, line=LINE, radius=0.05)
    hero.line.width = Pt(1.1)
    add_chip(slide, 1.15, 1.75, 2.05, "CAPSTONE PROJECT DEMO", size=9.5)
    add_text(slide, 1.15, 2.22, 10.8, 0.95, "WorkPilot AI", size=50, color=INK, bold=True)
    add_text(
        slide,
        1.15,
        3.2,
        10.4,
        0.85,
        "A local-first, multi-purpose AI engineering assistant.\nGrounded answers, evidence-based workflows and human-approved code changes.",
        size=17,
        color=MUTED,
        line_spacing=1.15,
    )
    chips = [
        ("FastAPI", 1.15, 1.05),
        ("React + TypeScript", 2.34, 1.85),
        ("LangGraph", 4.33, 1.25),
        ("RAG / ChromaDB", 5.72, 1.7),
        ("GitHub API", 7.56, 1.3),
        ("SQLite", 9.0, 1.0),
    ]
    for label, cx, cw in chips:
        add_chip(slide, cx, 4.35, cw, label, fill=SOFT_PURPLE, color=PRIMARY_DARK, size=10)
    add_text(
        slide,
        1.15,
        5.15,
        10.5,
        0.35,
        "Presented by: [Your Name]     ·     [Team / Department]     ·     [Date]",
        size=11.5,
        color=MUTED,
    )
    add_text(
        slide,
        1.15,
        5.62,
        10.5,
        0.3,
        "Demo mode works without API keys  ·  Live mode: Groq → OpenRouter → Gemini fallback",
        size=10,
        color=PRIMARY,
        bold=True,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Welcome. WorkPilot AI is a local-first AI engineering assistant that combines a multi-mode "
        "chat workspace with dedicated operation apps: SQL Database Assistant, Coding Agent and "
        "Incident Management. The core message for this demo: grounded answers, safe automation, "
        "and human approval for every change.",
    )

    # 2. Problem -----------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "01 · Problem",
        "Engineering knowledge and actions are fragmented",
        "Teams lose time switching tools — and risky automation erodes trust.",
    )
    problems = [
        (
            "Fragmented context",
            "Docs, code, database schema, incidents and reports live in separate tools, so answers lack evidence and context is lost between systems.",
        ),
        (
            "Slow incident triage",
            "Manual classification, similar-incident lookup, assignment and ticket creation delay resolution and repeat past mistakes.",
        ),
        (
            "Risky code automation",
            "AI code changes are powerful, but unreviewed edits, direct pushes and missing validation create security and quality risk.",
        ),
        (
            "Data sensitivity",
            "Enterprise documents, incidents and credentials cannot be freely shipped to black-box SaaS assistants.",
        ),
    ]
    for index, (title, detail) in enumerate(problems):
        col = index % 2
        row = index // 2
        x = MARGIN + col * 6.07
        y = 1.85 + row * 1.95
        add_card(slide, x, y, 5.86, 1.75)
        add_circle(slide, x + 0.22, y + 0.22, 0.36, str(index + 1), fill=ROSE_SOFT, color=ROSE, size=10.5)
        add_text(slide, x + 0.72, y + 0.2, 4.9, 0.32, title, size=13, color=INK, bold=True)
        add_text(slide, x + 0.72, y + 0.6, 4.92, 1.02, detail, size=10.5, color=MUTED, line_spacing=1.12)
    goal = add_card(slide, MARGIN, 5.9, CONTENT_W, 0.8, fill=SOFT_PURPLE, line=RGBColor(0xD8, 0xCE, 0xFF))
    add_text(
        slide,
        MARGIN + 0.25,
        6.04,
        CONTENT_W - 0.5,
        0.52,
        "Goal: one local-first workspace that grounds answers in evidence, automates busywork, and keeps humans in control of every state change.",
        size=12.5,
        color=INK,
        bold=True,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Frame the pain first: information is scattered, triage is manual, AI automation feels risky, "
        "and sensitive data cannot leave the organization casually. WorkPilot is designed around those four problems.",
    )

    # 3. Solution overview --------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "02 · Solution",
        "One workspace, many specialist workflows",
        "A shared chat shell plus dedicated operation apps, all backed by the same safety and audit layer.",
    )
    add_card(slide, MARGIN, 1.85, 5.86, 3.75)
    add_text(slide, MARGIN + 0.25, 2.03, 5.3, 0.32, "Core chat workspace", size=13.5, color=INK, bold=True)
    add_bullets(
        slide,
        MARGIN + 0.25,
        2.47,
        5.35,
        3.0,
        [
            ("Auto Assist & routing", "— LangGraph selects the right specialist tool per request."),
            ("Grounded answers", "— RAG over project documents with citations, pages and similarity."),
            ("Seven task modes", "— docs, code, incidents, tests, documentation, reports, converter."),
            ("Persistence", "— conversations, attachments, project docs and audit history."),
            ("Demo-safe", "— deterministic fallback when no LLM key is configured."),
        ],
        size=11,
    )
    add_card(slide, 6.77, 1.85, 5.86, 3.75)
    add_text(slide, 7.02, 2.03, 5.3, 0.32, "Dedicated operation workspaces", size=13.5, color=INK, bold=True)
    add_bullets(
        slide,
        7.02,
        2.47,
        5.35,
        3.0,
        [
            ("SQL Database Assistant", "— explore schema, ask in natural language, approve writes."),
            ("Coding Agent (new)", "— import GitHub repo, propose edits, approve, export PR."),
            ("Incident Management", "— dashboard, Excel import, RAG analysis, ServiceNow."),
            ("File Converter", "— document format conversion and DOCX export."),
            ("Unified navigation", "— switch from the sidebar; state stays isolated and safe."),
        ],
        size=11,
    )
    principles = [
        ("Evidence-first", MARGIN, 1.35),
        ("Approval-gated", 2.2, 1.55),
        ("Local-first", 3.98, 1.3),
        ("Demo-safe", 5.46, 1.25),
    ]
    add_text(slide, MARGIN, 5.76, 3.0, 0.28, "Design principles", size=10, color=MUTED, bold=True)
    for label, cx, cw in principles:
        add_chip(slide, cx, 6.1, cw, label, fill=SOFT_PURPLE, color=PRIMARY_DARK, size=10)
    add_text(
        slide,
        7.15,
        6.13,
        5.45,
        0.28,
        "Every state-changing action is previewed, approved and audited.",
        size=10,
        color=MUTED,
        align=PP_ALIGN.RIGHT,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "There are two layers: the core chat workspace with seven task modes, and dedicated operation "
        "workspaces mounted from the sidebar. They share the LLM service, RAG, validation and audit layer.",
    )

    # 4. Feature tour -------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "03 · Feature tour",
        "What WorkPilot AI can do today",
        "Six capability areas built and verified in the current codebase.",
    )
    features = [
        ("01", "Chat & Routing", ["Auto routing across seven task modes", "Persistent conversations & attachments", "Markdown reports from any conversation", "Visible tool execution status"]),
        ("02", "Knowledge & RAG", ["Project documents with citations", "ChromaDB + Gemini or hash embeddings", "Temporary vs indexed attachments", "Evidence scores with every answer"]),
        ("03", "GitHub & Coding Agent", ["Import repo files into a local workspace", "AI or manual edit proposals with diff", "Validation checks before approval", "Export to feature branch + PR"]),
        ("04", "SQL Database Assistant", ["Tables, views, indexes, relationships", "Natural language to validated SQL", "Read-only results with row/time limits", "Approval-gated writes, backup/restore"]),
        ("05", "Incident Management", ["Dashboard metrics, trends, breakdowns", "Excel import / export, idempotent", "RAG similar incidents + AI triage", "Preview-before-create ServiceNow"]),
        ("06", "File Converter", ["Convert documents between formats", "Configurable conversion options", "Safe temp storage & cleanup", "DOCX export for reports"]),
    ]
    for index, (number, title, lines) in enumerate(features):
        col = index % 3
        row = index // 3
        x = MARGIN + col * 4.05
        y = 1.85 + row * 2.38
        accent, accent_soft = (PRIMARY, SOFT_PURPLE) if index != 4 else (TEAL, TEAL_SOFT)
        feature_card(slide, x, y, 3.83, 2.2, number, title, lines, accent=accent, accent_soft=accent_soft)
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "This is the capability map. The demo will touch chat and RAG, SQL Assistant, the new Coding Agent, "
        "and Incident Management. Everything is already implemented and covered by the test suite.",
    )

    # 5. Architecture -------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "04 · Architecture",
        "FastAPI backend, React frontend, evidence-first AI layer",
        "Modular services behind a typed REST API; local persistence with external integrations kept optional.",
    )
    add_card(slide, MARGIN, 1.8, CONTENT_W, 0.78, fill=WHITE)
    add_text(slide, MARGIN + 0.25, 1.92, 2.9, 0.3, "Frontend · React 19 + TypeScript", size=11.5, color=INK, bold=True)
    add_text(
        slide,
        MARGIN + 0.25,
        2.2,
        11.4,
        0.28,
        "Chat workspace  ·  SQL Database Assistant  ·  Coding Agent  ·  Incident Management  ·  File Converter",
        size=10.5,
        color=MUTED,
    )
    add_arrow(slide, 6.52, 2.62, 0.28, 0.22)
    add_card(slide, MARGIN, 2.88, CONTENT_W, 0.72, fill=SOFT_PURPLE, line=RGBColor(0xD8, 0xCE, 0xFF))
    add_text(slide, MARGIN + 0.25, 3.0, 3.1, 0.3, "FastAPI REST API", size=11.5, color=INK, bold=True)
    add_text(
        slide,
        MARGIN + 0.25,
        3.26,
        11.4,
        0.26,
        "Routers (/api/*)  ·  Pydantic v2 contracts  ·  identity header  ·  error handling  ·  audit log  ·  request IDs",
        size=10,
        color=MUTED,
    )
    add_arrow(slide, 6.52, 3.64, 0.28, 0.22)
    add_card(slide, MARGIN, 3.9, CONTENT_W, 1.0, fill=WHITE)
    add_text(slide, MARGIN + 0.25, 4.02, 4.4, 0.3, "LangGraph workflow & specialist services", size=11.5, color=INK, bold=True)
    service_chips = [
        ("RAG retrieval", 1.35),
        ("LLM providers + fallback", 2.0),
        ("GitHub client", 1.5),
        ("SQL safety", 1.1),
        ("Coding Agent", 1.3),
        ("Incident AI", 1.15),
        ("Converter", 1.05),
    ]
    cx = MARGIN + 0.25
    for label, cw in service_chips:
        add_chip(slide, cx, 4.4, cw, label, fill=MUTED_SURF, color=INK, size=9.5)
        cx += cw + 0.14
    add_arrow(slide, 6.52, 4.94, 0.28, 0.2)
    stores = [
        ("Data", ["SQLite / SQL Server", "ChromaDB vector store", "Conversation & audit tables"], PRIMARY, SOFT_PURPLE),
        ("AI providers", ["Groq · OpenRouter · Gemini", "Shared LLMService interface", "Demo mode fallback"], TEAL, TEAL_SOFT),
        ("Integrations", ["GitHub Contents & PR API", "ServiceNow (mock / live)", "LangSmith tracing & eval"], AMBER, AMBER_SOFT),
        ("Local workspaces", ["coding_agent base + working", "Pending approvals & history", "SQL Assistant SQLite DB"], PRIMARY, SOFT_PURPLE),
    ]
    for index, (title, lines, accent, accent_soft) in enumerate(stores):
        x = MARGIN + index * 3.04
        add_card(slide, x, 5.2, 2.82, 1.55)
        add_circle(slide, x + 0.16, 5.34, 0.26, str(index + 1), fill=accent_soft, color=accent, size=8.5)
        add_text(slide, x + 0.5, 5.32, 2.2, 0.28, title, size=11, color=INK, bold=True)
        add_text(slide, x + 0.18, 5.68, 2.5, 0.95, "\n".join(lines), size=9, color=MUTED, line_spacing=1.08)
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Top to bottom: React UI, typed FastAPI routers, the LangGraph workflow and specialist services, "
        "then persistence and integrations. LLM providers are optional; the app always falls back to a labelled demo mode.",
    )

    # 6. Request lifecycle --------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "05 · How it works",
        "Request lifecycle: retrieve, generate, validate, record",
        "The same pipeline powers chat, code proposals, SQL queries and incident analysis.",
    )
    steps = [
        ("1", "Input", "User prompt, attachment, selected file or operation form is submitted to the API."),
        ("2", "Route", "LangGraph router picks the task mode or feature service and loads conversation context."),
        ("3", "Retrieve", "RAG pulls project documents, similar incidents, repo files or the live DB schema."),
        ("4", "Generate", "LLMService calls Groq, then OpenRouter, then Gemini. No key? Deterministic demo mode."),
        ("5", "Validate", "SQL safety rules, code syntax/JSON/YAML checks, path-traversal protection, diff review."),
        ("6", "Respond", "Answer with citations or a pending approval; history and audit entries are recorded."),
    ]
    for index, (number, title, detail) in enumerate(steps):
        col = index % 3
        row = index // 3
        x = MARGIN + col * 4.05
        y = 1.85 + row * 2.2
        add_card(slide, x, y, 3.83, 2.0)
        add_circle(slide, x + 0.22, y + 0.22, 0.4, number, fill=SOFT_PURPLE, color=PRIMARY, size=11.5)
        add_text(slide, x + 0.74, y + 0.22, 2.9, 0.34, title, size=13.5, color=INK, bold=True)
        add_text(slide, x + 0.22, y + 0.78, 3.42, 1.05, detail, size=10.5, color=MUTED, line_spacing=1.15)
    note = add_card(slide, MARGIN, 6.22, CONTENT_W, 0.55, fill=TEAL_SOFT, line=RGBColor(0xBF, 0xE8, 0xDD))
    add_text(
        slide,
        MARGIN + 0.25,
        6.34,
        CONTENT_W - 0.5,
        0.3,
        "State changes (SQL writes, code edits, exports, ticket creation) always stop at a human approval gate.",
        size=11,
        color=TEAL,
        bold=True,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Walk through the six steps. Emphasize step 5 and 6: the system never claims fake success, and every "
        "state-changing operation becomes a pending approval tied to the user.",
    )

    # 7. Coding Agent -------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "06 · New this iteration",
        "Coding Agent: HITL edits from GitHub to a pull request",
        "Import a repository, propose complete-file edits with validation, approve locally, then export to a feature branch.",
    )
    stages = [
        ("1", "Import repo", "Files + text configs fetched from GitHub branch"),
        ("2", "Local snapshot", "base/ and working/ trees stay isolated"),
        ("3", "Propose edit", "AI instruction or manual editor"),
        ("4", "Review & approve", "Diff, validation checks, conflict guard"),
        ("5", "Preview export", "Changed files diff + commit message"),
        ("6", "Branch + PR", "Approve to push feature branch / PR"),
    ]
    stage_w = 1.88
    for index, (number, title, detail) in enumerate(stages):
        x = MARGIN + index * (stage_w + 0.11)
        add_card(slide, x, 1.78, stage_w, 1.28, fill=WHITE)
        add_chip(slide, x + 0.16, 1.92, 0.36, number, fill=SOFT_PURPLE, color=PRIMARY, size=9.5)
        add_text(slide, x + 0.16, 2.3, stage_w - 0.3, 0.26, title, size=10.5, color=INK, bold=True)
        add_text(slide, x + 0.16, 2.56, stage_w - 0.3, 0.45, detail, size=8.5, color=MUTED, line_spacing=1.05)
    add_card(slide, MARGIN, 3.3, 5.86, 2.95)
    add_text(slide, MARGIN + 0.25, 3.47, 5.3, 0.3, "Safety by design", size=13, color=INK, bold=True)
    add_bullets(
        slide,
        MARGIN + 0.25,
        3.9,
        5.35,
        2.2,
        [
            ("Encrypted token", "— GitHub PAT stored encrypted, never returned by the API."),
            ("No direct pushes", "— export only creates/updates a feature branch and optional PR."),
            ("Path-guarded workspace", "— traversal blocked; binary/oversized files skipped."),
            ("Stale-approval conflicts", "— 409 if the file changed after a proposal or export preview."),
            ("Validation checks", "— Python compile, JSON/XML/YAML parse, delimiter balance."),
        ],
        size=10.5,
        space_after=3,
    )
    add_card(slide, 6.77, 3.3, 5.86, 2.95)
    add_text(slide, 7.02, 3.47, 5.3, 0.3, "Try it in the demo", size=13, color=INK, bold=True)
    add_bullets(
        slide,
        7.02,
        3.9,
        5.35,
        2.2,
        [
            ("Connect", "— save a fine-grained GitHub token in the sidebar."),
            ("Import", "— choose owner/repo + branch; files appear in the workspace."),
            ("Propose", "— AI instruction or manual edit shows a full diff + checks."),
            ("Approve", "— applied only to the local working copy."),
            ("Export", "— preview changes, then approve to create the branch/PR."),
        ],
        size=10.5,
        space_after=3,
    )
    band = add_card(slide, MARGIN, 6.4, CONTENT_W, 0.42, fill=SOFT_PURPLE, line=RGBColor(0xD8, 0xCE, 0xFF))
    add_text(
        slide,
        MARGIN + 0.25,
        6.49,
        CONTENT_W - 0.5,
        0.26,
        "Nothing touches the working tree or GitHub until you explicitly approve. Every step is recorded in history + audit.",
        size=10.5,
        color=PRIMARY_DARK,
        bold=True,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "This is the newest feature. Note the two approval gates: one before applying an edit locally, and "
        "another before pushing to GitHub. Use a GitHub token with only contents:write and pull_requests:write.",
    )

    # 8. SQL Assistant ------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "07 · SQL Database Assistant",
        "Explore and query data safely in natural language",
        "A dedicated SQLite workspace with deterministic safety rules and approval-gated writes.",
    )
    add_card(slide, MARGIN, 1.85, 5.86, 3.55)
    add_text(slide, MARGIN + 0.25, 2.02, 5.3, 0.3, "Capabilities", size=13, color=INK, bold=True)
    add_bullets(
        slide,
        MARGIN + 0.25,
        2.45,
        5.35,
        2.8,
        [
            ("Database explorer", "— tables, views, indexes, triggers, scripts and relationships."),
            ("Schema inspection", "— PRAGMA details for any table or view."),
            ("Natural language → SQL", "— grounded in the current schema."),
            ("Read-only execution", "— preview results, export CSV."),
            ("Write approvals", "— INSERT/UPDATE/DELETE requires explicit approval."),
            ("Backup & restore", "— one-click SQLite backup before risky operations."),
            ("Saved scripts", "— reusable named SQL scripts."),
        ],
        size=11,
    )
    add_card(slide, 6.77, 1.85, 5.86, 3.55, fill=MUTED_SURF)
    add_text(slide, 7.02, 2.02, 5.3, 0.3, "Safety rules", size=13, color=INK, bold=True)
    add_bullets(
        slide,
        7.02,
        2.45,
        5.35,
        2.8,
        [
            ("Single statement", "— multi-statement input rejected."),
            ("No ATTACH / DETACH", "— blocks access to other database files."),
            ("Scoped mutations", "— DELETE/UPDATE without a WHERE clause rejected."),
            ("Transaction execution", "— approved writes run atomically with rollback."),
            ("Bounded work", "— 500 row limit and 5s query timeout."),
            ("Audit trail", "— every execution recorded in history."),
            ("Safe demo data", "— seeded Employee, Department, Project schema."),
        ],
        size=11,
        bullet_color=TEAL,
    )
    add_card(slide, MARGIN, 5.6, CONTENT_W, 0.62, fill=SOFT_PURPLE, line=RGBColor(0xD8, 0xCE, 0xFF))
    add_text(
        slide,
        MARGIN + 0.25,
        5.74,
        CONTENT_W - 0.5,
        0.34,
        "Demo prompt:  “Show all employees earning more than 50,000” → results grid.  Then request an UPDATE or DELETE to show the approval gate.",
        size=11,
        color=PRIMARY_DARK,
        bold=True,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Demo: ask 'show employees earning more than 50000' in the AI panel. Show the result grid, then "
        "demonstrate that a write produces an approval card instead of executing immediately.",
    )

    # 9. Incident Management ------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "08 · Incident Management",
        "From raw incident data to an evidence-based ticket",
        "Dashboard, Excel ingestion, historical RAG analysis and preview-before-create ServiceNow flow.",
    )
    steps = [
        ("Upload / seed", "Auto-ingest production workbook"),
        ("Normalize", "Validate, clean, dedupe, re-index"),
        ("Analyze", "Similar incidents + AI suggestions"),
        ("Preview", "Map fields to ServiceNow payload"),
        ("Confirm", "Create after explicit approval"),
    ]
    step_w = 2.24
    for index, (title, detail) in enumerate(steps):
        x = MARGIN + index * (step_w + 0.18)
        add_card(slide, x, 1.82, step_w, 0.92)
        add_circle(slide, x + 0.16, 1.96, 0.32, str(index + 1), fill=SOFT_PURPLE, color=PRIMARY, size=10)
        add_text(slide, x + 0.58, 1.93, step_w - 0.7, 0.28, title, size=11, color=INK, bold=True)
        add_text(slide, x + 0.58, 2.22, step_w - 0.7, 0.4, detail, size=8.5, color=MUTED, line_spacing=1.05)
    cards = [
        ("Dashboard & list", ["Totals, open/new/in-progress/resolved", "Critical/high priority and SLA metrics", "Trends and breakdowns by group/category", "Searchable, filterable, paginated list", "Editable detail drawer"]),
        ("Excel ingestion", ["Idempotent import by incident number", "Aliases, validation and normalization", "Updates duplicates and re-indexes", "Export current incidents to XLSX", "Auto-seeded demo workbook"]),
        ("AI analysis & ServiceNow", ["RAG match against historical incidents", "Suggested category, priority, group", "Resolution steps with evidence", "Deterministic demo-mode triage", "Mock or live ServiceNow Table API"]),
    ]
    for index, (title, lines) in enumerate(cards):
        x = MARGIN + index * 4.05
        add_card(slide, x, 3.05, 3.83, 2.2)
        add_text(slide, x + 0.22, 3.22, 3.4, 0.3, title, size=12.5, color=INK, bold=True)
        add_bullets(slide, x + 0.22, 3.65, 3.42, 1.5, lines, size=10.5, space_after=4, bullet_color=TEAL)
    add_card(slide, MARGIN, 5.5, CONTENT_W, 0.62, fill=TEAL_SOFT, line=RGBColor(0xBF, 0xE8, 0xDD))
    add_text(
        slide,
        MARGIN + 0.25,
        5.64,
        CONTENT_W - 0.5,
        0.34,
        "Evidence-first triage: similar historical incidents and resolution steps ground every suggestion — nothing is created until you confirm.",
        size=11,
        color=TEAL,
        bold=True,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Show the incident dashboard and analyze a record. Highlight that the AI uses similar historical "
        "incidents as evidence, and that creating a ticket always goes through preview and confirmation.",
    )

    # 10. Security ----------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "09 · Security & responsible AI",
        "Human control today, hardening path for production",
        "Trust is a product feature: every risky action is gated, logged and explainable.",
    )
    add_card(slide, MARGIN, 1.85, 5.86, 3.55, fill=WHITE)
    add_chip(slide, MARGIN + 0.25, 2.02, 1.25, "BUILT IN", fill=TEAL_SOFT, color=TEAL, size=9)
    add_text(slide, MARGIN + 0.25, 2.47, 5.3, 0.3, "Controls in the current build", size=12.5, color=INK, bold=True)
    add_bullets(
        slide,
        MARGIN + 0.25,
        2.88,
        5.35,
        2.4,
        [
            ("HITL approvals", "— SQL writes, code edits, exports and ticket creation."),
            ("Encrypted secrets", "— GitHub/ServiceNow credentials encrypted at rest."),
            ("Token never exposed", "— API returns only configured flags."),
            ("Path traversal guard", "— workspace writes confined to the workspace root."),
            ("SQL safety module", "— blocks ATTACH, unscoped deletes, multi-statements."),
            ("Sanitized errors", "— generic 500s; no stack traces to clients."),
            ("Audit & request IDs", "— every action tied to a user and request."),
            ("Tested guardrails", "— traversal, conflict and approval tests."),
        ],
        size=11,
        space_after=4,
        bullet_color=TEAL,
    )
    add_card(slide, 6.77, 1.85, 5.86, 3.55, fill=MUTED_SURF)
    add_chip(slide, 7.02, 2.02, 1.45, "ROADMAP", fill=AMBER_SOFT, color=AMBER, size=9)
    add_text(slide, 7.02, 2.47, 5.3, 0.3, "Production hardening plan", size=12.5, color=INK, bold=True)
    add_bullets(
        slide,
        7.02,
        2.88,
        5.35,
        2.4,
        [
            ("Real auth / SSO", "— signed sessions, roles, per-user workspaces."),
            ("Least-privilege GitHub", "— fine-grained PAT, protected branches."),
            ("Rate limiting + headers", "— quotas, CSP, HSTS, restricted CORS."),
            ("Prompt-injection scanner", "— flag secrets, workflows, install hooks in diffs."),
            ("Verified changes", "— sandboxed test/lint gate before export."),
            ("Dependency scanning", "— pip-audit / npm audit in CI."),
            ("Private/LLM options", "— PII redaction or local model for sensitive data."),
        ],
        size=11,
        space_after=4,
        bullet_color=AMBER,
    )
    add_card(slide, MARGIN, 5.6, CONTENT_W, 0.62, fill=AMBER_SOFT, line=RGBColor(0xF5, 0xDD, 0xB5))
    add_text(
        slide,
        MARGIN + 0.25,
        5.74,
        CONTENT_W - 0.5,
        0.34,
        "Posture: safe for local demos today — complete the hardening plan before exposing the agent to untrusted users or public repositories.",
        size=11,
        color=AMBER,
        bold=True,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Be honest about the current stage: the identity header is for local/demo use. The right-hand column "
        "is the prioritized hardening path before public deployment, starting with real auth and per-user scoping.",
    )

    # 11. Tech stack & quality ---------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "10 · Engineering quality",
        "Modern stack, verified behavior, demo-safe defaults",
        "Typed contracts end to end; automated tests cover every module and guardrail.",
    )
    stacks = [
        ("Backend", PRIMARY, SOFT_PURPLE, [
            "Python 3.12 + FastAPI",
            "SQLAlchemy 2 + Pydantic v2",
            "LangGraph orchestration",
            "ChromaDB retrieval",
            "HTTPX clients & pytest",
        ]),
        ("Frontend", TEAL, TEAL_SOFT, [
            "React 19 + TypeScript",
            "Vite 7 + Tailwind CSS 3",
            "Lucide React icons",
            "Vitest + Testing Library",
            "Responsive light workspace UI",
        ]),
        ("Observability & ops", AMBER, AMBER_SOFT, [
            "LangSmith tracing + eval",
            "Request IDs & structured logs",
            "SQLite default / SQL Server option",
            "Render deployment config",
            "Health endpoints & provider probe",
        ]),
    ]
    for index, (title, accent, accent_soft, lines) in enumerate(stacks):
        x = MARGIN + index * 4.05
        add_card(slide, x, 1.85, 3.83, 2.75)
        add_circle(slide, x + 0.22, 2.05, 0.36, str(index + 1), fill=accent_soft, color=accent, size=10.5)
        add_text(slide, x + 0.72, 2.07, 2.9, 0.32, title, size=13, color=INK, bold=True)
        add_bullets(slide, x + 0.22, 2.58, 3.42, 1.9, lines, size=11.5, space_after=4)
    stats = [
        ("150", "backend tests passing", PRIMARY),
        ("19", "frontend tests passing", TEAL),
        ("100%", "production build passing", PRIMARY),
        ("0 keys", "required to run demo mode", AMBER),
    ]
    stat_w = 2.82
    for index, (value, label, accent) in enumerate(stats):
        x = MARGIN + index * 3.04
        add_card(slide, x, 4.95, stat_w, 1.4, fill=WHITE)
        add_text(slide, x + 0.2, 5.12, stat_w - 0.4, 0.5, value, size=26, color=accent, bold=True)
        add_text(slide, x + 0.2, 5.7, stat_w - 0.4, 0.3, label, size=10.5, color=MUTED)
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Quality snapshot: 150 backend tests, 19 frontend tests, TypeScript strict build passing. "
        "No API keys are required for the demo, which makes judging and reviewing deterministic.",
    )

    # 12. Demo flow ---------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "11 · Live demo",
        "Suggested 6-minute demo flow",
        "Keep it linear: show grounded answers, safe SQL, the new Coding Agent and incident intelligence.",
    )
    demo_steps = [
        ("1", "Chat grounded in knowledge", "Ask a project documentation question and point out citations with file, page/section and similarity.", "60 sec"),
        ("2", "SQL Database Assistant", "Ask in natural language for employees earning over 50,000; show the result grid. Preview a write to show it needs approval.", "90 sec"),
        ("3", "Coding Agent — review gate", "Import a repo, propose a manual or AI edit to a file, show diff + validation checks, approve the edit locally.", "120 sec"),
        ("4", "Coding Agent — export gate", "Preview export to a feature branch, approve, and show the resulting commit / pull request link.", "90 sec"),
        ("5", "Incident Management", "Open the dashboard, analyze an incident with similar historical evidence, and preview the ServiceNow ticket.", "90 sec"),
    ]
    for index, (number, title, detail, duration) in enumerate(demo_steps):
        y = 1.82 + index * 0.94
        add_card(slide, MARGIN, y, CONTENT_W, 0.8)
        add_circle(slide, MARGIN + 0.2, y + 0.2, 0.4, number, fill=SOFT_PURPLE, color=PRIMARY, size=11.5)
        add_text(slide, MARGIN + 0.76, y + 0.13, 3.3, 0.3, title, size=12, color=INK, bold=True)
        add_text(slide, MARGIN + 0.76, y + 0.42, 9.4, 0.3, detail, size=10, color=MUTED)
        add_chip(slide, 11.55, y + 0.24, 0.88, duration, fill=MUTED_SURF, color=MUTED, size=9)
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Rehearse with a known repo (e.g. acme/demo) and a prepared prompt. If the network or GitHub token fails, "
        "demo mode still shows the complete UI flow with clear error handling.",
    )

    # 13. Roadmap -----------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_header(
        slide,
        "12 · What's next",
        "Roadmap: from safe assistant to trusted teammate",
        "Prioritized by demo value, engineering effort and security impact.",
    )
    add_card(slide, MARGIN, 1.85, 5.86, 2.95)
    add_chip(slide, MARGIN + 0.25, 2.02, 1.35, "NEAR TERM", fill=SOFT_PURPLE, color=PRIMARY_DARK, size=9)
    add_text(slide, MARGIN + 0.25, 2.45, 5.3, 0.3, "Next iteration", size=13, color=INK, bold=True)
    add_bullets(
        slide,
        MARGIN + 0.25,
        2.88,
        5.35,
        1.8,
        [
            ("Production auth", "— sessions/SSO and per-user Coding Agent workspaces."),
            ("Security hardening", "— rate limits, security headers, dangerous-diff scanner."),
            ("Verified changes", "— sandboxed test/lint gate before export."),
            ("Incident → fix pipeline", "— generate fix + test from an incident, link PR."),
            ("Multi-file change plans", "— coordinated edits with rollback snapshots."),
        ],
        size=11,
        space_after=4,
    )
    add_card(slide, 6.77, 1.85, 5.86, 2.95, fill=MUTED_SURF)
    add_chip(slide, 7.02, 2.02, 1.05, "LATER", fill=TEAL_SOFT, color=TEAL, size=9)
    add_text(slide, 7.02, 2.45, 5.3, 0.3, "Differentiators to explore", size=13, color=INK, bold=True)
    add_bullets(
        slide,
        7.02,
        2.88,
        5.35,
        1.8,
        [
            ("Repo-aware RAG", "— pull call sites/tests into prompts; risk scoring."),
            ("PR feedback loop", "— CI failures become new approval proposals."),
            ("Approval memory", "— learn team conventions from accept/reject."),
            ("SQL/schema-aware code", "— validate embedded SQL and migrations."),
            ("Local LLM option", "— fully on-prem for regulated teams."),
        ],
        size=11,
        space_after=4,
        bullet_color=TEAL,
    )
    add_card(slide, MARGIN, 5.05, CONTENT_W, 0.62, fill=SOFT_PURPLE, line=RGBColor(0xD8, 0xCE, 0xFF))
    add_text(
        slide,
        MARGIN + 0.25,
        5.19,
        CONTENT_W - 0.5,
        0.34,
        "Guiding principle: ship the smallest safe increment — every roadmap item keeps the approval gate and audit trail intact.",
        size=11,
        color=PRIMARY_DARK,
        bold=True,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "If asked 'what makes this different from ChatGPT/Claude?': the approval-gated workflow, validation, "
        "evidence-first RAG and the integration across SQL, incidents and code in one local-first workspace.",
    )

    # 14. Thank you ---------------------------------------------------------
    slide_no += 1
    slide = new_slide(prs)
    add_card(slide, 1.35, 1.35, 10.63, 4.85, fill=WHITE, line=LINE, radius=0.05)
    add_chip(slide, 5.99, 1.85, 1.35, "THANK YOU", fill=SOFT_PURPLE, color=PRIMARY_DARK, size=9.5)
    add_text(slide, 1.8, 2.35, 9.73, 0.9, "WorkPilot AI", size=44, color=INK, bold=True, align=PP_ALIGN.CENTER)
    add_text(
        slide,
        1.8,
        3.3,
        9.73,
        0.75,
        "Grounded answers. Safe automation. Human control.",
        size=19,
        color=PRIMARY,
        bold=True,
        align=PP_ALIGN.CENTER,
    )
    add_text(
        slide,
        1.9,
        4.15,
        9.53,
        0.6,
        "Questions & discussion  ·  Live demo available on request",
        size=13,
        color=MUTED,
        align=PP_ALIGN.CENTER,
    )
    principles = [
        ("[Your Name]", 2.2),
        ("[Team / Department]", 2.9),
        ("[Email / Contact]", 2.6),
    ]
    total_w = sum(cw for _, cw in principles) + 0.2 * (len(principles) - 1)
    cx = (SLIDE_W - total_w) / 2
    for label, cw in principles:
        add_chip(slide, cx, 5.05, cw, label, fill=MUTED_SURF, color=MUTED, size=10)
        cx += cw + 0.2
    add_text(
        slide,
        1.9,
        5.65,
        9.53,
        0.3,
        "FastAPI · React + TypeScript · LangGraph · ChromaDB · GitHub · SQLite · LangSmith",
        size=10,
        color=MUTED,
        align=PP_ALIGN.CENTER,
    )
    add_footer(slide, slide_no)
    add_notes(
        slide,
        "Close with the three principles and invite questions. Be ready to show the Coding Agent approval flow "
        "and the incident analysis if time allows.",
    )

    output = Path(__file__).with_name("WorkPilot_AI_Demo.pptx")
    prs.save(output)
    return output


if __name__ == "__main__":
    path = build()
    print(f"Wrote {path}")
    print(f"Slides: {len(Presentation(str(path)).slides)}")
