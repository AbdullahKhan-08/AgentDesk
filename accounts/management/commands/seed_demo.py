from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Company, UserProfile


DEMO_PASSWORD = "DemoPass123!"


class Command(BaseCommand):
    help = "Create two demo companies with one admin and two customers each."

    @transaction.atomic
    def handle(self, *args, **options):
        created_accounts = []

        for index, company_name in enumerate(
            ("CoolBreeze AC", "FrostPeak Cooling"),
            start=1,
        ):
            company, _ = Company.objects.get_or_create(name=company_name)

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

        self.stdout.write(self.style.SUCCESS("Demo companies and accounts ready."))
        self.stdout.write("")
        self.stdout.write("Login credentials:")
        for company_name, role, username, password in created_accounts:
            self.stdout.write(
                f"  [{company_name}] {role}: {username} / {password}"
            )
