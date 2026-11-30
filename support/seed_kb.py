"""Turn on-disk seed PDFs into PolicyDocument records, then rebuild KB."""

from __future__ import annotations

import logging
from pathlib import Path

from django.core.files.base import ContentFile

from support.models import PolicyDocument
from support.pdf_utils import compute_file_hash
from support.rag import rebuild_company_kb

logger = logging.getLogger(__name__)

SEED_DOC_TYPES: dict[str, str] = {
    "refund_policy.pdf": PolicyDocument.DOC_TYPE_REFUND,
    "warranty_policy.pdf": PolicyDocument.DOC_TYPE_WARRANTY,
    "product_faq.pdf": PolicyDocument.DOC_TYPE_FAQ,
    "shipping_policy.pdf": PolicyDocument.DOC_TYPE_SHIPPING,
}


def infer_doc_type(filename: str) -> str:
    lower = filename.lower()
    if lower in SEED_DOC_TYPES:
        return SEED_DOC_TYPES[lower]
    if "refund" in lower:
        return PolicyDocument.DOC_TYPE_REFUND
    if "warranty" in lower:
        return PolicyDocument.DOC_TYPE_WARRANTY
    if "shipping" in lower:
        return PolicyDocument.DOC_TYPE_SHIPPING
    return PolicyDocument.DOC_TYPE_FAQ


def title_from_filename(filename: str) -> str:
    stem = Path(filename).stem
    return stem.replace("_", " ").replace("-", " ").title()


def ensure_policy_documents_from_folder(company, docs_path: str | Path) -> int:
    """
    Create PolicyDocument rows for each PDF in docs_path (skip duplicates
    by file hash). Does not index; call rebuild afterwards.
    Returns how many new documents were created.
    """
    folder = Path(docs_path)
    if not folder.is_dir():
        logger.warning(
            "Seed docs folder missing for company %s: %s",
            company.pk,
            folder,
        )
        return 0

    created = 0
    for pdf_path in sorted(folder.glob("*.pdf")):
        content = pdf_path.read_bytes()
        if not content.startswith(b"%PDF"):
            logger.warning("Skipping non-PDF seed file: %s", pdf_path)
            continue

        file_hash = compute_file_hash(content)
        if PolicyDocument.objects.filter(
            company=company,
            file_hash=file_hash,
        ).exists():
            continue

        doc = PolicyDocument(
            company=company,
            doc_type=infer_doc_type(pdf_path.name),
            title=title_from_filename(pdf_path.name),
            file_hash=file_hash,
            chunk_count=0,
        )
        doc.file.save(
            pdf_path.name,
            ContentFile(content),
            save=False,
        )
        doc.save()
        created += 1
        logger.info(
            "Seeded PolicyDocument %s for company %s from %s",
            doc.pk,
            company.pk,
            pdf_path.name,
        )
    return created


def sync_seed_policy_documents(company, docs_path: str | Path) -> int:
    """
    Ensure seed PDFs exist as PolicyDocument rows, then rebuild the
    company Chroma collection from those records.
    Returns total chunks after rebuild.
    """
    ensure_policy_documents_from_folder(company, docs_path)
    return rebuild_company_kb(company.pk)
