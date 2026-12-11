import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.errors import NotFoundError
from app.conversion.formats import FORMAT_MIME_TYPES, FORMAT_TO_EXTENSION

logger = logging.getLogger(__name__)

FILE_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")
MAX_DOWNLOAD_NAME = 120


@dataclass
class StoredConversion:
    file_id: str
    job_id: str
    output_filename: str
    source_filename: str
    source_format: str
    target_format: str
    content_type: str
    size_bytes: int
    created_at: str
    summary: str
    warnings: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)
    path: Path | None = None

    def public_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "file_id": self.file_id,
            "status": "completed",
            "output_filename": self.output_filename,
            "source_filename": self.source_filename,
            "source_format": self.source_format,
            "target_format": self.target_format,
            "size_bytes": self.size_bytes,
            "summary": self.summary,
            "warnings": list(self.warnings),
            "details": dict(self.details),
            "download_url": f"/api/converter/download/{self.file_id}",
            "created_at": self.created_at,
        }

    def metadata(self) -> dict[str, Any]:
        return {
            "file_id": self.file_id,
            "job_id": self.job_id,
            "output_filename": self.output_filename,
            "source_filename": self.source_filename,
            "source_format": self.source_format,
            "target_format": self.target_format,
            "content_type": self.content_type,
            "size_bytes": self.size_bytes,
            "created_at": self.created_at,
            "summary": self.summary,
            "warnings": list(self.warnings),
            "details": dict(self.details),
        }


def _files_dir(settings: Settings) -> Path:
    return Path(settings.converter_dir) / "files"


def _tmp_dir(settings: Settings) -> Path:
    return Path(settings.converter_dir) / "tmp"


def ensure_converter_dirs(settings: Settings) -> None:
    _files_dir(settings).mkdir(parents=True, exist_ok=True)
    _tmp_dir(settings).mkdir(parents=True, exist_ok=True)


def _meta_path(settings: Settings, file_id: str) -> Path:
    return _files_dir(settings) / f"{file_id}.json"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def sanitize_download_name(filename: str, target_format: str) -> str:
    base = Path(filename).name
    stem = Path(base).stem or "document"
    stem = _UNSAFE_FILENAME_RE.sub("_", stem).strip(" ._-") or "document"
    stem = stem[: MAX_DOWNLOAD_NAME - len(FORMAT_TO_EXTENSION[target_format])]
    return f"{stem}_converted{FORMAT_TO_EXTENSION[target_format]}"


def save_conversion(
    settings: Settings,
    *,
    job_id: str,
    output_filename: str,
    source_filename: str,
    source_format: str,
    target_format: str,
    data: bytes,
    summary: str,
    warnings: list[str],
    details: dict[str, Any],
) -> StoredConversion:
    ensure_converter_dirs(settings)
    file_id = uuid.uuid4().hex
    created_at = _iso(_now())
    stored = StoredConversion(
        file_id=file_id,
        job_id=job_id,
        output_filename=output_filename,
        source_filename=Path(source_filename).name,
        source_format=source_format,
        target_format=target_format,
        content_type=FORMAT_MIME_TYPES[target_format],
        size_bytes=len(data),
        created_at=created_at,
        summary=summary,
        warnings=list(warnings),
        details=dict(details),
    )
    output_path = _files_dir(settings) / f"{file_id}{FORMAT_TO_EXTENSION[target_format]}"
    temp_path = output_path.with_suffix(output_path.suffix + ".part")
    temp_path.write_bytes(data)
    temp_path.replace(output_path)
    stored.path = output_path

    meta_path = _meta_path(settings, file_id)
    meta_temp = meta_path.with_suffix(".json.part")
    meta_temp.write_text(json.dumps(stored.metadata(), indent=2), encoding="utf-8")
    meta_temp.replace(meta_path)
    return stored


def _read_metadata(meta_path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _from_metadata(settings: Settings, metadata: dict[str, Any]) -> StoredConversion | None:
    file_id = str(metadata.get("file_id", ""))
    target_format = str(metadata.get("target_format", ""))
    if not FILE_ID_RE.match(file_id) or target_format not in FORMAT_TO_EXTENSION:
        return None
    path = _files_dir(settings) / f"{file_id}{FORMAT_TO_EXTENSION[target_format]}"
    if not path.is_file():
        return None
    return StoredConversion(
        file_id=file_id,
        job_id=str(metadata.get("job_id", "")),
        output_filename=str(metadata.get("output_filename", f"converted{FORMAT_TO_EXTENSION[target_format]}")),
        source_filename=str(metadata.get("source_filename", "document")),
        source_format=str(metadata.get("source_format", "")),
        target_format=target_format,
        content_type=str(metadata.get("content_type", FORMAT_MIME_TYPES[target_format])),
        size_bytes=int(metadata.get("size_bytes", 0)),
        created_at=str(metadata.get("created_at", "")),
        summary=str(metadata.get("summary", "")),
        warnings=[str(item) for item in metadata.get("warnings", []) or []],
        details=dict(metadata.get("details", {}) or {}),
        path=path,
    )


def _is_expired(settings: Settings, stored: StoredConversion, now: datetime) -> bool:
    try:
        created = datetime.fromisoformat(stored.created_at)
    except ValueError:
        return True
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return created < now - timedelta(hours=settings.converter_retention_hours)


def purge_conversion(settings: Settings, stored: StoredConversion) -> None:
    if stored.path is not None:
        try:
            stored.path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove expired conversion file %s", stored.file_id)
    try:
        _meta_path(settings, stored.file_id).unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not remove expired conversion metadata %s", stored.file_id)


def load_conversion(settings: Settings, file_id: str) -> StoredConversion:
    if not FILE_ID_RE.match(file_id):
        raise NotFoundError("Converted file not found.")
    metadata = _read_metadata(_meta_path(settings, file_id))
    stored = _from_metadata(settings, metadata) if metadata else None
    if stored is None:
        raise NotFoundError("Converted file not found.")
    if _is_expired(settings, stored, _now()):
        purge_conversion(settings, stored)
        raise NotFoundError("Converted file has expired and was removed.")
    return stored


def find_by_job(settings: Settings, job_id: str) -> StoredConversion | None:
    if not FILE_ID_RE.match(job_id):
        return None
    now = _now()
    for meta_path in _files_dir(settings).glob("*.json"):
        metadata = _read_metadata(meta_path)
        if not metadata or str(metadata.get("job_id", "")) != job_id:
            continue
        stored = _from_metadata(settings, metadata)
        if stored is None:
            continue
        if _is_expired(settings, stored, now):
            purge_conversion(settings, stored)
            continue
        return stored
    return None


def cleanup_expired(settings: Settings, *, now: datetime | None = None) -> int:
    """Remove conversions older than the configured retention window."""
    files_dir = _files_dir(settings)
    if not files_dir.exists():
        return 0
    moment = now or _now()
    removed = 0
    for meta_path in list(files_dir.glob("*.json")):
        metadata = _read_metadata(meta_path)
        if not metadata:
            try:
                meta_path.unlink(missing_ok=True)
            except OSError:
                pass
            continue
        stored = _from_metadata(settings, metadata)
        if stored is None:
            try:
                meta_path.unlink(missing_ok=True)
            except OSError:
                pass
            continue
        if _is_expired(settings, stored, moment):
            purge_conversion(settings, stored)
            removed += 1
    return removed
