"""PolicyDocument delete cleans DB row, file, and Chroma chunks."""

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import Client
from django.urls import reverse

from accounts.models import Company, UserProfile
from support.models import PolicyDocument
from support.rag import get_company_collection, index_policy_document_text
from support.tests.chroma_test_case import ChromaIsolatedTestCase


SAMPLE_TEXT = (
    "CoolBreeze Delete Test Policy. Refund requests for delivered products "
    "must be made within 21 days of delivery. Unused products in original "
    "packaging are eligible for a full refund of the product price."
)


class PolicyDocumentDeleteCleanupTests(ChromaIsolatedTestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Delete Cleanup Co")
        self.admin_user = User.objects.create_user(
            username="policy_delete_admin",
            password="test-pass",
        )
        UserProfile.objects.create(
            user=self.admin_user,
            company=self.company,
            role=UserProfile.ROLE_COMPANY_ADMIN,
        )
        self.superuser = User.objects.create_superuser(
            username="policy_delete_super",
            email="super@example.com",
            password="test-pass",
        )
        self.doc = self._create_indexed_document()

    def _create_indexed_document(self) -> PolicyDocument:
        doc = PolicyDocument(
            company=self.company,
            doc_type=PolicyDocument.DOC_TYPE_REFUND,
            title="Delete Test Refund",
            file_hash=f"delete_hash_{PolicyDocument.objects.count()}",
            chunk_count=0,
        )
        doc.file.save(
            "delete_test.pdf",
            ContentFile(b"%PDF-1.4 delete-test"),
            save=False,
        )
        doc.save()
        chunk_count = index_policy_document_text(
            company_id=self.company.pk,
            policy_document_id=doc.pk,
            doc_type=doc.doc_type,
            cleaned_text=SAMPLE_TEXT,
        )
        doc.chunk_count = chunk_count
        doc.save(update_fields=["chunk_count"])
        return doc

    def _chunk_ids_for(self, document_id: int) -> list[str]:
        collection = get_company_collection(self.company.pk)
        matched = collection.get(
            where={"policy_document_id": int(document_id)},
        )
        return list(matched.get("ids") or [])

    def _assert_fully_removed(self, document_id: int, file_name: str) -> None:
        self.assertFalse(
            PolicyDocument.objects.filter(pk=document_id).exists(),
        )
        self.assertEqual(self._chunk_ids_for(document_id), [])
        self.assertFalse(default_storage.exists(file_name))

    def test_delete_through_company_admin_view(self):
        document_id = self.doc.pk
        file_name = self.doc.file.name
        self.assertTrue(self._chunk_ids_for(document_id))
        self.assertTrue(default_storage.exists(file_name))

        client = Client()
        client.force_login(self.admin_user)
        response = client.post(
            reverse("policy_document_delete", args=[document_id]),
        )
        self.assertEqual(response.status_code, 302)
        self._assert_fully_removed(document_id, file_name)

    def test_delete_through_django_admin(self):
        document_id = self.doc.pk
        file_name = self.doc.file.name
        self.assertTrue(self._chunk_ids_for(document_id))

        client = Client()
        client.force_login(self.superuser)
        response = client.post(
            reverse(
                "admin:support_policydocument_delete",
                args=[document_id],
            ),
            {"post": "yes"},
        )
        self.assertEqual(response.status_code, 302)
        self._assert_fully_removed(document_id, file_name)

    def test_delete_through_orm(self):
        document_id = self.doc.pk
        file_name = self.doc.file.name
        self.assertTrue(self._chunk_ids_for(document_id))

        self.doc.delete()
        self._assert_fully_removed(document_id, file_name)
