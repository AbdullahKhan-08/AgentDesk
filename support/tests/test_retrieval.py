"""Retrieval quality tests for doc_type filtering."""

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product
from support.models import PolicyDocument
from support.rag import index_policy_document_text, search_knowledge_base
from support.tests.chroma_test_case import ChromaIsolatedTestCase


UPDATED_REFUND_TEXT = (
    "CoolBreeze Refund Policy (Updated) Refund requests for delivered "
    "products must be made within 21 days of delivery. Unused products in "
    "original packaging are eligible for a full refund of the product price. "
    "Installation charges are non-refundable."
)

FAQ_TEXT = (
    "CoolBreeze AC Product FAQ About CoolBreeze AC support CoolBreeze AC "
    "sells split ACs and accessories. Refunds FAQ Can I get a refund if my "
    "order is still pending? Yes, pending orders with no shipment for more "
    "than 7 days are eligible for a full refund under the Refund Policy. "
    "Warranty FAQ AC units have 1 year comprehensive warranty."
)


class RefundDocTypeRetrievalTests(ChromaIsolatedTestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Retrieval Test Co")
        customer = User.objects.create_user(
            username="kb_retrieval_customer",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=customer,
            company=self.company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        product = Product.objects.create(
            company=self.company,
            name="Retrieval Test AC",
            description="Test product",
            price="1000.00",
            category="AC",
            in_stock=True,
        )
        Order.objects.create(
            company=self.company,
            user=customer,
            order_number="RETRIEVAL-1",
            product=product,
            product_name=product.name,
            amount=product.price,
            status="delivered",
            created_at=timezone.now(),
        )

        faq_doc = PolicyDocument(
            company=self.company,
            doc_type=PolicyDocument.DOC_TYPE_FAQ,
            title="Product FAQ",
            file_hash="retrieval_faq_hash",
            chunk_count=0,
        )
        faq_doc.file.save("faq.pdf", ContentFile(b"%PDF-1.4 faq"), save=False)
        faq_doc.save()
        faq_count = index_policy_document_text(
            company_id=self.company.pk,
            policy_document_id=faq_doc.pk,
            doc_type=faq_doc.doc_type,
            cleaned_text=FAQ_TEXT,
        )
        faq_doc.chunk_count = faq_count
        faq_doc.save(update_fields=["chunk_count"])

        refund_doc = PolicyDocument(
            company=self.company,
            doc_type=PolicyDocument.DOC_TYPE_REFUND,
            title="Refund-Policy-CoolBreeze-Updated",
            file_hash="retrieval_refund_hash",
            chunk_count=0,
        )
        refund_doc.file.save(
            "refund_updated.pdf",
            ContentFile(b"%PDF-1.4 refund"),
            save=False,
        )
        refund_doc.save()
        refund_count = index_policy_document_text(
            company_id=self.company.pk,
            policy_document_id=refund_doc.pk,
            doc_type=refund_doc.doc_type,
            cleaned_text=UPDATED_REFUND_TEXT,
        )
        refund_doc.chunk_count = refund_count
        refund_doc.save(update_fields=["chunk_count"])

        self.refund_doc = refund_doc
        self.faq_doc = faq_doc

    def test_refund_doc_type_returns_refund_chunk_first(self):
        query = "refund request time limit after delivered order"
        result = search_knowledge_base(
            query,
            company_id=self.company.pk,
            doc_type="Refund",
        )

        self.assertNotEqual(result, "nothing found")
        first_chunk = result.split("\n\n")[0]
        self.assertIn("21 days", first_chunk)
        self.assertIn("Refund Policy (Updated)", first_chunk)
        self.assertNotIn("Product FAQ", first_chunk)
