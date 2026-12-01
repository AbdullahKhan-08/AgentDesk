"""Refresh company display_name / agent_name from policy documents."""

from django.core.management.base import BaseCommand, CommandError

from accounts.models import Company
from support.company_profile import refresh_company_profile_from_documents


class Command(BaseCommand):
    help = (
        "Fill empty company display_name / agent_name from uploaded "
        "policy documents. Skips profile_locked companies."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--company",
            type=int,
            required=True,
            help="Company primary key",
        )

    def handle(self, *args, **options):
        company_id = options["company"]
        try:
            company = Company.objects.get(pk=company_id)
        except Company.DoesNotExist as exc:
            raise CommandError(f"Company {company_id} not found.") from exc

        if company.profile_locked:
            self.stdout.write(
                self.style.WARNING(
                    f"Company {company_id} is profile_locked; no changes.",
                ),
            )
            return

        applied = refresh_company_profile_from_documents(company)
        company.refresh_from_db()
        if applied:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Updated {', '.join(applied.keys())}. "
                    f"shown_name={company.shown_name!r} "
                    f"shown_agent_name={company.shown_agent_name!r}"
                ),
            )
        else:
            self.stdout.write(
                self.style.WARNING(
                    "No empty fields were filled "
                    f"(shown_name={company.shown_name!r}, "
                    f"shown_agent_name={company.shown_agent_name!r})."
                ),
            )
