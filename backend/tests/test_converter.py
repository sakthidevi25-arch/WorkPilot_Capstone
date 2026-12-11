import base64
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook, load_workbook
from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from pptx import Presentation

from app.conversion.formats import FORMAT_MIME_TYPES, SUPPORTED_CONVERSIONS
from app.conversion.handlers.common import HandlerResult
from app.conversion.storage import cleanup_expired
from app.schemas.converter import ConvertFileInput
from app.tools.file_converter import run_convert_file
from app.tools.registry import TOOL_REGISTRY

SUPPORTED_PAIRS = [(spec.source, spec.target) for spec in SUPPORTED_CONVERSIONS]


def make_docx() -> bytes:
    document = Document()
    document.add_heading("Quarterly Report", level=1)
    document.add_paragraph("Revenue grew steadily across all regions.")
    document.add_heading("Metrics", level=2)
    table = document.add_table(rows=3, cols=2)
    table.cell(0, 0).text = "Region"
    table.cell(0, 1).text = "Revenue"
    table.cell(1, 0).text = "North"
    table.cell(1, 1).text = "1200"
    table.cell(2, 0).text = "South"
    table.cell(2, 1).text = "980"
    document.add_paragraph("Review the pipeline before the next planning cycle.")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_xlsx() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["Region", "Revenue", "Growth"])
    sheet.append(["North", 1200, 0.12])
    sheet.append(["South", 980, 0.08])
    notes = workbook.create_sheet("Notes")
    notes.append(["Owner", "Team"])
    notes.append(["Ada", "Platform"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def make_pptx() -> bytes:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "Product Roadmap"
    slide.placeholders[1].text = "Ship the converter\nImprove onboarding"
    slide.notes_slide.notes_text_frame.text = "Speaker note for the roadmap slide."
    table_slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    table_slide.shapes.title.text = "Milestones"
    table = table_slide.shapes.add_table(2, 2, 0, 1_000_000, 4_000_000, 1_500_000).table
    table.cell(0, 0).text = "Quarter"
    table.cell(0, 1).text = "Goal"
    table.cell(1, 0).text = "Q4"
    table.cell(1, 1).text = "Launch"
    buffer = io.BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def make_pdf() -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    pdf.drawString(72, 720, "Invoice Summary")
    pdf.drawString(72, 700, "Region    Revenue")
    pdf.drawString(72, 680, "North     1200")
    pdf.drawString(72, 660, "South     980")
    pdf.showPage()
    pdf.drawString(72, 720, "Next steps")
    pdf.drawString(72, 700, "Review the totals with finance.")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


FACTORIES = {
    "docx": make_docx,
    "xlsx": make_xlsx,
    "pptx": make_pptx,
    "pdf": make_pdf,
}


def post_conversion(
    client,
    *,
    filename: str,
    data: bytes,
    target: str,
    source: str | None = None,
    mime: str | None = None,
    options: dict | None = None,
    instructions: str | None = None,
):
    form = {"target_format": target}
    if source:
        form["source_format"] = source
    if options is not None:
        form["options"] = json.dumps(options)
    if instructions is not None:
        form["instructions"] = instructions
    suffix = Path(filename).suffix.lower().lstrip(".")
    content_type = mime or FORMAT_MIME_TYPES.get(suffix, "application/octet-stream")
    return client.post(
        "/api/converter/convert",
        files={"file": (filename, data, content_type)},
        data=form,
    )


def assert_valid_output(target: str, content: bytes) -> None:
    assert content
    if target == "docx":
        document = Document(io.BytesIO(content))
        assert document.paragraphs
    elif target == "xlsx":
        workbook = load_workbook(io.BytesIO(content))
        assert workbook.sheetnames
        workbook.close()
    elif target == "pptx":
        presentation = Presentation(io.BytesIO(content))
        assert len(presentation.slides) >= 1
    elif target == "pdf":
        reader = PdfReader(io.BytesIO(content))
        assert len(reader.pages) >= 1


def error_code(response) -> str:
    return response.json()["error"]["code"]


def test_supported_matrix_lists_only_implemented_conversions(client):
    response = client.get("/api/converter/supported")
    assert response.status_code == 200, response.text
    body = response.json()

    assert {item["id"] for item in body["formats"]} == {"docx", "xlsx", "pptx", "pdf"}
    pairs = {(item["source"], item["target"]) for item in body["conversions"]}
    assert pairs == set(SUPPORTED_PAIRS)
    assert len(pairs) == 10
    assert body["max_upload_mb"] > 0
    assert body["max_output_mb"] > 0
    assert body["retention_hours"] > 0


@pytest.mark.parametrize(("source", "target"), SUPPORTED_PAIRS)
def test_all_supported_conversions_round_trip(client, source, target):
    response = post_conversion(
        client,
        filename=f"sample-{source}.{source}",
        data=FACTORIES[source](),
        target=target,
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "completed"
    assert body["source_format"] == source
    assert body["target_format"] == target
    assert body["output_filename"].endswith(f".{target}")
    assert body["size_bytes"] > 0
    assert body["summary"]
    assert len(body["file_id"]) == 32
    assert len(body["job_id"]) == 32
    assert body["download_url"].endswith(body["file_id"])

    download = client.get(body["download_url"])
    assert download.status_code == 200, download.text
    assert download.headers["content-type"] == FORMAT_MIME_TYPES[target]
    assert download.headers["content-disposition"].startswith("attachment;")
    assert download.headers["x-content-type-options"] == "nosniff"
    assert download.headers["cache-control"] == "private, no-store"
    assert_valid_output(target, download.content)

    status = client.get(f"/api/converter/status/{body['job_id']}")
    assert status.status_code == 200, status.text
    status_body = status.json()
    assert status_body["file_id"] == body["file_id"]
    assert status_body["output_filename"] == body["output_filename"]
    assert status_body["target_format"] == target


@pytest.mark.parametrize(
    ("source", "target"),
    [("docx", "docx"), ("xlsx", "xlsx"), ("pptx", "xlsx"), ("pdf", "pptx")],
)
def test_unsupported_conversions_are_rejected(client, source, target):
    response = post_conversion(
        client,
        filename=f"sample-{source}.{source}",
        data=FACTORIES[source](),
        target=target,
    )
    assert response.status_code == 400
    assert error_code(response) == "unsupported_conversion"


def test_invalid_extension_mime_and_target_are_rejected(client):
    invalid_extension = post_conversion(
        client,
        filename="notes.txt",
        data=b"plain text",
        target="xlsx",
        mime="text/plain",
    )
    assert invalid_extension.status_code == 415
    assert error_code(invalid_extension) == "unsupported_file_type"

    invalid_mime = post_conversion(
        client,
        filename="sample.docx",
        data=make_docx(),
        target="xlsx",
        mime="text/plain",
    )
    assert invalid_mime.status_code == 415
    assert error_code(invalid_mime) == "unsupported_mime_type"

    invalid_target = post_conversion(
        client,
        filename="sample.docx",
        data=make_docx(),
        target="txt",
    )
    assert invalid_target.status_code == 422
    assert error_code(invalid_target) == "validation_error"


def test_source_extension_mismatch_and_invalid_options_are_rejected(client):
    mismatch = post_conversion(
        client,
        filename="sample.docx",
        data=make_docx(),
        target="xlsx",
        source="xlsx",
    )
    assert mismatch.status_code == 422
    assert error_code(mismatch) == "validation_error"

    bad_options = post_conversion(
        client,
        filename="sample.docx",
        data=make_docx(),
        target="xlsx",
        options={"include_tables": True},
    )
    assert bad_options.status_code == 422
    assert error_code(bad_options) == "validation_error"

    malformed_options = client.post(
        "/api/converter/convert",
        files={"file": ("sample.docx", make_docx(), FORMAT_MIME_TYPES["docx"])},
        data={"target_format": "xlsx", "options": "{not-json"},
    )
    assert malformed_options.status_code == 422
    assert error_code(malformed_options) == "validation_error"


@pytest.mark.parametrize(
    ("filename", "data", "expected_status"),
    [
        ("empty.docx", b"", 422),
        ("corrupt.docx", b"not a zip archive", 422),
        ("legacy.docx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64, 422),
        ("fake.docx", b"PK\x03\x04not a real zip", 422),
    ],
)
def test_empty_corrupt_and_legacy_files_are_rejected(client, filename, data, expected_status):
    response = post_conversion(
        client,
        filename=filename,
        data=data,
        target="xlsx",
    )
    assert response.status_code == expected_status


def test_ooxml_part_mismatch_is_rejected(client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", "<workbook />")
    response = post_conversion(
        client,
        filename="mislabelled.docx",
        data=buffer.getvalue(),
        target="xlsx",
    )
    assert response.status_code == 422
    assert error_code(response) == "conversion_failed"


def test_macro_payload_is_rejected(client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<document />")
        archive.writestr("word/vbaProject.bin", b"macro")
    response = post_conversion(
        client,
        filename="macro.docx",
        data=buffer.getvalue(),
        target="xlsx",
    )
    assert response.status_code == 422
    assert error_code(response) == "conversion_failed"
    assert "macro" in response.json()["error"]["message"].lower()


def test_upload_and_output_size_limits_are_enforced(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    too_large = post_conversion(
        client,
        filename="sample.docx",
        data=make_docx(),
        target="xlsx",
    )
    assert too_large.status_code == 422
    assert error_code(too_large) == "validation_error"

    monkeypatch.setattr(settings, "max_upload_mb", 20)
    monkeypatch.setattr(settings, "converter_max_output_mb", 0)
    output_too_large = post_conversion(
        client,
        filename="sample.docx",
        data=make_docx(),
        target="xlsx",
    )
    assert output_too_large.status_code == 422
    assert error_code(output_too_large) == "conversion_failed"


def test_handler_failure_is_reported_without_leaking_details(client, monkeypatch):
    def explode(*_args, **_kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr("app.conversion.service.get_handler", lambda _source, _target: explode)
    response = post_conversion(
        client,
        filename="sample.docx",
        data=make_docx(),
        target="xlsx",
    )
    assert response.status_code == 422
    assert error_code(response) == "conversion_failed"
    message = response.json()["error"]["message"]
    assert "secret internal detail" not in message


def test_invalid_generated_output_is_rejected(client, monkeypatch):
    def broken_handler(_source, output, *_args, **_kwargs):
        output.write_bytes(b"not a valid workbook")
        return HandlerResult(summary="pretend success")

    monkeypatch.setattr(
        "app.conversion.service.get_handler",
        lambda _source, _target: broken_handler,
    )
    response = post_conversion(
        client,
        filename="sample.docx",
        data=make_docx(),
        target="xlsx",
    )
    assert response.status_code == 422
    assert error_code(response) == "conversion_failed"
    assert "validated" in response.json()["error"]["message"].lower()


def test_status_and_download_use_opaque_ids(client):
    missing_status = client.get(f"/api/converter/status/{'a' * 32}")
    assert missing_status.status_code == 404

    invalid_download = client.get("/api/converter/download/not-a-valid-id")
    assert invalid_download.status_code == 404

    missing_download = client.get(f"/api/converter/download/{'b' * 32}")
    assert missing_download.status_code == 404


def test_download_name_is_sanitized(client):
    response = post_conversion(
        client,
        filename="../../secret report.docx",
        data=make_docx(),
        target="xlsx",
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert ".." not in body["output_filename"]
    assert "/" not in body["output_filename"]
    assert "\\" not in body["output_filename"]
    assert body["output_filename"] == "secret report_converted.xlsx"


def test_expired_conversions_are_cleaned_up(client, settings):
    response = post_conversion(
        client,
        filename="expiring.docx",
        data=make_docx(),
        target="xlsx",
    )
    assert response.status_code == 200, response.text
    body = response.json()

    meta_path = Path(settings.converter_dir) / "files" / f"{body['file_id']}.json"
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    metadata["created_at"] = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    meta_path.write_text(json.dumps(metadata), encoding="utf-8")

    removed = cleanup_expired(settings)
    assert removed >= 1
    assert not meta_path.exists()
    assert client.get(f"/api/converter/download/{body['file_id']}").status_code == 404


def test_instructions_are_applied_deterministically(client):
    response = post_conversion(
        client,
        filename="roadmap.docx",
        data=make_docx(),
        target="pptx",
        instructions="Quarterly review",
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["details"]["instructions_applied"] is True


def test_converter_tool_is_registered_without_llm():
    spec = TOOL_REGISTRY["convert_file"]
    assert spec.task_modes == ["converter"]
    assert spec.input_model is ConvertFileInput
    assert spec.requires_llm is False


@pytest.mark.asyncio
async def test_converter_tool_runner_uses_the_same_service(workflow):
    payload = ConvertFileInput(
        filename="tool-sample.docx",
        content_base64=base64.b64encode(make_docx()).decode("ascii"),
        target_format="xlsx",
    )
    output = await run_convert_file(payload, workflow.context)
    assert output.target_format == "xlsx"
    assert output.output_filename.endswith(".xlsx")
    assert output.size_bytes > 0
    assert output.download_url.endswith(output.file_id)
