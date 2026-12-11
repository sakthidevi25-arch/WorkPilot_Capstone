import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from pydantic import ValidationError

from app.api.deps import get_app_settings
from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationAppError
from app.conversion.service import ConversionService, supported_payload
from app.conversion.storage import cleanup_expired, find_by_job, load_conversion
from app.schemas.converter import (
    ConversionOptions,
    ConversionStatusResponse,
    ConvertResponse,
    SupportedConversionsResponse,
)

router = APIRouter(prefix="/api/converter", tags=["converter"])


@router.get("/supported", response_model=SupportedConversionsResponse)
def get_supported_conversions(
    settings: Settings = Depends(get_app_settings),
) -> SupportedConversionsResponse:
    return SupportedConversionsResponse(**supported_payload(settings))


@router.post("/convert", response_model=ConvertResponse)
async def convert_document(
    file: UploadFile = File(...),
    target_format: str = Form(...),
    source_format: str | None = Form(default=None),
    options: str | None = Form(default=None),
    instructions: str | None = Form(default=None),
    settings: Settings = Depends(get_app_settings),
) -> ConvertResponse:
    filename = Path(file.filename or "").name
    if not filename:
        raise ValidationAppError("A filename is required.")

    parsed_options = ConversionOptions()
    if options:
        try:
            parsed_options = ConversionOptions.model_validate(json.loads(options))
        except (ValueError, ValidationError) as exc:
            raise ValidationAppError("The conversion options are invalid.") from exc

    content = await file.read()
    service = ConversionService(settings)
    result = await asyncio.to_thread(
        service.convert,
        filename=filename,
        content=content,
        target_format=target_format.strip().lower(),
        source_format=(source_format or "").strip().lower() or None,
        options=parsed_options,
        instructions=instructions,
        declared_mime=file.content_type,
    )
    return ConvertResponse(**result.public_dict())


@router.get("/status/{job_id}", response_model=ConversionStatusResponse)
def get_conversion_status(
    job_id: str,
    settings: Settings = Depends(get_app_settings),
) -> ConversionStatusResponse:
    stored = find_by_job(settings, job_id)
    if stored is None:
        raise NotFoundError("Conversion job not found or expired.")
    return ConversionStatusResponse(
        job_id=stored.job_id,
        status="completed",
        file_id=stored.file_id,
        output_filename=stored.output_filename,
        target_format=stored.target_format,  # type: ignore[arg-type]
        size_bytes=stored.size_bytes,
        summary=stored.summary,
        warnings=stored.warnings,
        created_at=stored.created_at,
    )


@router.get("/download/{file_id}")
def download_conversion(
    file_id: str,
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    cleanup_expired(settings)
    stored = load_conversion(settings, file_id)
    if stored.path is None or not stored.path.is_file():
        raise NotFoundError("Converted file not found or expired.")
    return FileResponse(
        path=stored.path,
        media_type=stored.content_type,
        filename=stored.output_filename,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
