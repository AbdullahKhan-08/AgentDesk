"""Company Admin views for policy PDF upload and management."""

from __future__ import annotations

import logging

from django.contrib import messages
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import company_admin_required
from accounts.helpers import for_company
from support.forms import PolicyDocumentUploadForm
from support.models import PolicyDocument
from support.pdf_utils import PdfValidationError, validate_and_extract_pdf
from support.rag import (
    delete_chunks_for_policy_document,
    index_policy_document_text,
)

logger = logging.getLogger(__name__)


@company_admin_required
def policy_documents(request: HttpRequest) -> HttpResponse:
    company = request.company
    documents = for_company(PolicyDocument, company)
    form = PolicyDocumentUploadForm()

    if request.method == "POST":
        form = PolicyDocumentUploadForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded = form.cleaned_data["file"]
            doc_type = form.cleaned_data["doc_type"]
            title = form.cleaned_data["title"].strip()
            try:
                _content, file_hash, cleaned_text = validate_and_extract_pdf(
                    uploaded,
                )
            except PdfValidationError as exc:
                messages.error(request, exc.message)
                return render(
                    request,
                    "support/policy_documents.html",
                    {
                        "company": company,
                        "documents": documents,
                        "form": form,
                    },
                )

            if for_company(PolicyDocument, company).filter(
                file_hash=file_hash,
            ).exists():
                messages.error(
                    request,
                    "This file was already uploaded for your company "
                    "(duplicate document).",
                )
                return render(
                    request,
                    "support/policy_documents.html",
                    {
                        "company": company,
                        "documents": documents,
                        "form": form,
                    },
                )

            same_type_exists = for_company(PolicyDocument, company).filter(
                doc_type=doc_type,
            ).exists()

            doc = PolicyDocument(
                company=company,
                doc_type=doc_type,
                title=title,
                file_hash=file_hash,
                chunk_count=0,
            )
            original_name = getattr(uploaded, "name", "policy.pdf") or (
                "policy.pdf"
            )
            if not original_name.lower().endswith(".pdf"):
                original_name = f"{original_name}.pdf"

            try:
                with transaction.atomic():
                    doc.file.save(
                        original_name,
                        ContentFile(_content),
                        save=False,
                    )
                    doc.save()

                    try:
                        chunk_count = index_policy_document_text(
                            company_id=company.pk,
                            policy_document_id=doc.pk,
                            doc_type=doc.doc_type,
                            cleaned_text=cleaned_text,
                        )
                    except Exception:
                        delete_chunks_for_policy_document(
                            company.pk,
                            doc.pk,
                        )
                        raise

                    doc.chunk_count = chunk_count
                    doc.save(update_fields=["chunk_count"])
            except IntegrityError:
                messages.error(
                    request,
                    "This file was already uploaded for your company "
                    "(duplicate document).",
                )
                return redirect("policy_documents")
            except Exception as exc:
                logger.error("Policy document upload failed: %s", exc)
                if doc.pk:
                    try:
                        delete_chunks_for_policy_document(company.pk, doc.pk)
                    except Exception:
                        pass
                    PolicyDocument.objects.filter(pk=doc.pk).delete()
                messages.error(
                    request,
                    "Upload failed while indexing. Nothing was saved. "
                    "Please try again.",
                )
                return redirect("policy_documents")

            messages.success(
                request,
                f'"{doc.title}" uploaded and indexed '
                f"({doc.chunk_count} chunks).",
            )
            if same_type_exists:
                messages.warning(
                    request,
                    f"A {doc_type} document already exists for your company. "
                    "Both are kept in the knowledge base.",
                )
            return redirect("policy_documents")

    return render(
        request,
        "support/policy_documents.html",
        {
            "company": company,
            "documents": documents,
            "form": form,
        },
    )


@company_admin_required
@require_POST
def policy_document_delete(
    request: HttpRequest,
    pk: int,
) -> HttpResponse:
    company = request.company
    doc = get_object_or_404(
        for_company(PolicyDocument, company),
        pk=pk,
    )
    title = doc.title
    # Chroma chunks and the stored file are removed by the post_delete signal.
    doc.delete()
    messages.success(
        request,
        f'"{title}" deleted and removed from the knowledge base.',
    )
    return redirect("policy_documents")
