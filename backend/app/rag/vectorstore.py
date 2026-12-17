import hashlib
import logging
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError, ValidationAppError
from app.rag.chunking import extract_document, file_extension, split_into_chunks
from app.schemas.common import Citation
from app.schemas.documents import DocumentInfo
from app.services.embeddings import EmbeddingService

logger = logging.getLogger(__name__)


@lru_cache
def _client(path: str):
    import chromadb
    from chromadb.config import Settings as ChromaSettings

    return chromadb.PersistentClient(
        path=path,
        settings=ChromaSettings(anonymized_telemetry=False, allow_reset=False),
    )


def get_client(settings: Settings):
    return _client(str(settings.chroma_dir.resolve()))


def get_collection(settings: Settings):
    return get_client(settings).get_or_create_collection(
        name=settings.collection_name,
        metadata={
            "hnsw:space": "cosine",
            "embedding_backend": settings.embedding_backend,
            "embedding_dimensions": settings.effective_embedding_dimensions,
        },
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ingest_document(
    *,
    filename: str,
    content: bytes,
    settings: Settings,
    embeddings: EmbeddingService,
    project_id: str | None = None,
    document_id: str | None = None,
    source: str = "upload",
    version: int = 1,
    file_hash: str | None = None,
    uploaded_at: str | None = None,
) -> tuple[DocumentInfo, bool]:
    if len(content) > settings.max_upload_bytes:
        raise ValidationAppError(
            f"File is larger than the {settings.max_upload_mb} MB upload limit."
        )

    extracted = extract_document(filename, content)
    chunks = split_into_chunks(extracted)
    digest = file_hash or hashlib.sha256(content).hexdigest()
    explicit_document = bool(document_id)
    source_id = document_id or digest[:32]
    collection = get_collection(settings)

    if project_id and not explicit_document:
        existing = collection.get(
            where={
                "$and": [
                    {"project_id": project_id},
                    {"file_hash": digest},
                ]
            },
            limit=1,
            include=["metadatas"],
        )
        existing_metadata = (existing.get("metadatas") or [None])[0]
        if existing_metadata:
            return _document_from_metadata(existing_metadata, collection), True

    if not project_id and not explicit_document:
        existing = collection.get(
            where={"file_hash": digest},
            limit=1,
            include=["metadatas"],
        )
        existing_metadata = (existing.get("metadatas") or [None])[0]
        if existing_metadata:
            return _document_from_metadata(existing_metadata, collection), True

    try:
        collection.delete(where={"source_id": source_id})
    except Exception:  # noqa: BLE001 - deleting a missing id is harmless
        logger.debug("No existing vectors to delete for source %s", source_id)

    uploaded = uploaded_at or _now()
    documents = [chunk.text for chunk in chunks]
    vectors = embeddings.embed_documents(documents)
    ids: list[str] = []
    metadatas: list[dict[str, Any]] = []

    for index, chunk in enumerate(chunks):
        metadata: dict[str, Any] = {
            "source_id": source_id,
            "document_id": document_id or source_id,
            "filename": filename,
            "file_type": extracted.file_type,
            "file_hash": digest,
            "source": source,
            "version": version,
            "chunk_index": index,
            "uploaded_at": uploaded,
            "embedding_backend": embeddings.backend,
            "size_bytes": len(content),
            "doc_pages": extracted.pages or 0,
        }
        if project_id:
            metadata["project_id"] = project_id
        if chunk.page is not None:
            metadata["page"] = chunk.page
        if chunk.section:
            metadata["section"] = chunk.section[:300]
        ids.append(f"{source_id}:{index}")
        metadatas.append(metadata)

    try:
        collection.add(ids=ids, documents=documents, embeddings=vectors, metadatas=metadatas)
    except Exception as exc:  # noqa: BLE001
        logger.error("ChromaDB ingestion failed: %s", type(exc).__name__)
        raise AppError(
            "The document could not be indexed. Check the vector store and try again.",
            status_code=500,
            code="vector_store_error",
        ) from exc

    info = DocumentInfo(
        source_id=source_id,
        project_id=project_id,
        filename=filename,
        file_type=extracted.file_type,
        source="github" if source == "github" else "upload",
        status="indexed",
        storage_status="stored",
        index_status="indexed",
        chunks=len(chunks),
        pages=extracted.pages,
        size_bytes=len(content),
        version=version,
        uploaded_at=uploaded,
        updated_at=uploaded,
        indexed_at=uploaded,
        embedding_backend=embeddings.backend,
    )
    return info, False


def _document_from_metadata(metadata: dict[str, Any], collection) -> DocumentInfo:
    source_id = str(metadata.get("source_id", ""))
    stored = collection.get(
        where={"source_id": source_id},
        include=["metadatas"],
    )
    metadatas = stored.get("metadatas") or []
    pages = max(
        (int(item.get("page", 0)) for item in metadatas if isinstance(item, dict)),
        default=0,
    )
    doc_pages = max(
        (int(item.get("doc_pages", 0)) for item in metadatas if isinstance(item, dict)),
        default=0,
    )
    return DocumentInfo(
        source_id=source_id,
        project_id=metadata.get("project_id"),
        filename=str(metadata.get("filename", "document")),
        file_type=str(metadata.get("file_type", file_extension(str(metadata.get("filename", ""))))),
        source="github" if metadata.get("source") == "github" else "upload",
        status="indexed",
        storage_status="stored",
        index_status="indexed",
        chunks=len(metadatas),
        pages=doc_pages or (pages or None),
        size_bytes=int(metadata.get("size_bytes", 0) or 0),
        version=int(metadata.get("version", 1) or 1),
        uploaded_at=metadata.get("uploaded_at"),
        updated_at=metadata.get("uploaded_at"),
        indexed_at=metadata.get("uploaded_at"),
        embedding_backend=str(metadata.get("embedding_backend", "gemini")),
    )


def list_documents(settings: Settings, project_id: str | None = None) -> list[DocumentInfo]:
    collection = get_collection(settings)
    get_kwargs: dict[str, Any] = {"include": ["metadatas"]}
    if project_id:
        get_kwargs["where"] = {"project_id": project_id}
    stored = collection.get(**get_kwargs)
    metadatas = [item for item in (stored.get("metadatas") or []) if isinstance(item, dict)]

    grouped: dict[str, list[dict[str, Any]]] = {}
    for metadata in metadatas:
        source_id = str(metadata.get("source_id", ""))
        if source_id:
            grouped.setdefault(source_id, []).append(metadata)

    documents: list[DocumentInfo] = []
    for source_id, items in grouped.items():
        first = items[0]
        page_values = [int(item.get("page", 0)) for item in items]
        doc_pages = max((int(item.get("doc_pages", 0)) for item in items), default=0)
        documents.append(
            DocumentInfo(
                source_id=source_id,
                project_id=first.get("project_id"),
                filename=str(first.get("filename", "document")),
                file_type=str(first.get("file_type", "unknown")),
                source="github" if first.get("source") == "github" else "upload",
                status="indexed",
                storage_status="stored",
                index_status="indexed",
                chunks=len(items),
                pages=doc_pages or (max(page_values) if page_values else None),
                size_bytes=int(first.get("size_bytes", 0) or 0),
                version=int(first.get("version", 1) or 1),
                uploaded_at=first.get("uploaded_at"),
                updated_at=first.get("uploaded_at"),
                indexed_at=first.get("uploaded_at"),
                embedding_backend=str(first.get("embedding_backend", settings.embedding_backend)),
            )
        )
    documents.sort(key=lambda item: item.uploaded_at or "", reverse=True)
    return documents


def delete_document(
    source_id: str, settings: Settings, project_id: str | None = None
) -> None:
    collection = get_collection(settings)
    where: dict[str, Any] = {"source_id": source_id}
    if project_id:
        where = {"$and": [{"source_id": source_id}, {"project_id": project_id}]}
    stored = collection.get(where=where, limit=1, include=["metadatas"])
    if not stored.get("ids"):
        raise NotFoundError("Document not found in the knowledge base.")
    collection.delete(where=where)


def _project_filter(project_ids: list[str]) -> dict[str, Any]:
    if len(project_ids) == 1:
        return {"project_id": project_ids[0]}
    return {"project_id": {"$in": project_ids}}


def search_documents(
    *,
    query: str,
    top_k: int,
    settings: Settings,
    embeddings: EmbeddingService,
    min_score: float = 0.12,
    project_ids: list[str] | None = None,
) -> list[Citation]:
    if project_ids is not None and not project_ids:
        return []

    collection = get_collection(settings)
    where = _project_filter(project_ids) if project_ids else None
    try:
        if where:
            available = len(collection.get(where=where, include=[]).get("ids") or [])
        else:
            available = collection.count()
    except Exception as exc:  # noqa: BLE001
        logger.error("ChromaDB count failed: %s", type(exc).__name__)
        raise AppError(
            "The knowledge base is unavailable.", status_code=503, code="vector_store_error"
        ) from exc
    if available == 0:
        return []

    vector = embeddings.embed_query(query)
    try:
        results = collection.query(
            query_embeddings=[vector],
            n_results=min(max(1, top_k), available),
            where=where,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("ChromaDB query failed: %s", type(exc).__name__)
        raise AppError(
            "The knowledge base search failed.", status_code=500, code="vector_store_error"
        ) from exc

    documents = (results.get("documents") or [[]])[0]
    metadatas = (results.get("metadatas") or [[]])[0]
    distances = (results.get("distances") or [[]])[0]

    citations: list[Citation] = []
    for text, metadata, distance in zip(documents, metadatas, distances):
        if not isinstance(metadata, dict):
            continue
        score = max(0.0, min(1.0, 1.0 - float(distance)))
        if score < min_score:
            continue
        page = metadata.get("page")
        citations.append(
            Citation(
                source_id=str(metadata.get("source_id", "")),
                project_id=metadata.get("project_id"),
                filename=str(metadata.get("filename", "document")),
                page=int(page) if page is not None else None,
                section=metadata.get("section"),
                chunk_index=metadata.get("chunk_index"),
                excerpt=_excerpt(text),
                score=round(score, 4),
                embedding_backend=str(metadata.get("embedding_backend", embeddings.backend)),
            )
        )
    return citations


def _excerpt(text: str, limit: int = 420) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "..."


def document_count(settings: Settings, project_id: str | None = None) -> int:
    try:
        collection = get_collection(settings)
        if project_id:
            return len(collection.get(where={"project_id": project_id}, include=[]).get("ids") or [])
        return collection.count()
    except Exception:  # noqa: BLE001
        return 0
