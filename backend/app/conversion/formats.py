import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import AppError, ValidationAppError

SOURCE_FORMATS = ("docx", "xlsx", "pptx", "pdf")
TARGET_FORMATS = ("docx", "xlsx", "pptx", "pdf")

EXTENSION_TO_FORMAT: dict[str, str] = {
    ".docx": "docx",
    ".xlsx": "xlsx",
    ".pptx": "pptx",
    ".pdf": "pdf",
}

FORMAT_TO_EXTENSION: dict[str, str] = {
    "docx": ".docx",
    "xlsx": ".xlsx",
    "pptx": ".pptx",
    "pdf": ".pdf",
}

FORMAT_MIME_TYPES: dict[str, str] = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "pdf": "application/pdf",
}

ALLOWED_UPLOAD_MIME_TYPES = {
    *FORMAT_MIME_TYPES.values(),
    "application/octet-stream",
    "binary/octet-stream",
    "",
}

OOXML_REQUIRED_PART = {
    "docx": "word/document.xml",
    "xlsx": "xl/workbook.xml",
    "pptx": "ppt/presentation.xml",
}

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


@dataclass(frozen=True)
class ConversionSpec:
    source: str
    target: str
    label: str
    description: str


SUPPORTED_CONVERSIONS: tuple[ConversionSpec, ...] = (
    ConversionSpec(
        "docx",
        "xlsx",
        "Word to Excel",
        "Extract Word tables into worksheets and keep headings, paragraphs and lists as a structured text sheet.",
    ),
    ConversionSpec(
        "xlsx",
        "pptx",
        "Excel to PowerPoint",
        "Build slides with per-sheet summaries, paginated data tables and charts for numeric columns.",
    ),
    ConversionSpec(
        "docx",
        "pptx",
        "Word to PowerPoint",
        "Use Word headings as slide titles and turn paragraphs, lists and tables into slide content.",
    ),
    ConversionSpec(
        "xlsx",
        "docx",
        "Excel to Word",
        "Produce a structured document with worksheet headings, summaries and full data tables.",
    ),
    ConversionSpec(
        "pptx",
        "pdf",
        "PowerPoint to PDF",
        "Render slide titles, text, tables and speaker notes into a paginated PDF.",
    ),
    ConversionSpec(
        "docx",
        "pdf",
        "Word to PDF",
        "Render headings, paragraphs, lists and tables into a paginated PDF.",
    ),
    ConversionSpec(
        "xlsx",
        "pdf",
        "Excel to PDF",
        "Render each worksheet as a paginated landscape table with a summary header.",
    ),
    ConversionSpec(
        "pdf",
        "docx",
        "PDF to Word",
        "Extract the PDF text layer into an editable Word document with page headings.",
    ),
    ConversionSpec(
        "pdf",
        "xlsx",
        "PDF to Excel",
        "Extract PDF text into worksheets, detecting simple space- or tab-separated tables.",
    ),
    ConversionSpec(
        "pptx",
        "docx",
        "PowerPoint to Word",
        "Turn each slide into a heading with its text, tables and optional speaker notes.",
    ),
)

CONVERSION_MATRIX: dict[tuple[str, str], ConversionSpec] = {
    (spec.source, spec.target): spec for spec in SUPPORTED_CONVERSIONS
}


class ConversionError(AppError):
    """A conversion failed for a reason that is safe to explain to the user."""

    def __init__(self, message: str, *, details: object | None = None) -> None:
        super().__init__(message, status_code=422, code="conversion_failed", details=details)


class UnsupportedConversionError(AppError):
    def __init__(self, source: str, target: str) -> None:
        super().__init__(
            f"{source.upper()} to {target.upper()} conversion is not supported.",
            status_code=400,
            code="unsupported_conversion",
            details={"source": source, "target": target},
        )


def format_from_filename(filename: str) -> str | None:
    return EXTENSION_TO_FORMAT.get(Path(filename).suffix.lower())


def require_source_format(filename: str) -> str:
    source = format_from_filename(filename)
    if source is None:
        allowed = ", ".join(sorted(EXTENSION_TO_FORMAT))
        raise AppError(
            f"Unsupported file type. Allowed source types: {allowed}.",
            status_code=415,
            code="unsupported_file_type",
        )
    return source


def validate_declared_mime(declared: str | None) -> None:
    normalized = (declared or "").split(";", 1)[0].strip().lower()
    if normalized not in ALLOWED_UPLOAD_MIME_TYPES:
        raise AppError(
            "The uploaded file's MIME type is not supported.",
            status_code=415,
            code="unsupported_mime_type",
        )


def validate_file_content(content: bytes, source_format: str) -> None:
    if not content:
        raise ValidationAppError("The uploaded file is empty.")

    if content.startswith(OLE_MAGIC):
        raise ConversionError(
            "Password-protected or legacy binary Office files are not supported. "
            "Save the file as an unencrypted DOCX, XLSX or PPTX and try again."
        )

    if source_format == "pdf":
        if b"%PDF-" not in content[:1024]:
            raise ConversionError(
                "The file does not look like a valid PDF. It may be corrupted or mislabelled."
            )
        return

    if not content.startswith(b"PK"):
        raise ConversionError(
            f"The file does not look like a valid {source_format.upper()} document. "
            "It may be corrupted, mislabelled or password-protected."
        )

    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile as exc:
        raise ConversionError(
            f"The {source_format.upper()} file is corrupted and could not be opened."
        ) from exc

    if any(name.lower().endswith("vbaproject.bin") for name in names):
        raise ConversionError(
            "Files containing macros or embedded scripts are rejected for safety."
        )

    required = OOXML_REQUIRED_PART[source_format]
    if required not in names:
        raise ConversionError(
            f"The file content does not match the .{source_format} extension."
        )


def get_conversion_spec(source: str, target: str) -> ConversionSpec:
    spec = CONVERSION_MATRIX.get((source, target))
    if spec is None:
        raise UnsupportedConversionError(source, target)
    return spec
