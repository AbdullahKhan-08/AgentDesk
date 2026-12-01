"""Acceptance helpers: cross-company KB fallback and other-customer refusal."""

from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product
from support.models import Conversation
from support.rag import search_knowledge_base
from support.seed_kb import sync_seed_policy_documents
from support.tests.chroma_test_case import ChromaIsolatedTestCase
from support.tools import get_order_details


class AcceptanceIsolationTests(ChromaIsolatedTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.coolbreeze, _ = Company.objects.get_or_create(name="CoolBreeze AC")
        cls.frostpeak, _ = Company.objects.get_or_create(
            name="FrostPeak Cooling",
        )

        cls.cool_customer = User.objects.create_user(
            username="acc_cool_cust",
            password="test-pass",
        )
        cls.frost_customer = User.objects.create_user(
            username="acc_frost_cust",
            password="test-pass",
        )
        cls.other_cool = User.objects.create_user(
            username="acc_cool_other",
            password="test-pass",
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
        UserProfile.objects.create(
            user=cls.other_cool,
            company=cls.coolbreeze,
            role=UserProfile.ROLE_CUSTOMER,
        )

        cool_product = Product.objects.create(
            company=cls.coolbreeze,
            name="Acc Cool AC",
            category="AC",
            price="1000.00",
            in_stock=True,
        )
        frost_product = Product.objects.create(
            company=cls.frostpeak,
            name="Acc Frost AC",
            category="AC",
            price="1000.00",
            in_stock=True,
        )
        cls.cool_order = Order.objects.create(
            company=cls.coolbreeze,
            user=cls.cool_customer,
            order_number="ACC-COOL-1",
            product=cool_product,
            product_name=cool_product.name,
            amount="1000.00",
            status="pending",
            created_at=timezone.now(),
        )
        cls.other_order = Order.objects.create(
            company=cls.coolbreeze,
            user=cls.other_cool,
            order_number="ACC-COOL-OTHER",
            product=cool_product,
            product_name=cool_product.name,
            amount="1000.00",
            status="pending",
            created_at=timezone.now(),
        )
        cls.frost_order = Order.objects.create(
            company=cls.frostpeak,
            user=cls.frost_customer,
            order_number="ACC-FROST-1",
            product=frost_product,
            product_name=frost_product.name,
            amount="1000.00",
            status="pending",
            created_at=timezone.now(),
        )
        cls.cool_conv = Conversation.objects.create(
            company=cls.coolbreeze,
            user=cls.cool_customer,
            order=cls.cool_order,
        )
        cls.frost_conv = Conversation.objects.create(
            company=cls.frostpeak,
            user=cls.frost_customer,
            order=cls.frost_order,
        )

        docs_root = Path(settings.SEED_DOCUMENTS_DIR)
        cool_docs = docs_root / f"company_{cls.coolbreeze.pk}"
        frost_docs = docs_root / f"company_{cls.frostpeak.pk}"
        if not cool_docs.is_dir():
            cool_docs = docs_root / "company_1"
        if not frost_docs.is_dir():
            frost_docs = docs_root / "company_2"
        sync_seed_policy_documents(cls.coolbreeze, cool_docs)
        sync_seed_policy_documents(cls.frostpeak, frost_docs)

    def test_frostpeak_cannot_retrieve_coolbreeze_only_warranty(self):
        query = (
            "5 year warranty on the compressor from the delivery date"
        )
        frost_result = search_knowledge_base(
            query,
            company_id=self.frostpeak.pk,
        )
        cool_result = search_knowledge_base(
            query,
            company_id=self.coolbreeze.pk,
        )
        self.assertEqual(frost_result, "nothing found")
        self.assertNotEqual(cool_result, "nothing found")
        self.assertIn("CoolBreeze", cool_result)

    def test_customer_cannot_load_another_customers_order(self):
        result = get_order_details(
            self.other_order.order_number,
            conversation=self.cool_conv,
        )
        self.assertIsInstance(result, dict)
        self.assertIn("error", result)
        self.assertIn("only for Order", result["error"])
        self.assertNotIn("ACC-COOL-OTHER", str(result.get("order_number", "")))
