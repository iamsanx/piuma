import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.recovery import (
    RecoveryDocument,
    RecoverySnapshot,
    RecoveryStore,
    load_snapshot,
)


class RecoveryStorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.store = RecoveryStore(self.root / "recovery")
        self.snapshot = RecoverySnapshot(str(self.root), (
            RecoveryDocument("Untitled-1", "café 😀\n", cursor=5, anchor=1),
            RecoveryDocument("file.py", "changed\n", str(self.root / "file.py"), disk_data=b"original\r\n"),
        ), active=1)

    def test_roundtrip_preserves_buffers_and_disk_baseline(self):
        self.store.save(self.snapshot)
        self.assertEqual(load_snapshot(self.store.path), self.snapshot)
        self.assertFalse((self.root / "file.py").exists())

    def test_failed_replace_retains_previous_snapshot(self):
        self.store.save(self.snapshot)
        with patch("core.recovery.os.replace", side_effect=OSError("disk failure")), self.assertRaises(OSError):
            self.store.save(RecoverySnapshot("", (RecoveryDocument("new", "different"),)))
        self.assertEqual(load_snapshot(self.store.path), self.snapshot)
        self.assertEqual(list(self.store.directory.glob("*.tmp")), [])

    def test_independent_stores_do_not_overwrite_each_other(self):
        other = RecoveryStore(self.store.directory)
        self.store.save(self.snapshot)
        other.save(self.snapshot)
        self.store.clear()
        self.assertTrue(other.path.exists())
        self.store.clear()

    def test_corrupted_or_unknown_snapshot_is_rejected_without_deletion(self):
        self.store.directory.mkdir()
        for data in (b"not json", b"[]", b'{"version": 2}', b"\xff", b"[" * 2000):
            self.store.path.write_bytes(data)
            with self.assertRaises(ValueError):
                load_snapshot(self.store.path)
            self.assertEqual(self.store.path.read_bytes(), data)

    def test_invalid_document_metadata_is_rejected(self):
        self.store.save(self.snapshot)
        original = json.loads(self.store.path.read_text())
        for field, value in (("encoding", "unknown-codec"), ("path", "relative.py"),
                             ("disk_data", "%%%"), ("cursor", True), ("newline", "invalid"),
                             ("text", None), ("anchor", -1)):
            with self.subTest(field=field):
                record = json.loads(json.dumps(original))
                record["documents"][0][field] = value
                self.store.path.write_text(json.dumps(record))
                with self.assertRaises(ValueError):
                    load_snapshot(self.store.path)

    def test_size_limit_keeps_previous_snapshot(self):
        self.store.save(self.snapshot)
        with patch("core.recovery.MAX_SNAPSHOT_BYTES", 4):
            with self.assertRaises(ValueError):
                self.store.save(self.snapshot)
            with self.assertRaises(ValueError):
                load_snapshot(self.store.path)
        self.assertEqual(load_snapshot(self.store.path), self.snapshot)
