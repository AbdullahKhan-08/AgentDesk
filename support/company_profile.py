"""Extract and apply company display_name / agent_name from policy text."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from django.conf import settings

from accounts.models import Company

logger = logging.getLogger(__name__)

PROFILE_TEXT_LIMIT = 3000
NAME_MAX_LEN = 60
_ALLOWED_NAME_RE = re.compile(r"^[A-Za-z0-9 &.'\-]+$")
_HTML_RE = re.compile(r"[<>]|</?\w+")
_URL_RE = re.compile(r"(?i)\bhttps?://|\bwww\.|\.com\b|\.net\b|\.org\b")
_TITLE_COMPANY_RE = re.compile(
    r"(?im)^\s*(.+?)\s+"
    r"(Refund\s+Policy|Shipping\s+Policy|Warranty(?:\s+Policy)?|"
    r"Product\s+FAQ|FAQ)\b",
)
_AGENT_NAME_RE = re.compile(
    r"(?i)\b(?:"
    r"assistant\s+name\s+is|"
    r"your\s+assistant|"
    r"support\s+agent"
    r")\s+"
    r"(?-i:([A-Z][A-Za-z0-9&.'\-]*"
    r"(?:\s+[A-Z][A-Za-z0-9&.'\-]*){0,2}))"
)


def sanitize_profile_name(raw: Any) -> str | None:
    """
    Trim and validate an extracted name.
    Allowed: letters, digits, space, & . ' - ; max 60 chars.
    """
    if raw is None:
        return None
    text = " ".join(str(raw).split())
    if not text:
        return None
    if len(text) > NAME_MAX_LEN:
        return None
    if "\n" in str(raw) or "\r" in str(raw):
        return None
    if _HTML_RE.search(text) or "<" in text or ">" in text:
        return None
    if _URL_RE.search(text):
        return None
    if not _ALLOWED_NAME_RE.fullmatch(text):
        return None
    lowered = text.casefold()
    if lowered in {"null", "none", "n/a", "undefined", "script"}:
        return None
    return text


def extract_company_profile_regex(text: str) -> dict[str, str | None]:
    """Simple pattern fallback when the LLM is unavailable."""
    sample = (text or "")[:PROFILE_TEXT_LIMIT]
    company_name = None
    agent_name = None
    title_match = _TITLE_COMPANY_RE.search(sample)
    if title_match:
        company_name = sanitize_profile_name(title_match.group(1))
    agent_match = _AGENT_NAME_RE.search(sample)
    if agent_match:
        agent_name = sanitize_profile_name(agent_match.group(1))
    return {
        "company_name": company_name,
        "agent_name": agent_name,
    }


def _parse_profile_json(raw: str) -> dict[str, str | None] | None:
    text = (raw or "").strip()
    if not text:
        return None
    # Allow a fenced JSON block if the model wraps it.
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return None
        text = text[start : end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    return {
        "company_name": sanitize_profile_name(data.get("company_name")),
        "agent_name": sanitize_profile_name(data.get("agent_name")),
    }


def extract_company_profile(text: str) -> dict[str, str | None]:
    """
    Extract company_name and agent_name from document text.
    Tries the LLM first; falls back to regex on failure or missing key.
    Never raises.
    """
    sample = (text or "")[:PROFILE_TEXT_LIMIT]
    if not sample.strip():
        return {"company_name": None, "agent_name": None}

    api_key = (getattr(settings, "ANTHROPIC_API_KEY", "") or "").strip()
    if api_key:
        try:
            from support.agents import extract_company_profile_via_llm

            raw = extract_company_profile_via_llm(sample)
            parsed = _parse_profile_json(raw)
            if parsed is not None:
                return parsed
            logger.warning(
                "Company profile LLM returned non-JSON; using regex fallback.",
            )
        except Exception as exc:
            logger.warning(
                "Company profile LLM failed; using regex fallback: %s",
                exc,
            )
    return extract_company_profile_regex(sample)


def apply_extracted_profile(
    company: Company,
    extracted: dict[str, str | None],
) -> dict[str, str]:
    """
    Fill empty company profile fields from extracted values.
    Respects profile_locked. Never overwrites filled fields.
    Returns a dict of fields that were updated.
    """
    if company.profile_locked:
        return {}

    updates: dict[str, str] = {}
    company_name = sanitize_profile_name(extracted.get("company_name"))
    agent_name = sanitize_profile_name(extracted.get("agent_name"))

    if company_name and company.needs_display_name():
        updates["display_name"] = company_name
    if agent_name and company.needs_agent_name():
        updates["agent_name"] = agent_name

    if updates:
        for field, value in updates.items():
            setattr(company, field, value)
        company.save(update_fields=list(updates.keys()))
        logger.info(
            "Updated company %s profile fields: %s",
            company.pk,
            ", ".join(updates.keys()),
        )
    return updates


def maybe_update_company_profile_from_text(
    company: Company,
    text: str,
) -> dict[str, str]:
    """
    Run extraction and apply empty fields. Never raises.
    """
    try:
        if company.profile_locked:
            return {}
        if not company.needs_display_name() and not company.needs_agent_name():
            return {}
        extracted = extract_company_profile(text)
        # Re-fetch to avoid stale locked/filled state.
        company.refresh_from_db()
        return apply_extracted_profile(company, extracted)
    except Exception as exc:
        logger.error(
            "Company profile update failed for company %s: %s",
            getattr(company, "pk", None),
            exc,
        )
        return {}


def policy_document_text(doc) -> str:
    """Best-effort cleaned text from a stored PolicyDocument PDF."""
    from support.pdf_utils import clean_extracted_text, validate_and_extract_pdf

    try:
        with doc.file.open("rb") as handle:
            _content, _hash, cleaned = validate_and_extract_pdf(handle)
        return cleaned or ""
    except Exception:
        try:
            from pypdf import PdfReader

            reader = PdfReader(doc.file.path)
            parts: list[str] = []
            for page in reader.pages:
                parts.append(page.extract_text() or "")
            return clean_extracted_text("\n".join(parts))
        except Exception as exc:
            logger.warning(
                "Could not read text for PolicyDocument %s: %s",
                getattr(doc, "pk", None),
                exc,
            )
            return ""


def refresh_company_profile_from_documents(company: Company) -> dict[str, str]:
    """
    Walk the company's policy documents and fill empty profile fields.
    Respects profile_locked. Never raises.
    """
    from accounts.helpers import for_company
    from support.models import PolicyDocument

    try:
        company.refresh_from_db()
        if company.profile_locked:
            return {}
        applied: dict[str, str] = {}
        docs = for_company(PolicyDocument, company).order_by("uploaded_at", "pk")
        for doc in docs:
            company.refresh_from_db()
            if company.profile_locked:
                break
            if not company.needs_display_name() and not company.needs_agent_name():
                break
            text = policy_document_text(doc)
            if not text.strip():
                continue
            chunk = maybe_update_company_profile_from_text(company, text)
            applied.update(chunk)
        return applied
    except Exception as exc:
        logger.error(
            "refresh_company_profile_from_documents failed for %s: %s",
            getattr(company, "pk", None),
            exc,
        )
        return {}
