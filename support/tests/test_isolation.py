"""Knowledge-base isolation tests between demo companies."""

from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.utils import timezone
from pypdf import PdfReader

from accounts.models import Company, UserProfile
from orders.models import Order, Product
from support.models import Conversation
from support.pdf_utils import clean_extracted_text
from support.rag import (
    chunk_text,
    company_collection_name,
    get_company_collection,
    search_knowledge_base,
)
from support.seed_kb import sync_seed_policy_documents
from support.tests.chroma_test_case import ChromaIsolatedTestCase


def _pdf_chunks_from_folder(folder: Path) -> list[str]:
    """Build the same style of chunks used by the indexer, from on-disk PDFs."""
    chunks: list[str] = []
    if not folder.is_dir():
        return chunks
    for pdf_path in sorted(folder.glob("*.pdf")):
        reader = PdfReader(str(pdf_path))
        raw_text = ""
        for page in reader.pages:
            raw_text += page.extract_text() or ""
        chunks.extend(
            chunk_text(clean_extracted_text(raw_text), chunk_size=500)
        )
    return chunks


def _search_for_conversation(conversation: Conversation, query: str) -> str:
    """
    Call the KB search tool using only the conversation's company.
    Mirrors how the agent tool resolves company_id from Conversation.
    """
    return search_knowledge_base(query, company_id=conversation.company_id)


class KnowledgeBaseIsolationTests(ChromaIsolatedTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.coolbreeze, _ = Company.objects.get_or_create(name="CoolBreeze AC")
        cls.frostpeak, _ = Company.objects.get_or_create(name="FrostPeak Cooling")

        cls.cool_customer = User.objects.create_user(
            username="kb_iso_cool_customer",
            password="test-pass",
            first_name="Cool",
        )
        cls.frost_customer = User.objects.create_user(
            username="kb_iso_frost_customer",
            password="test-pass",
            first_name="Frost",
        )
        UserProfile.objects.create(
            user=cls.cool_customer,
            company=cls.coolbreeze,
            role=UserProfile.ROLE_CUSTOMER,
        )
        UserProfile.objects.create(
            user=cls.frost_customer,
            company=cls.frostpeak,
            role=UserProfile.ROLE_CUSTOMER,
        )

        cool_product = Product.objects.create(
            company=cls.coolbreeze,
            name="CoolBreeze Test AC",
            description="Test product",
            price="1000.00",
            category="AC",
            in_stock=True,
        )
        frost_product = Product.objects.create(
            company=cls.frostpeak,
            name="FrostPeak Test AC",
            description="Test product",
            price="1000.00",
            category="AC",
            in_stock=True,
        )

        cool_order = Order.objects.create(
            company=cls.coolbreeze,
            user=cls.cool_customer,
            order_number="ISO-COOL-1",
            product=cool_product,
            product_name=cool_product.name,
            amount=cool_product.price,
            status="pending",
            created_at=timezone.now(),
        )
        frost_order = Order.objects.create(
            company=cls.frostpeak,
            user=cls.frost_customer,
            order_number="ISO-FROST-1",
            product=frost_product,
            product_name=frost_product.name,
            amount=frost_product.price,
            status="pending",
            created_at=timezone.now(),
        )

        cls.cool_conversation = Conversation.objects.create(
            company=cls.coolbreeze,
            user=cls.cool_customer,
            order=cool_order,
        )
        cls.frost_conversation = Conversation.objects.create(
            company=cls.frostpeak,
            user=cls.frost_customer,
            order=frost_order,
        )

        # Seed PDFs from isolated SEED_DOCUMENTS_DIR (temp in tests).
        docs_root = Path(settings.SEED_DOCUMENTS_DIR)
        cool_docs = docs_root / "company_1"
        frost_docs = docs_root / "company_2"
        assert cool_docs.is_dir(), f"Missing CoolBreeze docs at {cool_docs}"
        assert frost_docs.is_dir(), f"Missing FrostPeak docs at {frost_docs}"

        sync_seed_policy_documents(cls.coolbreeze, cool_docs)
        sync_seed_policy_documents(cls.frostpeak, frost_docs)

        cls.company_1_chunks = _pdf_chunks_from_folder(cool_docs)
        cls.company_2_chunks = _pdf_chunks_from_folder(frost_docs)

    def test_company_2_search_stays_in_company_2_collection(self):
        conversation = self.frost_conversation
        expected_collection = company_collection_name(conversation.company_id)

        self.assertEqual(expected_collection, f"company_{self.frostpeak.pk}")
        self.assertGreater(
            get_company_collection(conversation.company_id).count(),
            0,
        )

        result = _search_for_conversation(conversation, "refund policy")

        self.assertNotEqual(result, "nothing found")
        self.assertTrue(result.strip(), "Company 2 refund search returned empty text")
        self.assertIn("FrostPeak", result)

        # No returned text should match CoolBreeze (company_1) document chunks.
        for chunk in self.company_1_chunks:
            sample = chunk.strip()
            if len(sample) < 40:
                continue
            self.assertNotIn(
                sample,
                result,
                msg="Company 2 search leaked a company_1 document chunk",
            )
        self.assertNotIn("CoolBreeze AC", result)

    def test_company_1_search_stays_in_company_1_collection(self):
        conversation = self.cool_conversation
        expected_collection = company_collection_name(conversation.company_id)

        self.assertEqual(expected_collection, f"company_{self.coolbreeze.pk}")
        self.assertGreater(
            get_company_collection(conversation.company_id).count(),
            0,
        )

        result = _search_for_conversation(conversation, "refund policy")

        self.assertNotEqual(result, "nothing found")
        self.assertTrue(result.strip(), "Company 1 refund search returned empty text")
        self.assertIn("CoolBreeze", result)

        for chunk in self.company_2_chunks:
            sample = chunk.strip()
            if len(sample) < 40:
                continue
            self.assertNotIn(
                sample,
                result,
                msg="Company 1 search leaked a company_2 document chunk",
            )
        self.assertNotIn("FrostPeak Cooling", result)

    def test_unrelated_query_returns_nothing_found_for_both_companies(self):
        query = "best pasta recipe"
        cool_result = _search_for_conversation(self.cool_conversation, query)
        frost_result = _search_for_conversation(self.frost_conversation, query)

        self.assertEqual(cool_result, "nothing found")
        self.assertEqual(frost_result, "nothing found")
