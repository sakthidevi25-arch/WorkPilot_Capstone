from __future__ import annotations

import logging
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError
from app.rag.vectorstore import get_client
from app.schemas.incidents import SimilarIncident
from app.services.embeddings import EmbeddingService

logger = logging.getLogger(__name__)


def incident_collection_name(settings: Settings) -> str:
    return f"incident_history_{settings.embedding_backend}_{settings.effective_embedding_dimensions}"


def get_incident_collection(settings: Settings):
    return get_client(settings).get_or_create_collection(
        name=incident_collection_name(settings),
        metadata={
            "hnsw:space": "cosine",
            "embedding_backend": settings.embedding_backend,
            "embedding_dimensions": settings.effective_embedding_dimensions,
        },
    )


def _text(record: Any) -> str:
    parts = [
        str(getattr(record, "number", "")),
        str(getattr(record, "short_description", "")),
        str(getattr(record, "description", "")),
        f"Category: {getattr(record, 'category', '')}",
        f"Severity: {getattr(record, 'severity', '')}",
        f"Priority: {getattr(record, 'priority', '')}",
        f"Assignment group: {getattr(record, 'assignment_group', '')}",
        f"State: {getattr(record, 'state', '')}",
    ]
    resolution = getattr(record, "resolution_notes", None)
    if resolution:
        parts.append(f"Resolution: {resolution}")
    return "\n".join(part for part in parts if part).strip()


def _metadata(record: Any) -> dict[str, str]:
    values = {
        "number": getattr(record, "number", ""),
        "short_description": getattr(record, "short_description", ""),
        "description": (getattr(record, "description", "") or "")[:6000],
        "category": getattr(record, "category", ""),
        "severity": getattr(record, "severity", ""),
        "priority": getattr(record, "priority", ""),
        "state": getattr(record, "state", ""),
        "assignment_group": getattr(record, "assignment_group", ""),
        "resolution_notes": (getattr(record, "resolution_notes", None) or "")[:6000],
    }
    return {key: str(value or "") for key, value in values.items()}


def index_incident(
    record: Any,
    *,
    settings: Settings,
    embeddings: EmbeddingService,
) -> None:
    collection = get_incident_collection(settings)
    number = str(getattr(record, "number", "") or "").strip()
    if not number:
        return
    try:
        collection.delete(where={"number": number})
    except Exception:  # noqa: BLE001 - deleting an absent record is harmless
        logger.debug("No existing incident vectors for %s", number)
    text = _text(record)
    try:
        vector = embeddings.embed_documents([text])[0]
        collection.add(
            ids=[number],
            documents=[text],
            embeddings=[vector],
            metadatas=[_metadata(record)],
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Incident indexing failed for %s: %s", number, type(exc).__name__)


def rebuild_incident_index(
    records: list[Any],
    *,
    settings: Settings,
    embeddings: EmbeddingService,
) -> None:
    collection = get_incident_collection(settings)
    try:
        existing = collection.get(include=[]).get("ids") or []
        if existing:
            collection.delete(ids=list(existing))
    except Exception:  # noqa: BLE001
        logger.debug("Incident collection reset was not required")
    for record in records:
        index_incident(record, settings=settings, embeddings=embeddings)


def search_similar_incidents(
    *,
    query: str,
    top_k: int,
    settings: Settings,
    embeddings: EmbeddingService,
    min_score: float = 0.05,
) -> list[SimilarIncident]:
    cleaned = " ".join((query or "").split())
    if not cleaned:
        return []
    collection = get_incident_collection(settings)
    try:
        available = collection.count()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Incident collection count failed: %s", type(exc).__name__)
        return []
    if available == 0:
        return []
    try:
        vector = embeddings.embed_query(cleaned)
        results = collection.query(
            query_embeddings=[vector],
            n_results=min(max(1, top_k), available),
            include=["metadatas", "distances"],
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Incident similarity search failed: %s", type(exc).__name__)
        raise AppError(
            "Historical incident search is temporarily unavailable.",
            status_code=503,
            code="incident_search_unavailable",
        ) from exc

    metadatas = (results.get("metadatas") or [[]])[0]
    distances = (results.get("distances") or [[]])[0]
    matches: list[SimilarIncident] = []
    for metadata, distance in zip(metadatas, distances):
        if not isinstance(metadata, dict):
            continue
        score = max(0.0, min(1.0, 1.0 - float(distance)))
        if score < min_score:
            continue
        matches.append(
            SimilarIncident(
                number=str(metadata.get("number", "")),
                short_description=str(metadata.get("short_description", "")),
                description=str(metadata.get("description", "")),
                category=str(metadata.get("category", "")),
                severity=str(metadata.get("severity", "")),
                priority=str(metadata.get("priority", "")),
                state=str(metadata.get("state", "")),
                assignment_group=str(metadata.get("assignment_group", "")),
                resolution_notes=metadata.get("resolution_notes") or None,
                similarity=round(score, 4),
            )
        )
    return matches
