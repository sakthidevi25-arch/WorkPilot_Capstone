import logging
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader
from pptx import Presentation

from app.core.config import Settings
from app.core.errors import ValidationAppError
from app.conversion.formats import (
    FORMAT_MIME_TYPES,
    FORMAT_TO_EXTENSION,
    SOURCE_FORMATS,
    SUPPORTED_CONVERSIONS,
    TARGET_FORMATS,
    ConversionError,
    UnsupportedConversionError,
    get_conversion_spec,
    require_source_format,
    validate_declared_mime,
    validate_file_content,
)
from app.conversion.handlers import get_handler
from app.conversion.handlers.common import normalize_instructions
from app.conversion.storage import (
    StoredConversion,
    _tmp_dir,
    cleanup_expired,
    ensure_converter_dirs,
    sanitize_download_name,
    save_conversion,
)
from app.schemas.converter import ConversionOptions

logger = logging.getLogger(__name__)

FORMAT_LABELS = {
    "docx": "Word document",
    "xlsx": "Excel workbook",
    "pptx": "PowerPoint presentation",
    "pdf": "PDF document",
}


@dataclass
class ConversionResult:
    stored: StoredConversion

    @property
    def file_id(self) -> str:
        return self.stored.file_id

    def public_dict(self) -> dict:
        return self.stored.public_dict()


def supported_payload(settings: Settings) -> dict:
    return {
        "formats": [
            {
                "id": fmt,
                "label": FORMAT_LABELS[fmt],
                "extension": FORMAT_TO_EXTENSION[fmt],
                "mime_type": FORMAT_MIME_TYPES[fmt],
            }
            for fmt in SOURCE_FORMATS
        ],
        "conversions": [
            {
                "source": spec.source,
                "target": spec.target,
                "label": spec.label,
                "description": spec.description,
            }
            for spec in SUPPORTED_CONVERSIONS
        ],
        "max_upload_mb": settings.max_upload_mb,
        "max_output_mb": settings.converter_max_output_mb,
        "retention_hours": settings.converter_retention_hours,
    }


def _validate_output(path: Path, target_format: str) -> None:
    try:
        if target_format == "docx":
            Document(str(path))
        elif target_format == "xlsx":
            load_workbook(path)
        elif target_format == "pptx":
            Presentation(str(path))
        elif target_format == "pdf":
            reader = PdfReader(str(path))
            if len(reader.pages) == 0:
                raise ValueError("PDF has no pages")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Generated %s output failed validation: %s", target_format, type(exc).__name__)
        raise ConversionError(
            "The converted file could not be validated. The source may contain "
            "unsupported or corrupted content."
        ) from exc


class ConversionService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def convert(
        self,
        *,
        filename: str,
        content: bytes,
        target_format: str,
        source_format: str | None = None,
        options: ConversionOptions | None = None,
        instructions: str | None = None,
        declared_mime: str | None = None,
    ) -> ConversionResult:
        ensure_converter_dirs(self.settings)
        cleanup_expired(self.settings)

        safe_name = Path(filename or "").name
        if not safe_name:
            raise ValidationAppError("A filename is required.")
        source = require_source_format(safe_name)
        if source_format and source_format != source:
            raise ValidationAppError(
                f"The file extension indicates {source.upper()}, but "
                f"{source_format.upper()} was selected as the source format."
            )
        if target_format not in TARGET_FORMATS:
            raise ValidationAppError("Select a valid target format.")
        get_conversion_spec(source, target_format)

        validate_declared_mime(declared_mime)
        if not content:
            raise ValidationAppError("The uploaded file is empty.")
        if len(content) > self.settings.max_upload_bytes:
            raise ValidationAppError(
                f"File exceeds the {self.settings.max_upload_mb} MB upload limit."
            )
        validate_file_content(content, source)

        handler = get_handler(source, target_format)
        if handler is None:
            raise UnsupportedConversionError(source, target_format)

        options = options or ConversionOptions()
        notes = normalize_instructions(instructions)
        job_id = uuid.uuid4().hex

        with tempfile.TemporaryDirectory(
            dir=str(_tmp_dir(self.settings)), prefix=f"convert-{job_id}-"
        ) as temporary:
            temp_dir = Path(temporary)
            source_path = temp_dir / f"source{FORMAT_TO_EXTENSION[source]}"
            source_path.write_bytes(content)
            output_path = temp_dir / f"output{FORMAT_TO_EXTENSION[target_format]}"

            try:
                report = handler(
                    source_path,
                    output_path,
                    options,
                    instructions=notes,
                    source_name=safe_name,
                )
            except ConversionError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Conversion failed: %s -> %s (%s)",
                    source,
                    target_format,
                    type(exc).__name__,
                )
                raise ConversionError(
                    "The file could not be converted. It may be corrupted, "
                    "password-protected or contain unsupported content."
                ) from exc

            if not output_path.exists() or output_path.stat().st_size == 0:
                raise ConversionError(
                    "The conversion did not produce an output file. "
                    "Check that the source document contains supported content."
                )
            if output_path.stat().st_size > self.settings.converter_max_output_bytes:
                raise ConversionError(
                    f"The converted file exceeds the "
                    f"{self.settings.converter_max_output_mb} MB output limit."
                )
            _validate_output(output_path, target_format)
            data = output_path.read_bytes()

        stored = save_conversion(
            self.settings,
            job_id=job_id,
            output_filename=sanitize_download_name(safe_name, target_format),
            source_filename=safe_name,
            source_format=source,
            target_format=target_format,
            data=data,
            summary=report.summary,
            warnings=report.warnings,
            details=report.details,
        )
        return ConversionResult(stored=stored)
