"""Base test case that isolates ChromaDB, MEDIA_ROOT, and seed documents."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings

from support.rag import reset_chroma_client


def _copy_seed_fixture_dirs(dest_root: Path) -> None:
    """
    Copy real company_1 / company_2 PDFs into a temp seed dir for tests.
    Never writes back to the real support/documents tree.
    """
    source_root = Path(settings.BASE_DIR) / "support" / "documents"
    for name in ("company_1", "company_2"):
        src = source_root / name
        dest = dest_root / name
        if not src.is_dir():
            continue
        dest.mkdir(parents=True, exist_ok=True)
        for pdf in src.glob("*.pdf"):
            target = dest / pdf.name
            if not target.exists():
                shutil.copy2(pdf, target)


class ChromaIsolatedTestCase(TestCase):
    """
    Every file-touching or Chroma-touching test should subclass this.

    Overrides CHROMA_PERSIST_DIR, MEDIA_ROOT, and SEED_DOCUMENTS_DIR with
    temporary folders so tests never write into the real media/ or
    support/documents/ trees.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls._chroma_tmpdir = tempfile.mkdtemp(prefix="agentdesk_chroma_")
        cls._media_tmpdir = tempfile.mkdtemp(prefix="agentdesk_media_")
        cls._seed_docs_tmpdir = tempfile.mkdtemp(prefix="agentdesk_seeddocs_")
        _copy_seed_fixture_dirs(Path(cls._seed_docs_tmpdir))
        cls._isolated_settings = override_settings(
            CHROMA_PERSIST_DIR=cls._chroma_tmpdir,
            MEDIA_ROOT=cls._media_tmpdir,
            SEED_DOCUMENTS_DIR=cls._seed_docs_tmpdir,
        )
        cls._isolated_settings.enable()
        reset_chroma_client()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            super().tearDownClass()
        finally:
            reset_chroma_client()
            cls._isolated_settings.disable()
            shutil.rmtree(cls._chroma_tmpdir, ignore_errors=True)
            shutil.rmtree(cls._media_tmpdir, ignore_errors=True)
            shutil.rmtree(cls._seed_docs_tmpdir, ignore_errors=True)

    def setUp(self) -> None:
        reset_chroma_client()
        super().setUp()
