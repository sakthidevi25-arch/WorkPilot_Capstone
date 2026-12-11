import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from app.core.errors import ValidationAppError

SUPPORTED_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".pdf",
    ".docx",
    ".xlsx",
    ".csv",
    ".json",
    ".yaml",
    ".yml",
    # Plain-text source files can be indexed and sent to the code workflow.
    ".py", ".pyw", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".kts",
    ".cs", ".c", ".h", ".cpp", ".hpp", ".go", ".rs", ".php", ".rb",
    ".swift", ".dart", ".sh", ".bash", ".ps1", ".bat", ".cmd", ".html",
    ".css", ".scss", ".sass", ".less", ".xml", ".graphql", ".gql",
    ".proto", ".tf", ".sol", ".asm", ".sql", ".jsonc", ".toml",
}

ALLOWED_EXTENSIONS_LABEL = ", ".join(
    sorted(extension.lstrip(".").upper() for extension in SUPPORTED_EXTENSIONS)
)

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass
class TextSegment:
    text: str
    page: int | None = None
    section: str | None = None


@dataclass
class ExtractedDocument:
    filename: str
    file_type: str
    segments: list[TextSegment] = field(default_factory=list)
    pages: int | None = None

    @property
    def character_count(self) -> int:
        return sum(len(segment.text) for segment in self.segments)


def file_extension(filename: str) -> str:
    return Path(filename).suffix.lower()


def is_supported(filename: str) -> bool:
    return file_extension(filename) in SUPPORTED_EXTENSIONS


def extract_document(filename: str, content: bytes) -> ExtractedDocument:
    extension = file_extension(filename)
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValidationAppError(
            f"Unsupported file type. Allowed types: {ALLOWED_EXTENSIONS_LABEL}."
        )
    if not content:
        raise ValidationAppError("The uploaded file is empty.")

    if extension in {
        ".txt", ".md", ".markdown", ".py", ".pyw", ".js", ".jsx", ".ts", ".tsx",
        ".java", ".kt", ".kts", ".cs", ".c", ".h", ".cpp", ".hpp", ".go", ".rs",
        ".php", ".rb", ".swift", ".dart", ".sh", ".bash", ".ps1", ".bat", ".cmd",
        ".html", ".css", ".scss", ".sass", ".less", ".xml", ".graphql", ".gql",
        ".proto", ".tf", ".sol", ".asm", ".sql", ".jsonc", ".toml",
    }:
        return _extract_text(filename, extension, content)
    if extension == ".pdf":
        return _extract_pdf(filename, content)
    if extension == ".docx":
        return _extract_docx(filename, content)
    if extension == ".xlsx":
        return _extract_xlsx(filename, content)
    if extension == ".csv":
        return _extract_csv(filename, content)
    if extension == ".json":
        return _extract_json(filename, content)
    return _extract_yaml(filename, content)


def _decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _clean(text: str) -> str:
    text = text.replace("\x00", " ")
    return re.sub(r"\n{4,}", "\n\n\n", text).strip()


def _extract_text(filename: str, extension: str, content: bytes) -> ExtractedDocument:
    text = _clean(_decode(content))
    if not text:
        raise ValidationAppError("No readable text was found in the document.")

    if extension in {".md", ".markdown"}:
        segments = _split_markdown(text)
    else:
        segments = [TextSegment(text=text)]
    return ExtractedDocument(
        filename=filename,
        file_type=extension.lstrip("."),
        segments=segments,
    )


def _split_markdown(text: str) -> list[TextSegment]:
    lines = text.splitlines()
    segments: list[TextSegment] = []
    current_section: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            segments.append(TextSegment(text=body, section=current_section))

    for line in lines:
        match = _HEADING_RE.match(line.strip())
        if match:
            flush()
            buffer = []
            current_section = match.group(2).strip()
            buffer.append(line)
        else:
            buffer.append(line)
    flush()

    if not segments and text.strip():
        segments.append(TextSegment(text=text.strip()))
    return segments


def _extract_pdf(filename: str, content: bytes) -> ExtractedDocument:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
    except Exception as exc:  # noqa: BLE001
        raise ValidationAppError("The PDF could not be read. It may be corrupted.") from exc

    segments: list[TextSegment] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = _clean(page.extract_text() or "")
        except Exception:  # noqa: BLE001 - keep other pages if one is broken
            text = ""
        if text:
            segments.append(TextSegment(text=text, page=index))
    if not segments:
        raise ValidationAppError(
            "No extractable text was found in the PDF. Scanned PDFs need OCR first."
        )
    return ExtractedDocument(
        filename=filename,
        file_type="pdf",
        segments=segments,
        pages=len(reader.pages),
    )


def _extract_docx(filename: str, content: bytes) -> ExtractedDocument:
    from docx import Document

    try:
        document = Document(io.BytesIO(content))
    except Exception as exc:  # noqa: BLE001
        raise ValidationAppError("The DOCX file could not be read.") from exc

    segments: list[TextSegment] = []
    current_section: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            segments.append(TextSegment(text=body, section=current_section))

    for paragraph in document.paragraphs:
        text = _clean(paragraph.text)
        if not text:
            continue
        style_name = (paragraph.style.name if paragraph.style is not None else "") or ""
        if style_name.lower().startswith("heading"):
            flush()
            buffer = []
            current_section = text
            buffer.append(text)
        else:
            buffer.append(text)
    flush()

    for table in document.tables:
        rows: list[str] = []
        for row in table.rows:
            cells = [_clean(cell.text) for cell in row.cells]
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            segments.append(TextSegment(text="\n".join(rows), section=current_section))

    if not segments:
        raise ValidationAppError("No readable text was found in the DOCX file.")
    return ExtractedDocument(filename=filename, file_type="docx", segments=segments)


def _table_text(rows: list[list[str]], *, max_rows: int = 2500) -> str:
    lines: list[str] = []
    for row in rows[:max_rows]:
        cells = [" ".join((cell or "").split()) for cell in row]
        if any(cells):
            lines.append(" | ".join(cells))
    if len(rows) > max_rows:
        lines.append(f"... [{len(rows) - max_rows} additional rows omitted from the index]")
    return "\n".join(lines)


def _extract_xlsx(filename: str, content: bytes) -> ExtractedDocument:
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ValidationAppError("The XLSX workbook could not be read.") from exc

    segments: list[TextSegment] = []
    try:
        for worksheet in workbook.worksheets:
            rows = [
                ["" if value is None else str(value) for value in row]
                for row in worksheet.iter_rows(values_only=True)
            ]
            text = _table_text(rows)
            if text.strip():
                segments.append(TextSegment(text=text, section=worksheet.title))
        sheet_count = len(workbook.worksheets)
    finally:
        workbook.close()

    if not segments:
        raise ValidationAppError("No readable rows were found in the XLSX workbook.")
    return ExtractedDocument(
        filename=filename,
        file_type="xlsx",
        segments=segments,
        pages=sheet_count,
    )


def _extract_csv(filename: str, content: bytes) -> ExtractedDocument:
    text = _clean(_decode(content))
    if not text:
        raise ValidationAppError("No readable text was found in the CSV file.")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    table = _table_text(rows)
    if not table.strip():
        raise ValidationAppError("No readable rows were found in the CSV file.")
    return ExtractedDocument(
        filename=filename,
        file_type="csv",
        segments=[TextSegment(text=table, section=Path(filename).stem)],
    )


def _extract_json(filename: str, content: bytes) -> ExtractedDocument:
    text = _decode(content)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValidationAppError(
            f"The JSON file is invalid at line {exc.lineno}, column {exc.colno}."
        ) from exc
    pretty = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    if not pretty.strip():
        raise ValidationAppError("The JSON file did not contain any readable data.")
    return ExtractedDocument(
        filename=filename,
        file_type="json",
        segments=[TextSegment(text=pretty, section=Path(filename).stem)],
    )


def _extract_yaml(filename: str, content: bytes) -> ExtractedDocument:
    import yaml

    text = _decode(content)
    try:
        payload = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValidationAppError("The YAML file could not be parsed.") from exc
    if payload is None:
        raise ValidationAppError("The YAML file did not contain any readable data.")
    if isinstance(payload, (dict, list)):
        rendered = yaml.safe_dump(
            payload,
            sort_keys=False,
            allow_unicode=True,
            default_flow_style=False,
        )
    else:
        rendered = str(payload)
    if not rendered.strip():
        raise ValidationAppError("The YAML file did not contain any readable data.")
    return ExtractedDocument(
        filename=filename,
        file_type=file_extension(filename).lstrip("."),
        segments=[TextSegment(text=rendered, section=Path(filename).stem)],
    )


def split_into_chunks(
    extracted: ExtractedDocument,
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[TextSegment]:
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks: list[TextSegment] = []
    for segment in extracted.segments:
        for piece in splitter.split_text(segment.text):
            cleaned = piece.strip()
            if cleaned:
                chunks.append(
                    TextSegment(text=cleaned, page=segment.page, section=segment.section)
                )
    if not chunks:
        raise ValidationAppError("The document did not produce any indexable text.")
    return chunks
