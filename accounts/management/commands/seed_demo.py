from datetime import timedelta
from pathlib import Path

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest
from support.models import Conversation
from support.seed_kb import sync_seed_policy_documents


DEMO_PASSWORD = "DemoPass123!"


class Command(BaseCommand):
    help = (
        "Create two demo companies with admins/customers, attach existing "
        "CoolBreeze data, seed FrostPeak sample data, and load per-company KB."
    )

    @transaction.atomic
    def handle(self, *args, **options):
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
            UserProfile.objects.update_or_create(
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
                UserProfile.objects.update_or_create(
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

        # Ensure every demo customer has 2 sample orders.
        for company in (coolbreeze, frostpeak):
            products = self._ensure_company_products(company)
            customers = User.objects.filter(
                userprofile__company=company,
                userprofile__role=UserProfile.ROLE_CUSTOMER,
            )
            for customer in customers:
                self._ensure_customer_orders(company, customer, products)

        # Delivered orders must have a delivered_date (never use order date).
        today = timezone.localdate()
        Order.objects.filter(
            status="delivered",
            delivered_date__isnull=True,
        ).update(delivered_date=today - timedelta(days=5))

        self._prepare_document_folders(coolbreeze, frostpeak)
        cool_dir = Path("support") / "documents" / f"company_{coolbreeze.pk}"
        frost_dir = Path("support") / "documents" / f"company_{frostpeak.pk}"
        cool_chunks = sync_seed_policy_documents(coolbreeze, cool_dir)
        frost_chunks = sync_seed_policy_documents(frostpeak, frost_dir)

        self.stdout.write(self.style.SUCCESS("Demo companies and accounts ready."))
        self.stdout.write(
            self.style.SUCCESS(
                f"CoolBreeze company_id={coolbreeze.pk}, "
                f"FrostPeak company_id={frostpeak.pk}"
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"KB indexed via PolicyDocument: CoolBreeze={cool_chunks} "
                f"chunks, FrostPeak={frost_chunks} chunks"
            )
        )
        self.stdout.write("")
        self.stdout.write("Login credentials:")
        for company_name, role, username, password in created_accounts:
            self.stdout.write(
                f"  [{company_name}] {role}: {username} / {password}"
            )

    def _ensure_company_products(self, company):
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
            product, _ = Product.objects.get_or_create(
                company=company,
                name=name,
                defaults={
                    "description": description,
                    "price": price,
                    "category": "AC",
                    "in_stock": True,
                },
            )
            products.append(product)

        # Keep address available for order creation via closure attribute.
        for product in products:
            product._seed_address = address
        return products

    def _ensure_customer_orders(self, company, customer, products):
        existing_count = Order.objects.filter(
            company=company,
            user=customer,
        ).count()
        needed = max(0, 2 - existing_count)
        if needed == 0:
            return

        statuses = ("pending", "delivered")
        for index in range(needed):
            product = products[index % len(products)]
            status = statuses[index % len(statuses)]
            carrier = "BlueDart" if status == "delivered" else ""
            tracking = (
                f"TRK-{company.pk}-{customer.pk}-{index + 1}"
                if status == "delivered"
                else ""
            )
            delivered_date = None
            if status == "delivered":
                delivered_date = timezone.localdate() - timedelta(days=5)
            Order.objects.create(
                company=company,
                user=customer,
                order_number=(
                    f"SEED-{company.pk}-{customer.pk}-{existing_count + index + 1}"
                ),
                product=product,
                product_name=product.name,
                amount=product.price,
                status=status,
                carrier=carrier,
                tracking_number=tracking,
                delivered_date=delivered_date,
                delivery=getattr(
                    product,
                    "_seed_address",
                    "Demo address",
                ),
                created_at=timezone.now(),
            )

    def _prepare_document_folders(self, coolbreeze, frostpeak):
        docs_root = Path("support") / "documents"
        cool_dir = docs_root / f"company_{coolbreeze.pk}"
        frost_dir = docs_root / f"company_{frostpeak.pk}"
        cool_dir.mkdir(parents=True, exist_ok=True)
        frost_dir.mkdir(parents=True, exist_ok=True)

        # Move shared PDFs into CoolBreeze folder if still at root.
        for pdf_name in (
            "refund_policy.pdf",
            "warranty_policy.pdf",
            "product_faq.pdf",
        ):
            src = docs_root / pdf_name
            dest = cool_dir / pdf_name
            if src.exists() and not dest.exists():
                src.replace(dest)

        # FrostPeak gets a clearly different refund policy PDF.
        frost_pdf = frost_dir / "refund_policy.pdf"
        if not frost_pdf.exists():
            self._write_frostpeak_refund_pdf(frost_pdf)

    def _write_frostpeak_refund_pdf(self, path: Path):
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        styles = getSampleStyleSheet()
        doc = SimpleDocTemplate(str(path), pagesize=A4)
        story = [
            Paragraph("FrostPeak Cooling", styles["Title"]),
            Paragraph("Refund Policy", styles["Heading1"]),
            Spacer(1, 12),
            Paragraph(
                "FrostPeak Cooling refund window is 14 days from delivery only.",
                styles["Normal"],
            ),
            Paragraph(
                "Pending orders may be cancelled for store credit only, not cash refund.",
                styles["Normal"],
            ),
            Paragraph(
                "Cancelled orders receive store credit within 5 business days.",
                styles["Normal"],
            ),
            Paragraph(
                "Non-delivery claims require a carrier investigation report before any refund.",
                styles["Normal"],
            ),
            Paragraph(
                "Approved cash refunds are not offered for promotional products.",
                styles["Normal"],
            ),
        ]
        doc.build(story)
        self.stdout.write(f"Wrote FrostPeak policy: {path}")
