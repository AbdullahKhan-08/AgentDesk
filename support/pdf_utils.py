"""PDF validation and text cleaning for policy document uploads."""

from __future__ import annotations

import hashlib
import io
import re
import unicodedata
from typing import BinaryIO

from pypdf import PdfReader
from pypdf._encryption import PasswordType
from pypdf.errors import PdfReadError

MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 100
MIN_READABLE_CHARS = 40


class PdfValidationError(Exception):
    """Raised when an uploaded PDF fails a required check."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def clean_extracted_text(text: str) -> str:
    """
    Remove control characters, normalise whitespace, and insert spaces
    where PDF extraction often joins words (without splitting brand names).
    """
    cleaned_chars: list[str] = []
    for ch in text:
        if ch in "\n\r\t":
            cleaned_chars.append(" ")
            continue
        category = unicodedata.category(ch)
        # Replace other control chars (e.g. \\x7f) with a space so
        # neighbouring words do not stick together.
        if category.startswith("C"):
            cleaned_chars.append(" ")
            continue
        cleaned_chars.append(ch)

    text = "".join(cleaned_chars)
    # Space after sentence punctuation when the next word was glued on.
    text = re.sub(r"([.!?])([A-Za-z])", r"\1 \2", text)
    # Space after comma/semicolon/colon when the next word was glued on.
    text = re.sub(r"([,;:])([A-Za-z])", r"\1 \2", text)
    # Bullet-like leftover: letter glued to a following capital sentence.
    # Only when the left word is long (avoids splitting CoolBreeze).
    text = re.sub(
        r"(?<=[a-z]{5})(?=[A-Z][a-z])",
        " ",
        text,
    )
    text = re.sub(r"\s+", " ", text).strip()
    return text


def compute_file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def validate_and_extract_pdf(uploaded_file: BinaryIO) -> tuple[bytes, str, str]:
    """
    Validate an uploaded PDF and return (raw_bytes, sha256_hex, cleaned_text).

    Raises PdfValidationError with a clear message for each failure.
    """
    size = getattr(uploaded_file, "size", None)
    if size is not None and size > MAX_PDF_BYTES:
        raise PdfValidationError(
            "File is too large. Maximum size is 10 MB."
        )

    uploaded_file.seek(0)
    content = uploaded_file.read()
    if size is None and len(content) > MAX_PDF_BYTES:
        raise PdfValidationError(
            "File is too large. Maximum size is 10 MB."
        )

    if not content.startswith(b"%PDF"):
        raise PdfValidationError(
            "File is not a real PDF. Upload a valid PDF file."
        )

    file_hash = compute_file_hash(content)

    try:
        reader = PdfReader(io.BytesIO(content))
    except PdfReadError as exc:
        raise PdfValidationError(
            "File is not a readable PDF. Upload a valid PDF file."
        ) from exc
    except Exception as exc:
        raise PdfValidationError(
            "File is not a readable PDF. Upload a valid PDF file."
        ) from exc

    if reader.is_encrypted:
        try:
            decrypted = reader.decrypt("")
        except Exception as exc:
            raise PdfValidationError(
                "PDF is password protected. Remove the password and try again."
            ) from exc
        if decrypted == PasswordType.NOT_DECRYPTED:
            raise PdfValidationError(
                "PDF is password protected. Remove the password and try again."
            )

    page_count = len(reader.pages)
    if page_count > MAX_PDF_PAGES:
        raise PdfValidationError(
            "PDF has too many pages. Maximum is 100 pages."
        )
    if page_count < 1:
        raise PdfValidationError(
            "PDF has no pages. Upload a valid PDF file."
        )

    raw_text = ""
    try:
        for page in reader.pages:
            raw_text += page.extract_text() or ""
    except Exception as exc:
        raise PdfValidationError(
            "Could not read text from this PDF. "
            "It may be damaged or scanned without text."
        ) from exc

    cleaned = clean_extracted_text(raw_text)
    letter_count = sum(1 for ch in cleaned if ch.isalnum())
    if letter_count < MIN_READABLE_CHARS:
        raise PdfValidationError(
            "PDF text is not readable. Scanned or image-only PDFs "
            "are not accepted. Upload a PDF with selectable text."
        )

    return content, file_hash, cleaned
