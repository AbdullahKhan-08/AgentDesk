"""Cleanup hooks for PolicyDocument deletions."""

from __future__ import annotations

import logging

from django.db.models.signals import post_delete
from django.dispatch import receiver

from support.models import PolicyDocument
from support.rag import delete_chunks_for_policy_document

logger = logging.getLogger(__name__)


@receiver(post_delete, sender=PolicyDocument)
def cleanup_policy_document_after_delete(
    sender,
    instance: PolicyDocument,
    **kwargs,
) -> None:
    """
    After the DB row is gone, remove Chroma chunks and the stored PDF.
    Chroma or file failures are logged only; the row is already deleted.
    """
    company_id = instance.company_id
    document_id = instance.pk

    try:
        delete_chunks_for_policy_document(company_id, document_id)
    except Exception as exc:
        logger.error(
            "Chroma cleanup failed after PolicyDocument delete "
            "company_id=%s policy_document_id=%s: %s",
            company_id,
            document_id,
            exc,
        )

    name = getattr(instance.file, "name", "") or ""
    if name:
        try:
            instance.file.delete(save=False)
        except Exception as exc:
            logger.error(
                "File cleanup failed after PolicyDocument delete "
                "company_id=%s policy_document_id=%s path=%s: %s",
                company_id,
                document_id,
                name,
                exc,
            )
