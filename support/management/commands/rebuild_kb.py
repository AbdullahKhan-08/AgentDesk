from django.core.management.base import BaseCommand, CommandError

from accounts.models import Company
from support.rag import rebuild_company_kb


class Command(BaseCommand):
    help = "Re-index a company's knowledge base from its saved policy PDFs."

    def add_arguments(self, parser):
        parser.add_argument(
            "--company",
            type=int,
            required=True,
            help="Company ID whose KB should be rebuilt.",
        )

    def handle(self, *args, **options):
        company_id = options["company"]
        if not Company.objects.filter(pk=company_id).exists():
            raise CommandError(f"Company with id={company_id} does not exist.")

        total = rebuild_company_kb(company_id)
        self.stdout.write(
            self.style.SUCCESS(
                f"Rebuilt knowledge base for company {company_id}: "
                f"{total} chunks."
            )
        )
