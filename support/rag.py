import os
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from django.conf import settings
from pypdf import PdfReader

client = chromadb.PersistentClient(path="./chroma_db")
embedding_fu = DefaultEmbeddingFunction()


def company_collection_name(company_id: int) -> str:
    """Build the Chroma collection name on the server from company ID."""
    return f"company_{int(company_id)}"


def get_company_collection(company_id: int):
    return client.get_or_create_collection(
        name=company_collection_name(company_id),
        embedding_function=embedding_fu,
        metadata={"hnsw:space": "cosine"},
    )


def chunk_text(text, chunk_size=500):
    words = text.split()
    chunks = []
    current_chunk = []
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


def load_documents_for_company(company_id: int, docs_path: str | None = None):
    """
    Load PDFs from a folder into that company's Chroma collection.
    Default path: support/documents/company_<id>/
    """
    if docs_path is None:
        docs_path = str(
            Path("support") / "documents" / f"company_{int(company_id)}"
        )

    name = company_collection_name(company_id)
    try:
        client.delete_collection(name)
    except Exception:
        pass

    collection = get_company_collection(company_id)
    documents = []
    ids = []

    if not os.path.isdir(docs_path):
        print(f"No documents folder for company {company_id}: {docs_path}")
        return 0

    for filename in sorted(os.listdir(docs_path)):
        if not filename.endswith(".pdf"):
            continue
        filepath = os.path.join(docs_path, filename)
        reader = PdfReader(filepath)
        raw_text = ""
        for page in reader.pages:
            raw_text += page.extract_text() or ""

        chunks = chunk_text(raw_text, chunk_size=500)
        for i, chunk in enumerate(chunks):
            documents.append(chunk)
            ids.append(f"{filename}_{i}")

    if documents:
        collection.add(documents=documents, ids=ids)

    print(
        f"Loaded {len(documents)} chunks into {name} from {docs_path}"
    )
    return len(documents)


def load_documents():
    """
    Backwards-compatible loader: indexes every support/documents/company_<id>/
    folder found on disk.
    """
    root = Path("support") / "documents"
    if not root.exists():
        print("No support/documents folder found")
        return

    total = 0
    for path in sorted(root.iterdir()):
        if path.is_dir() and path.name.startswith("company_"):
            company_id = path.name.replace("company_", "", 1)
            if company_id.isdigit():
                total += load_documents_for_company(int(company_id), str(path))
    print(f"Total chunks loaded: {total}")


def search_knowledge_base(query, company_id: int):
    """
    Search only the conversation company's collection.
    Returns 'nothing found' when no chunk passes SIMILARITY_THRESHOLD.
    """
    collection = get_company_collection(company_id)
    threshold = float(getattr(settings, "SIMILARITY_THRESHOLD", 0.35))

    try:
        count = collection.count()
        if count == 0:
            return "nothing found"
        results = collection.query(
            query_texts=[query],
            n_results=min(3, count),
            include=["documents", "distances"],
        )
    except Exception as exc:
        print(f"KB search error: {exc}")
        return "nothing found"

    docs = (results.get("documents") or [[]])[0]
    distances = (results.get("distances") or [[]])[0]

    if not docs:
        return "nothing found"

    kept = []
    for doc, distance in zip(docs, distances):
        # Cosine space: distance is 1 - similarity.
        similarity = 1.0 - float(distance)
        if similarity >= threshold:
            kept.append(doc)

    if not kept:
        return "nothing found"

    return "\n\n".join(kept)
