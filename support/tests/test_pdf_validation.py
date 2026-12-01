"""PDF upload validation: fake .pdf and scanned/image-only PDFs."""

import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from reportlab.pdfgen import canvas

from support.pdf_utils import PdfValidationError, validate_and_extract_pdf


def _text_pdf_bytes() -> bytes:
    """Build a PDF with enough selectable text to pass MIN_READABLE_CHARS."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    body = (
        "CoolBreeze readable policy text for acceptance testing. "
        "Refund requests must include enough letters so extraction passes "
        "the minimum readable character check used by upload validation."
    )
    doc.build([Paragraph(body, styles["Normal"])])
    return buffer.getvalue()


def _empty_page_pdf_bytes() -> bytes:
    """Valid PDF structure with no extractable text (scanned stand-in)."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


class PdfValidationAcceptanceTests(TestCase):
    def test_text_file_renamed_pdf_is_rejected(self):
        uploaded = SimpleUploadedFile(
            "fake.pdf",
            b"This is plain text pretending to be a PDF.",
            content_type="application/pdf",
        )
        with self.assertRaises(PdfValidationError) as ctx:
            validate_and_extract_pdf(uploaded)
        self.assertIn("not a real pdf", str(ctx.exception).lower())

    def test_scanned_or_empty_text_pdf_is_rejected(self):
        uploaded = SimpleUploadedFile(
            "scanned.pdf",
            _empty_page_pdf_bytes(),
            content_type="application/pdf",
        )
        with self.assertRaises(PdfValidationError) as ctx:
            validate_and_extract_pdf(uploaded)
        message = str(ctx.exception).lower()
        self.assertTrue(
            "not readable" in message or "scanned" in message,
            msg=message,
        )

    def test_readable_pdf_is_accepted(self):
        uploaded = SimpleUploadedFile(
            "ok.pdf",
            _text_pdf_bytes(),
            content_type="application/pdf",
        )
        content, file_hash, cleaned = validate_and_extract_pdf(uploaded)
        self.assertTrue(content.startswith(b"%PDF"))
        self.assertTrue(file_hash)
        self.assertGreater(len(cleaned), 10)
