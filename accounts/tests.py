"""Account and seed_demo tests."""

from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from support.models import PolicyDocument
from support.rag import get_company_collection
from support.tests.chroma_test_case import ChromaIsolatedTestCase


DEMO_CUSTOMERS = (
    "customer_co1_1",
    "customer_co1_2",
    "customer_co2_1",
    "customer_co2_2",
)


class SeedDemoIdempotentTests(ChromaIsolatedTestCase):
    def test_seed_demo_twice_keeps_counts(self):
        call_command("seed_demo")

        coolbreeze = Company.objects.get(name="CoolBreeze AC")
        frostpeak = Company.objects.get(name="FrostPeak Cooling")

        policy_count = PolicyDocument.objects.count()
        order_count = Order.objects.count()
        cool_chunks = get_company_collection(coolbreeze.pk).count()
        frost_chunks = get_company_collection(frostpeak.pk).count()

        self.assertGreater(policy_count, 0)
        self.assertGreater(order_count, 0)
        self.assertGreater(cool_chunks, 0)
        self.assertGreater(frost_chunks, 0)

        docs_root = Path(settings.SEED_DOCUMENTS_DIR)
        self.assertTrue(
            (docs_root / f"company_{coolbreeze.pk}").is_dir()
            or (docs_root / "company_1").is_dir(),
        )
        self.assertTrue(
            (docs_root / f"company_{frostpeak.pk}").is_dir()
            or (docs_root / "company_2").is_dir(),
        )

        call_command("seed_demo")

        self.assertEqual(PolicyDocument.objects.count(), policy_count)
        self.assertEqual(Order.objects.count(), order_count)
        self.assertEqual(
            get_company_collection(coolbreeze.pk).count(),
            cool_chunks,
        )
        self.assertEqual(
            get_company_collection(frostpeak.pk).count(),
            frost_chunks,
        )

    def test_seed_demo_with_old_style_orders_stays_idempotent(self):
        """
        Pre-existing ORD-* rows for demo customers must not block fixed
        SEED-* creation, and a second seed_demo must add no new rows.
        """
        coolbreeze, _ = Company.objects.get_or_create(name="CoolBreeze AC")
        frostpeak, _ = Company.objects.get_or_create(name="FrostPeak Cooling")

        product_cb = Product.objects.create(
            company=coolbreeze,
            name="Pre Seed Cool AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )
        product_fp = Product.objects.create(
            company=frostpeak,
            name="Pre Seed Frost AC",
            category="AC",
            price="100.00",
            in_stock=True,
        )

        for username, company, product, order_number in (
            ("customer_co1_1", coolbreeze, product_cb, "ORD-17"),
            ("customer_co1_2", coolbreeze, product_cb, "ORD-19"),
            ("customer_co2_1", frostpeak, product_fp, "ORD-21"),
            ("customer_co2_2", frostpeak, product_fp, "ORD-23"),
        ):
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": f"{username}@example.com"},
            )
            if created:
                user.set_password("test-pass")
                user.save()
            UserProfile.objects.get_or_create(
                user=user,
                defaults={
                    "company": company,
                    "role": UserProfile.ROLE_CUSTOMER,
                },
            )
            Order.objects.get_or_create(
                company=company,
                order_number=order_number,
                defaults={
                    "user": user,
                    "product": product,
                    "product_name": product.name,
                    "amount": product.price,
                    "status": "pending",
                    "created_at": timezone.now(),
                },
            )

        before_old = Order.objects.filter(
            order_number__in=["ORD-17", "ORD-19", "ORD-21", "ORD-23"],
        ).count()
        self.assertEqual(before_old, 4)

        call_command("seed_demo")
        after_first = Order.objects.count()
        refunds_first = RefundRequest.objects.count()
        seed_numbers = set(
            Order.objects.filter(
                order_number__startswith="SEED-",
            ).values_list("order_number", flat=True),
        )
        self.assertTrue(
            {"SEED-CB-001", "SEED-CB-002", "SEED-CB-003", "SEED-CB-004"}.issubset(
                seed_numbers,
            ),
        )
        self.assertTrue(
            {"SEED-FP-001", "SEED-FP-002", "SEED-FP-003", "SEED-FP-004"}.issubset(
                seed_numbers,
            ),
        )
        self.assertEqual(
            Order.objects.filter(
                order_number__in=["ORD-17", "ORD-19", "ORD-21", "ORD-23"],
            ).count(),
            4,
        )

        call_command("seed_demo")
        self.assertEqual(Order.objects.count(), after_first)
        self.assertEqual(RefundRequest.objects.count(), refunds_first)

    def test_seed_demo_never_creates_orders_for_other_customers(self):
        coolbreeze, _ = Company.objects.get_or_create(name="CoolBreeze AC")
        other = User.objects.create_user(
            username="cool_ali",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=other,
            company=coolbreeze,
            role=UserProfile.ROLE_CUSTOMER,
        )
        Product.objects.create(
            company=coolbreeze,
            name="Other Customer AC",
            category="AC",
            price="50.00",
            in_stock=True,
        )
        Order.objects.create(
            company=coolbreeze,
            user=other,
            order_number="ORD-5001",
            product_name="Other Customer AC",
            amount="50.00",
            status="pending",
            created_at=timezone.now(),
        )

        call_command("seed_demo")

        self.assertEqual(
            Order.objects.filter(user=other).exclude(
                order_number="ORD-5001",
            ).count(),
            0,
        )
        self.assertEqual(
            RefundRequest.objects.filter(user=other).count(),
            0,
        )
        self.assertFalse(
            Order.objects.filter(
                user=other,
                order_number__startswith="SEED-",
            ).exists(),
        )
        for username in DEMO_CUSTOMERS:
            self.assertTrue(
                Order.objects.filter(
                    user__username=username,
                    order_number__startswith="SEED-",
                ).exists(),
                msg=f"Missing SEED orders for {username}",
            )
