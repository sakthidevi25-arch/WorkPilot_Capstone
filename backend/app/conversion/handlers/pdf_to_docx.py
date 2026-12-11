import re
from pathlib import Path

from docx import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.conversion.formats import ConversionError
from app.conversion.handlers.common import HandlerResult, normalize_instructions, require_output
from app.schemas.converter import ConversionOptions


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
    document = Document()
    document.add_heading(Path(source_name).stem, level=0)
    if notes:
        document.add_paragraph(notes).runs[0].italic = True
    document.add_paragraph(
        "Converted from the PDF text layer. Scanned pages, images, charts and complex "
        "layouts are not reproduced in this Word document."
    )

    warnings: list[str] = []
    total_characters = 0
    empty_pages = 0
    for index, text in enumerate(pages, start=1):
        document.add_heading(f"Page {index}", level=1)
        cleaned = text.strip()
        total_characters += len(cleaned)
        if not cleaned:
            empty_pages += 1
            document.add_paragraph("No extractable text was found on this page.")
            continue
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n", cleaned) if part.strip()]
        if len(paragraphs) <= 1:
            paragraphs = [line.strip() for line in cleaned.splitlines() if line.strip()]
        for paragraph in paragraphs:
            document.add_paragraph(paragraph)

    if total_characters == 0:
        warnings.append(
            "No text layer was found. The PDF may be scanned; OCR is not performed."
        )
    elif empty_pages:
        warnings.append(
            f"{empty_pages} page(s) had no extractable text, which is typical of scanned pages."
        )
    warnings.append("Images, charts and complex layouts are not preserved in Word output.")

    document.save(output)
    require_output(output, "Word")

    return HandlerResult(
        summary=(
            f"Extracted {total_characters:,} character(s) from {len(pages)} PDF page(s) "
            "into a Word document."
        ),
        warnings=warnings,
        details={
            "pages": len(pages),
            "characters": total_characters,
            "empty_pages": empty_pages,
            "instructions_applied": bool(notes),
        },
    )
