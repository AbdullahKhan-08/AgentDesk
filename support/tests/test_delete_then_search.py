"""After deleting a policy document, KB search falls back to nothing found."""

from django.contrib.auth.models import User
from django.core.files.base import ContentFile

from accounts.models import Company, UserProfile
from support.models import PolicyDocument
from support.rag import index_policy_document_text, search_knowledge_base
from support.tests.chroma_test_case import ChromaIsolatedTestCase


UNIQUE_TEXT = (
    "ZebraQwerty DeleteThenSearch Policy. Unique phrase "
    "XYZZY-REFUND-WINDOW-99 for acceptance test twelve only."
)


class DeleteThenSearchFallbackTests(ChromaIsolatedTestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Delete Search Co")
        admin = User.objects.create_user(
            username="delete_search_admin",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=admin,
            company=self.company,
            role=UserProfile.ROLE_COMPANY_ADMIN,
        )
        self.doc = PolicyDocument(
            company=self.company,
            doc_type=PolicyDocument.DOC_TYPE_REFUND,
            title="Unique Refund",
            file_hash="delete_then_search_hash",
            chunk_count=0,
        )
        self.doc.file.save(
            "unique_refund.pdf",
            ContentFile(b"%PDF-1.4 unique"),
            save=False,
        )
        self.doc.save()
        count = index_policy_document_text(
            company_id=self.company.pk,
            policy_document_id=self.doc.pk,
            doc_type=self.doc.doc_type,
            cleaned_text=UNIQUE_TEXT,
        )
        self.doc.chunk_count = count
        self.doc.save(update_fields=["chunk_count"])

    def test_delete_then_query_returns_nothing_found(self):
        before = search_knowledge_base(
            "XYZZY-REFUND-WINDOW-99",
            company_id=self.company.pk,
        )
        self.assertNotEqual(before, "nothing found")
        self.assertIn("XYZZY-REFUND-WINDOW-99", before)

        self.doc.delete()

        after = search_knowledge_base(
            "XYZZY-REFUND-WINDOW-99",
            company_id=self.company.pk,
        )
        self.assertEqual(after, "nothing found")
