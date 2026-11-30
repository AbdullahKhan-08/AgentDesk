"""Base test case that isolates ChromaDB in a temporary directory."""

from __future__ import annotations

import shutil
import tempfile

from django.test import TestCase, override_settings

from support.rag import reset_chroma_client


class ChromaIsolatedTestCase(TestCase):
    """
    Every Chroma-touching test must subclass this.

    Overrides CHROMA_PERSIST_DIR with a temp folder and resets the cached
    chromadb client so collections never write into the real chroma_db.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls._chroma_tmpdir = tempfile.mkdtemp(prefix="agentdesk_chroma_")
        cls._chroma_settings = override_settings(
            CHROMA_PERSIST_DIR=cls._chroma_tmpdir,
        )
        cls._chroma_settings.enable()
        reset_chroma_client()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            super().tearDownClass()
        finally:
            reset_chroma_client()
            cls._chroma_settings.disable()
            shutil.rmtree(cls._chroma_tmpdir, ignore_errors=True)

    def setUp(self) -> None:
        # Ensure this process still points at the temp dir after any reset.
        reset_chroma_client()
        super().setUp()
