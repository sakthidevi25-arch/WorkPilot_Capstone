import asyncio
import base64
import binascii

from app.conversion.service import ConversionService
from app.core.errors import ValidationAppError
from app.schemas.converter import ConvertFileInput, ConvertFileOutput
from app.tools.base import ToolContext


async def run_convert_file(
    input: ConvertFileInput, context: ToolContext
) -> ConvertFileOutput:
    try:
        content = base64.b64decode(input.content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValidationAppError("The file payload is not valid base64 data.") from exc

    service = ConversionService(context.settings)
    result = await asyncio.to_thread(
        service.convert,
        filename=input.filename,
        content=content,
        target_format=input.target_format,
        source_format=input.source_format,
        options=input.options,
        instructions=input.instructions,
    )
    stored = result.stored
    return ConvertFileOutput(
        job_id=stored.job_id,
        file_id=stored.file_id,
        output_filename=stored.output_filename,
        source_format=stored.source_format,  # type: ignore[arg-type]
        target_format=stored.target_format,  # type: ignore[arg-type]
        size_bytes=stored.size_bytes,
        summary=stored.summary,
        warnings=stored.warnings,
        details=stored.details,
        download_url=f"/api/converter/download/{stored.file_id}",
    )
