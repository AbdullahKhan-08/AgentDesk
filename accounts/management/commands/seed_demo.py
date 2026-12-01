from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from support.models import Conversation
from support.seed_demo_assets import (
    write_coolbreeze_shipping_pdf,
    write_demo_csv_bundle,
    write_frostpeak_faq_pdf,
    write_frostpeak_refund_pdf,
    write_frostpeak_shipping_pdf,
)
from support.company_profile import refresh_company_profile_from_documents
from support.seed_kb import sync_seed_policy_documents


DEMO_PASSWORD = "DemoPass123!"
DEMO_DATA_ROOT = Path("support") / "demo_data"

# Only these customers receive seed orders/refunds.
DEMO_CUSTOMER_USERNAMES = (
    "customer_co1_1",
    "customer_co1_2",
    "customer_co2_1",
    "customer_co2_2",
)

# Fixed order numbers per demo customer (looked up by company + order_number).
DEMO_ORDER_SPECS = {
    "customer_co1_1": (
        ("SEED-CB-001", "pending"),
        ("SEED-CB-002", "delivered"),
    ),
    "customer_co1_2": (
        ("SEED-CB-003", "pending"),
        ("SEED-CB-004", "delivered"),
    ),
    "customer_co2_1": (
        ("SEED-FP-001", "pending"),
        ("SEED-FP-002", "delivered"),
    ),
    "customer_co2_2": (
        ("SEED-FP-003", "pending"),
        ("SEED-FP-004", "delivered"),
    ),
}


class Command(BaseCommand):
    help = (
        "Create CoolBreeze AC and FrostPeak Cooling demo companies with "
        "one admin and two customers each, sample PDFs, CSV files, and KB. "
        "Safe to run more than once (get_or_create / hash skip)."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        stats = {
            "users_created": 0,
            "users_skipped": 0,
            "products_created": 0,
            "products_skipped": 0,
            "orders_created": 0,
            "orders_skipped": 0,
            "refunds_created": 0,
            "refunds_skipped": 0,
            "policies_created": 0,
            "policies_skipped": 0,
        }
        created_accounts = []
        companies = {}

        for index, company_name in enumerate(
            ("CoolBreeze AC", "FrostPeak Cooling"),
            start=1,
        ):
            company, _ = Company.objects.get_or_create(name=company_name)
            companies[index] = company

            admin_username = f"admin_co{index}"
            admin_user, admin_created = User.objects.get_or_create(
                username=admin_username,
                defaults={
                    "first_name": f"Admin{index}",
                    "email": f"{admin_username}@example.com",
                },
            )
            if admin_created:
                admin_user.set_password(DEMO_PASSWORD)
                admin_user.save()
                stats["users_created"] += 1
            else:
                stats["users_skipped"] += 1
            UserProfile.objects.get_or_create(
                user=admin_user,
                defaults={
                    "company": company,
                    "role": UserProfile.ROLE_COMPANY_ADMIN,
                },
            )
            created_accounts.append(
                (company_name, "company_admin", admin_username, DEMO_PASSWORD)
            )

            for customer_no in (1, 2):
                username = f"customer_co{index}_{customer_no}"
                user, user_created = User.objects.get_or_create(
                    username=username,
                    defaults={
                        "first_name": f"Customer{customer_no}",
                        "last_name": f"Co{index}",
                        "email": f"{username}@example.com",
                    },
                )
                if user_created:
                    user.set_password(DEMO_PASSWORD)
                    user.save()
                    stats["users_created"] += 1
                else:
                    stats["users_skipped"] += 1
                UserProfile.objects.get_or_create(
                    user=user,
                    defaults={
                        "company": company,
                        "role": UserProfile.ROLE_CUSTOMER,
                    },
                )
                created_accounts.append(
                    (company_name, "customer", username, DEMO_PASSWORD)
                )

        coolbreeze = companies[1]
        frostpeak = companies[2]

        # Attach all existing CoolBreeze catalogue/order data to company 1.
        Product.objects.filter(company__isnull=True).update(company=coolbreeze)
        Order.objects.filter(company__isnull=True).update(company=coolbreeze)
        RefundRequest.objects.filter(company__isnull=True).update(
            company=coolbreeze
        )
        Conversation.objects.filter(company__isnull=True).update(
            company=coolbreeze
        )

        # Link existing customers who already have CoolBreeze orders.
        for user in User.objects.filter(
            orders__company=coolbreeze
        ).distinct():
            if user.is_superuser:
                continue
            UserProfile.objects.get_or_create(
                user=user,
                defaults={
                    "company": coolbreeze,
                    "role": UserProfile.ROLE_CUSTOMER,
                },
            )

        for company in (coolbreeze, frostpeak):
            products = self._ensure_company_products(company, stats)
            demo_customers = User.objects.filter(
                username__in=DEMO_CUSTOMER_USERNAMES,
                userprofile__company=company,
                userprofile__role=UserProfile.ROLE_CUSTOMER,
            )
            for customer in demo_customers:
                self._ensure_demo_customer_orders(
                    company,
                    customer,
                    products,
                    stats,
                )

        docs_root = Path(settings.SEED_DOCUMENTS_DIR)
        self._prepare_document_folders(coolbreeze, frostpeak, docs_root)
        self._write_demo_csv_files(coolbreeze, frostpeak)
        cool_dir = docs_root / f"company_{coolbreeze.pk}"
        frost_dir = docs_root / f"company_{frostpeak.pk}"
        self._mirror_docs_to_legacy_folders(coolbreeze, frostpeak, docs_root)

        cool_sync = sync_seed_policy_documents(coolbreeze, cool_dir)
        frost_sync = sync_seed_policy_documents(frostpeak, frost_dir)
        stats["policies_created"] += (
            cool_sync.created + frost_sync.created
        )
        stats["policies_skipped"] += (
            cool_sync.skipped + frost_sync.skipped
        )

        # Display / agent names from seed PDFs (respects profile_locked).
        for company in (coolbreeze, frostpeak):
            # Treat display_name equal to internal name as empty for extraction.
            if company.needs_display_name():
                company.display_name = ""
                company.save(update_fields=["display_name"])
            applied = refresh_company_profile_from_documents(company)
            company.refresh_from_db()
            self.stdout.write(
                f"Profile {company.name}: "
                f"shown_name={company.shown_name!r}, "
                f"shown_agent_name={company.shown_agent_name!r}"
                + (f" (updated {list(applied.keys())})" if applied else ""),
            )

        self.stdout.write(self.style.SUCCESS("Demo companies and accounts ready."))
        self.stdout.write(
            self.style.SUCCESS(
                f"CoolBreeze company_id={coolbreeze.pk}, "
                f"FrostPeak company_id={frostpeak.pk}"
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"KB indexed via PolicyDocument: CoolBreeze={cool_sync.chunks} "
                f"chunks, FrostPeak={frost_sync.chunks} chunks"
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Seed summary (created / skipped): "
                f"users {stats['users_created']}/{stats['users_skipped']}, "
                f"products {stats['products_created']}/{stats['products_skipped']}, "
                f"orders {stats['orders_created']}/{stats['orders_skipped']}, "
                f"refunds {stats['refunds_created']}/{stats['refunds_skipped']}, "
                f"policies {stats['policies_created']}/{stats['policies_skipped']}"
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Sample CSV files: {DEMO_DATA_ROOT / 'coolbreeze'} and "
                f"{DEMO_DATA_ROOT / 'frostpeak'}"
            )
        )
        self.stdout.write("")
        self.stdout.write("Login credentials:")
        for company_name, role, username, password in created_accounts:
            self.stdout.write(
                f"  [{company_name}] {role}: {username} / {password}"
            )

    def _ensure_company_products(self, company, stats):
        if company.name == "CoolBreeze AC":
            catalog = [
                (
                    "CoolBreeze 1.5 Ton Inverter Split AC",
                    "42999.00",
                    "Energy efficient split AC for medium rooms.",
                ),
                (
                    "CoolBreeze Voltage Stabilizer 5KVA",
                    "4999.00",
                    "Protects AC units from voltage swings.",
                ),
            ]
            address = "14, Jinnah Avenue, Blue Area, Islamabad"
        else:
            catalog = [
                (
                    "FrostPeak Mini Split 1 Ton",
                    "25999.00",
                    "Compact cooling unit for apartments.",
                ),
                (
                    "FrostPeak Smart Remote Kit",
                    "1999.00",
                    "Wi-Fi remote kit for FrostPeak units.",
                ),
            ]
            address = "12 Mall Road, Lahore"

        products = []
        for name, price, description in catalog:
            product, created = Product.objects.get_or_create(
                company=company,
                name=name,
                defaults={
                    "description": description,
                    "price": price,
                    "category": "AC",
                    "in_stock": True,
                },
            )
            if created:
                stats["products_created"] += 1
            else:
                stats["products_skipped"] += 1
            products.append(product)

        for product in products:
            product._seed_address = address
        return products

    def _ensure_demo_customer_orders(
        self,
        company,
        customer,
        products,
        stats,
    ):
        """
        Create fixed SEED-CB/SEED-FP orders for demo customers only.
        Lookup key is (company, order_number). Existing rows are never changed.
        """
        if customer.username not in DEMO_CUSTOMER_USERNAMES:
            return
        specs = DEMO_ORDER_SPECS.get(customer.username) or ()
        for index, (order_number, status) in enumerate(specs):
            product = products[index % len(products)]
            carrier = "BlueDart" if status == "delivered" else ""
            tracking = (
                f"TRK-{order_number}"
                if status == "delivered"
                else ""
            )
            delivered_date = None
            if status == "delivered":
                delivered_date = timezone.localdate() - timedelta(days=5)
            order, created = Order.objects.get_or_create(
                company=company,
                order_number=order_number,
                defaults={
                    "user": customer,
                    "product": product,
                    "product_name": product.name,
                    "amount": product.price,
                    "status": status,
                    "carrier": carrier,
                    "tracking_number": tracking,
                    "delivered_date": delivered_date,
                    "delivery": getattr(
                        product,
                        "_seed_address",
                        "Demo address",
                    ),
                    "created_at": timezone.now(),
                },
            )
            if created:
                stats["orders_created"] += 1
            else:
                stats["orders_skipped"] += 1
            self._ensure_seed_refund(order, customer, stats)

    def _ensure_seed_refund(self, order, customer, stats):
        """
        One Pending seed refund for pending demo orders.
        Lookup key is (company, order, customer). Never overwrite.
        """
        if customer.username not in DEMO_CUSTOMER_USERNAMES:
            return
        if (order.status or "").lower() != "pending":
            return
        existing = RefundRequest.objects.filter(
            company=order.company,
            order=order,
            user=customer,
        ).first()
        if existing is not None:
            stats["refunds_skipped"] += 1
            return
        RefundRequest.objects.create(
            company=order.company,
            order=order,
            user=customer,
            reason="Demo seed refund request.",
            status="pending",
            created_at=timezone.now(),
        )
        stats["refunds_created"] += 1

    def _prepare_document_folders(self, coolbreeze, frostpeak, docs_root: Path):
        cool_dir = docs_root / f"company_{coolbreeze.pk}"
        frost_dir = docs_root / f"company_{frostpeak.pk}"
        cool_dir.mkdir(parents=True, exist_ok=True)
        frost_dir.mkdir(parents=True, exist_ok=True)

        for pdf_name in (
            "refund_policy.pdf",
            "warranty_policy.pdf",
            "product_faq.pdf",
            "shipping_policy.pdf",
        ):
            src = docs_root / pdf_name
            dest = cool_dir / pdf_name
            if src.exists() and not dest.exists():
                src.replace(dest)

        cool_shipping = cool_dir / "shipping_policy.pdf"
        if not cool_shipping.exists():
            write_coolbreeze_shipping_pdf(cool_shipping)
            self.stdout.write(f"Wrote CoolBreeze shipping: {cool_shipping}")

        # Write FrostPeak PDFs only when missing so file hashes stay stable.
        frost_files = (
            (frost_dir / "refund_policy.pdf", write_frostpeak_refund_pdf),
            (frost_dir / "shipping_policy.pdf", write_frostpeak_shipping_pdf),
            (frost_dir / "product_faq.pdf", write_frostpeak_faq_pdf),
        )
        for path, writer in frost_files:
            if path.exists():
                continue
            writer(path)
            self.stdout.write(f"Wrote FrostPeak policy: {path}")

    def _mirror_docs_to_legacy_folders(
        self,
        coolbreeze,
        frostpeak,
        docs_root: Path,
    ):
        """Copy pk-based folders to company_1 / company_2 when ids differ."""
        mapping = (
            (coolbreeze, docs_root / "company_1"),
            (frostpeak, docs_root / "company_2"),
        )
        for company, legacy in mapping:
            source = docs_root / f"company_{company.pk}"
            if source.resolve() == legacy.resolve():
                continue
            legacy.mkdir(parents=True, exist_ok=True)
            for pdf in source.glob("*.pdf"):
                dest = legacy / pdf.name
                if dest.exists():
                    continue
                dest.write_bytes(pdf.read_bytes())

    def _write_demo_csv_files(self, coolbreeze, frostpeak):
        write_demo_csv_bundle(
            DEMO_DATA_ROOT / "coolbreeze",
            company_label="CoolBreeze AC",
            admin_hint="admin_co1",
            customer_username="customer_co1_1",
            products_rows=[
                "CoolBreeze 1.5 Ton Inverter Split AC,AC,42999.00,true,"
                "Energy efficient split AC for medium rooms.\n",
                "CoolBreeze Voltage Stabilizer 5KVA,Accessory,4999.00,yes,"
                "Protects AC units from voltage swings.\n",
            ],
            orders_rows=[
                "CB-CSV-1001,customer_co1_1,CoolBreeze 1.5 Ton Inverter "
                "Split AC,42999.00,Pending,2026-01-15,,,\n",
                "CB-CSV-1002,customer_co1_1,CoolBreeze Voltage Stabilizer "
                "5KVA,4999.00,Delivered,2026-01-16 14:30,TRK-CB-1,BlueDart,"
                "2026-01-20\n",
            ],
            refunds_rows=[
                "CB-CSV-1001,customer_co1_1,Changed my mind,Pending,\n",
            ],
        )
        write_demo_csv_bundle(
            DEMO_DATA_ROOT / "frostpeak",
            company_label="FrostPeak Cooling",
            admin_hint="admin_co2",
            customer_username="customer_co2_1",
            products_rows=[
                "FrostPeak Mini Split 1 Ton,AC,25999.00,true,"
                "Compact cooling unit for apartments.\n",
                "FrostPeak Smart Remote Kit,Accessory,1999.00,yes,"
                "Wi-Fi remote kit for FrostPeak units.\n",
            ],
            orders_rows=[
                "FP-CSV-2001,customer_co2_1,FrostPeak Mini Split 1 Ton,"
                "25999.00,Pending,2026-02-01,,,\n",
                "FP-CSV-2002,customer_co2_1,FrostPeak Smart Remote Kit,"
                "1999.00,Delivered,2026-02-02 11:00,TRK-FP-1,Trax,"
                "2026-02-05\n",
            ],
            refunds_rows=[
                "FP-CSV-2001,customer_co2_1,Want store credit,Pending,\n",
            ],
        )
        self.stdout.write(f"Wrote demo CSV bundles under {DEMO_DATA_ROOT}")
