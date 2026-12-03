import codecs
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from core.search import SearchOptions
from core.workspace_search import (
    WorkspaceDocument,
    WorkspaceSearchRequest,
    search_workspace,
)


class WorkspaceSearchTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def search(self, query="cat", options=None, documents=(), cancel=None):
        return search_workspace(WorkspaceSearchRequest(self.root, query, options or SearchOptions(), documents), cancel)

    def test_multiple_files_match_lines_and_unicode_columns(self):
        (self.root / "one.py").write_text("# 😀 cat\nvalue='cat'\n", encoding="utf-8")
        (self.root / "two.txt").write_text("Cat scatter", encoding="utf-8")
        result = self.search(options=SearchOptions(whole_word=True))
        self.assertEqual(len(result.hits), 3)
        self.assertEqual([(hit.line, hit.column) for hit in result.hits[:2]], [(1, 4), (2, 7)])
        self.assertEqual(result.files_searched, 2)

    def test_unsaved_named_buffer_replaces_disk_and_deleted_file_is_searchable(self):
        path = self.root / "file.py"
        path.write_text("old")
        documents = (WorkspaceDocument(path, "cat in buffer"), WorkspaceDocument(self.root / "deleted.py", "cat too"))
        result = self.search(documents=documents)
        self.assertEqual(len(result.hits), 2)
        self.assertEqual(path.read_text(), "old")

    def test_bom_and_python_cookie_decoding_share_editor_rules(self):
        (self.root / "utf16.txt").write_bytes(codecs.BOM_UTF16_BE + "cat\r\n".encode("utf-16-be"))
        (self.root / "legacy.py").write_bytes("# coding: cp1252\ncat = 'café'\n".encode("cp1252"))
        result = self.search()
        self.assertEqual(len(result.hits), 2)
        self.assertTrue(all("\r" not in hit.source_text for hit in result.hits))

    def test_regex_errors_binary_and_environment_files(self):
        (self.root / "binary.bin").write_bytes(b"\0cat")
        environment = self.root / ".venv"
        environment.mkdir()
        (environment / "skip.py").write_text("cat")
        self.assertEqual(self.search().hits, ())
        self.assertEqual(self.search().skipped_files, 1)
        self.assertTrue(self.search("[", SearchOptions(regex=True)).error)

    def test_cancellation_and_result_limits_preserve_partial_results(self):
        (self.root / "file.txt").write_text("cat cat cat")
        cancel = threading.Event()
        cancel.set()
        self.assertTrue(self.search(cancel=cancel).cancelled)
        with patch("core.workspace_search.MAX_RESULTS", 2):
            result = self.search()
        self.assertTrue(result.truncated)
        self.assertEqual(len(result.hits), 2)

    def test_size_limits_skip_large_files_and_bound_total_scan(self):
        (self.root / "large.txt").write_text("cat" * 10)
        (self.root / "small.txt").write_text("cat")
        with patch("core.workspace_search.MAX_FILE_BYTES", 4):
            result = self.search()
        self.assertEqual(len(result.hits), 1)
        self.assertEqual(result.skipped_files, 1)
        with patch("core.workspace_search.MAX_TOTAL_BYTES", 4):
            self.assertTrue(self.search().truncated)

    @unittest.skipUnless(shutil.which("git"), "Git is unavailable")
    def test_gitignore_is_respected_but_explicit_open_buffer_is_included(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, capture_output=True)
        (self.root / ".gitignore").write_text("ignored.txt\n")
        ignored = self.root / "ignored.txt"
        ignored.write_text("cat")
        (self.root / "kept.txt").write_text("cat")
        result = self.search()
        self.assertEqual([hit.path.name for hit in result.hits], ["kept.txt"])
        result = self.search(documents=(WorkspaceDocument(ignored, "cat in editor"),))
        self.assertEqual({hit.path.name for hit in result.hits}, {"ignored.txt", "kept.txt"})

    def test_outside_buffer_and_missing_root_are_not_searched(self):
        result = self.search(documents=(WorkspaceDocument(self.root.parent / "outside.py", "cat"),))
        self.assertEqual(result.hits, ())
        result = search_workspace(WorkspaceSearchRequest(self.root / "absent", "cat"))
        self.assertTrue(result.error)


    def test_expensive_regex_is_reported_as_a_bounded_search_error(self):
        (self.root / "slow.txt").write_text("a" * 20000 + "!")
        with patch("core.search.SEARCH_TIMEOUT", 0.001):
            result = self.search("(a+)+$", SearchOptions(regex=True))
        self.assertIn("timed out", result.error)
        self.assertTrue(result.truncated)
