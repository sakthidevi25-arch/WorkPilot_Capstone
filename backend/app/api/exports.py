import re
from pathlib import Path

from fastapi import APIRouter, Response

from app.schemas.exports import ExportDocxRequest
from app.services.docx_export import DOCX_MEDIA_TYPE, markdown_to_docx

router = APIRouter(prefix="/api/exports", tags=["exports"])


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned[:60]


def _docx_filename(payload: ExportDocxRequest, title: str) -> str:
    if payload.filename:
        name = Path(payload.filename).name
        stem = Path(name).stem
        if stem:
            return f"{_slug(stem) or 'workpilot-document'}.docx"
    return f"{_slug(title) or 'workpilot-document'}.docx"


@router.post("/docx")
def export_docx(payload: ExportDocxRequest) -> Response:
    title = payload.title or ""
    document = markdown_to_docx(payload.markdown, title=title or None)
    filename = _docx_filename(payload, title)
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Content-Length": str(len(document)),
    }
    return Response(content=document, media_type=DOCX_MEDIA_TYPE, headers=headers)
