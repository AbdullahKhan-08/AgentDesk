import logging
from pathlib import Path

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from django.conf import settings
from pypdf import PdfReader

from support.pdf_utils import clean_extracted_text

logger = logging.getLogger(__name__)


embedding_fu = DefaultEmbeddingFunction()

ALLOWED_DOC_TYPES = frozenset({"Refund", "Warranty", "Shipping", "FAQ"})
TOP_K_RESULTS = 5

# Lazy PersistentClient so tests can point CHROMA_PERSIST_DIR at a temp dir.
_client = None
# Disable posthog and use a no-op telemetry impl so Chroma never sends data
# and never logs "Failed to send telemetry event ...".
_CHROMA_SETTINGS = Settings(
    anonymized_telemetry=False,
    chroma_telemetry_impl="support.chroma_telemetry.NoOpTelemetry",
)


def chroma_persist_path() -> str:
    """Absolute Chroma path from CHROMA_PERSIST_DIR (default: BASE_DIR/chroma_db)."""
    return str(Path(settings.CHROMA_PERSIST_DIR))


def get_chroma_client():
    """Return the cached PersistentClient for the current CHROMA_PERSIST_DIR."""
    global _client
    if _client is None:
        try:
            import posthog

            posthog.disabled = True
        except Exception:
            pass
        _client = chromadb.PersistentClient(
            path=chroma_persist_path(),
            settings=_CHROMA_SETTINGS,
        )
    return _client


def reset_chroma_client() -> None:
    """Drop the cached client so the next call uses the current persist dir."""
    global _client
    _client = None


def company_collection_name(company_id: int) -> str:
    """Build the Chroma collection name on the server from company ID."""
    return f"company_{int(company_id)}"


def get_company_collection(company_id: int):
    return get_chroma_client().get_or_create_collection(
        name=company_collection_name(company_id),
        embedding_function=embedding_fu,
        metadata={"hnsw:space": "cosine"},
    )


def chunk_text(text: str, chunk_size: int = 500) -> list[str]:
    words = text.split()
    chunks: list[str] = []
    current_chunk: list[str] = []
    current_size = 0

    for word in words:
        current_chunk.append(word)
        current_size += len(word) + 1

        if current_size >= chunk_size:
            chunks.append(" ".join(current_chunk))
            current_chunk = []
            current_size = 0

    if current_chunk:
        chunks.append(" ".join(current_chunk))

    return chunks


def delete_chunks_for_policy_document(
    company_id: int,
    policy_document_id: int,
) -> None:
    """Remove all Chroma chunks that belong to one PolicyDocument."""
    collection = get_company_collection(company_id)
    try:
        before_count = collection.count()
        matched = collection.get(
            where={"policy_document_id": int(policy_document_id)},
        )
        ids = list(matched.get("ids") or [])
        if ids:
            collection.delete(ids=ids)
        after_count = collection.count()
        logger.info(
            "Chroma delete for company=%s policy_document_id=%s: "
            "before=%s deleted_ids=%s after=%s",
            company_id,
            policy_document_id,
            before_count,
            len(ids),
            after_count,
        )
        expected = before_count - len(ids)
        if after_count != expected:
            logger.error(
                "Chroma delete count mismatch for company=%s "
                "policy_document_id=%s: before=%s deleted=%s after=%s "
                "expected_after=%s",
                company_id,
                policy_document_id,
                before_count,
                len(ids),
                after_count,
                expected,
            )
    except Exception as exc:
        logger.error(
            "Failed to delete chunks for policy document %s: %s",
            policy_document_id,
            exc,
        )
        raise


def index_policy_document_text(
    company_id: int,
    policy_document_id: int,
    doc_type: str,
    cleaned_text: str,
) -> int:
    """
    Chunk cleaned text and add it to the company collection.
    Each chunk stores policy_document_id, doc_type, and chunk_index.
    Returns the number of chunks written.
    """
    chunks = chunk_text(cleaned_text, chunk_size=500)
    if not chunks:
        raise ValueError("No text chunks to index.")

    collection = get_company_collection(company_id)
    ids = [
        f"policy_{int(policy_document_id)}_{i}"
        for i in range(len(chunks))
    ]
    metadatas = [
        {
            "policy_document_id": int(policy_document_id),
            "doc_type": str(doc_type),
            "chunk_index": i,
        }
        for i in range(len(chunks))
    ]
    collection.add(
        documents=chunks,
        ids=ids,
        metadatas=metadatas,
    )
    return len(chunks)


def index_policy_document(policy_document) -> int:
    """
    Extract, clean, and index a saved PolicyDocument file.
    Raises on failure; caller must remove any written chunks.
    """
    reader = PdfReader(policy_document.file.path)
    raw_text = ""
    for page in reader.pages:
        raw_text += page.extract_text() or ""
    cleaned = clean_extracted_text(raw_text)
    return index_policy_document_text(
        company_id=policy_document.company_id,
        policy_document_id=policy_document.pk,
        doc_type=policy_document.doc_type,
        cleaned_text=cleaned,
    )


def rebuild_company_kb(company_id: int) -> int:
    """
    Wipe the company collection and re-index every saved PolicyDocument.
    Returns total chunks written.
    """
    from support.models import PolicyDocument

    name = company_collection_name(company_id)
    try:
        get_chroma_client().delete_collection(name)
    except Exception:
        pass

    get_company_collection(company_id)
    total = 0
    docs = PolicyDocument.objects.filter(company_id=company_id).order_by(
        "uploaded_at",
        "pk",
    )
    for doc in docs:
        count = index_policy_document(doc)
        if doc.chunk_count != count:
            PolicyDocument.objects.filter(pk=doc.pk).update(chunk_count=count)
        total += count
    logger.info(
        "Rebuilt KB for company %s: %s chunks from %s documents",
        company_id,
        total,
        docs.count(),
    )
    return total


def _normalize_doc_type(doc_type: str | None) -> str | None:
    if doc_type is None:
        return None
    cleaned = str(doc_type).strip()
    if not cleaned:
        return None
    if cleaned not in ALLOWED_DOC_TYPES:
        logger.warning("Ignoring invalid doc_type=%r for KB search", cleaned)
        return None
    return cleaned


def _apply_similarity_threshold(
    company_id: int,
    query: str,
    docs: list,
    distances: list,
    metadatas: list,
    threshold: float,
) -> list[str]:
    """Log top similarities and keep chunks that pass the threshold."""
    top_scores = []
    for distance, meta in zip(distances, metadatas):
        similarity = 1.0 - float(distance)
        meta = meta or {}
        top_scores.append(
            {
                "similarity": round(similarity, 6),
                "policy_document_id": meta.get("policy_document_id"),
                "doc_type": meta.get("doc_type"),
            }
        )
    logger.info(
        "KB threshold filter company_id=%s query=%r top_similarities=%s",
        company_id,
        query,
        top_scores,
    )

    kept: list[str] = []
    for doc, distance in zip(docs, distances):
        # Cosine space: distance is 1 - similarity.
        similarity = 1.0 - float(distance)
        if similarity >= threshold:
            kept.append(doc)
    return kept


def _search_once(
    company_id: int,
    query: str,
    doc_type: str | None,
    threshold: float,
) -> str:
    """
    Run one Chroma query (optional doc_type filter) and apply threshold.
    Raises on Chroma/query failures so callers can treat them as tool errors.
    """
    collection = get_company_collection(company_id)
    count = collection.count()
    if count == 0:
        return "nothing found"

    query_kwargs: dict = {
        "query_texts": [query],
        "n_results": min(TOP_K_RESULTS, count),
        "include": ["documents", "distances", "metadatas"],
    }
    if doc_type:
        query_kwargs["where"] = {"doc_type": doc_type}

    results = collection.query(**query_kwargs)
    docs = (results.get("documents") or [[]])[0]
    distances = (results.get("distances") or [[]])[0]
    metadatas = (results.get("metadatas") or [[]])[0]

    if not docs:
        return "nothing found"

    kept = _apply_similarity_threshold(
        company_id=company_id,
        query=query,
        docs=docs,
        distances=distances,
        metadatas=metadatas,
        threshold=threshold,
    )
    if not kept:
        return "nothing found"
    return "\n\n".join(kept)


def search_knowledge_base(
    query,
    company_id: int,
    doc_type: str | None = None,
):
    """
    Search only the conversation company's collection.
    Optional doc_type filters by chunk metadata (Refund, Warranty, Shipping,
    FAQ). If a filtered search finds nothing, retries once without doc_type.
    Returns 'nothing found' when no chunk passes SIMILARITY_THRESHOLD.
    Raises on underlying search failures.
    """
    threshold = float(getattr(settings, "SIMILARITY_THRESHOLD", 0.37))
    normalized_type = _normalize_doc_type(doc_type)

    result = _search_once(
        company_id=company_id,
        query=query,
        doc_type=normalized_type,
        threshold=threshold,
    )
    if result == "nothing found" and normalized_type is not None:
        result = _search_once(
            company_id=company_id,
            query=query,
            doc_type=None,
            threshold=threshold,
        )
    return result
