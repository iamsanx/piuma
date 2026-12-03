import json
import os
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


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from gui.ui.settings.store import Settings
from gui.windows.main import MainWindow


class RecoveryWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.backend = QSettings(str(self.root / "preferences.ini"), QSettings.Format.IniFormat)
        self.settings = Settings(backend=self.backend)
        self.settings.set("auto_save", False)
        self.settings.set("python_diagnostics", False)
        self.settings.set("restore_session", False)
        self.windows = []
        self.window = self.make_window()
        self.window.sidebar.set_folder(self.root)

    def tearDown(self):
        for window in reversed(self.windows):
            with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
                window.close()
            window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.temporary.cleanup()

    def make_window(self):
        window = MainWindow("test", Settings(backend=self.backend))
        self.windows.append(window)
        window.show()
        self.app.processEvents()
        return window

    def edit_untitled(self, text="unsaved café 😀"):
        self.window.new_file()
        editor = self.window.tabs.currentWidget()
        editor.insertPlainText(text)
        self.window.recovery.checkpoint()
        return editor

    def interrupt(self):
        manager = self.window.recovery
        self.assertTrue(manager.checkpoint())
        manager.timer.stop()
        manager.lock.unlock()
        manager.lock = None
        return manager.store.path

    def reopen(self, answer=QMessageBox.StandardButton.Yes):
        with patch("gui.ui.state.recovery.QMessageBox.question", return_value=answer) as prompt:
            window = self.make_window()
        return window, prompt

    def test_periodic_capture_includes_edits_after_first_modification(self):
        editor = self.edit_untitled("first")
        editor.insertPlainText(" second")
        QTest.qWait(1700)
        snapshot = load_snapshot(self.window.recovery.store.path)
        self.assertEqual(snapshot.documents[0].text, "first second")

    def test_restore_untitled_without_session_restore_and_transfer_snapshot(self):
        editor = self.edit_untitled()
        cursor = editor.textCursor()
        cursor.setPosition(2)
        cursor.setPosition(5, cursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        source = self.interrupt()
        reopened, prompt = self.reopen()
        prompt.assert_called_once()
        restored = reopened.tabs.currentWidget()
        self.assertEqual(restored.text(), editor.text())
        self.assertIsNone(restored.file)
        self.assertTrue(restored.document().isModified())
        self.assertEqual(restored.textCursor().anchor(), 2)
        self.assertEqual(restored.textCursor().position(), 5)
        self.assertFalse(source.exists())
        self.assertTrue(reopened.recovery.store.path.exists())

    def test_running_instance_is_not_offered_for_recovery(self):
        self.edit_untitled()
        reopened, prompt = self.reopen()
        prompt.assert_not_called()
        self.assertEqual(reopened.tabs.count(), 0)
        self.assertTrue(self.window.recovery.store.path.exists())

    def test_later_keeps_snapshot_and_discard_removes_it(self):
        self.edit_untitled()
        source = self.interrupt()
        reopened, prompt = self.reopen(QMessageBox.StandardButton.Cancel)
        prompt.assert_called_once()
        self.assertTrue(source.exists())
        self.assertEqual(reopened.tabs.count(), 0)
        another, prompt = self.reopen(QMessageBox.StandardButton.No)
        prompt.assert_called_once()
        self.assertFalse(source.exists())
        self.assertEqual(another.tabs.count(), 0)

    def test_intentional_tab_discard_removes_snapshot(self):
        self.edit_untitled()
        source = self.window.recovery.store.path
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close_file()
        self.assertFalse(source.exists())

    def test_cancelled_close_keeps_recovery_active(self):
        self.edit_untitled()
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(self.window.close())
        self.assertTrue(self.window.recovery.store.path.exists())
        self.assertTrue(self.window.recovery.timer.isActive())

    def test_clean_close_removes_snapshot(self):
        self.edit_untitled()
        source = self.window.recovery.store.path
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.assertTrue(self.window.close())
        self.assertFalse(source.exists())

    def test_recovered_named_file_requires_manual_conflict_resolution(self):
        path = self.root / "file.py"
        path.write_bytes(b"original\r\n")
        self.window.open_file(str(path))
        editor = self.window.tabs.currentWidget()
        editor.selectAll()
        editor.insertPlainText("local change\n")
        self.interrupt()
        path.write_bytes(b"external change\r\n")
        self.settings.set("auto_save", True)
        reopened, _ = self.reopen()
        restored = reopened.tabs.currentWidget()
        self.assertEqual(restored.text(), "local change\n")
        self.assertEqual(restored.file.disk_data, b"original\r\n")
        QTest.qWait(1700)
        self.assertEqual(path.read_bytes(), b"external change\r\n")
        with patch("gui.windows.main.QMessageBox.warning", return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(reopened.save_editor(restored))
        self.assertTrue(restored.recovery_pending)
        with patch("gui.windows.main.QMessageBox.warning", return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(reopened.save_editor(restored))
        self.assertFalse(restored.recovery_pending)
        self.assertEqual(path.read_bytes(), b"local change\r\n")
        self.assertFalse(reopened.recovery.store.path.exists())

    def test_corrupted_snapshot_is_retained_and_reported(self):
        source = self.window.recovery.store.directory / "broken.json"
        source.write_text("not json")
        reopened, prompt = self.reopen()
        prompt.assert_not_called()
        self.assertTrue(source.exists())
        self.assertIn("Recovery unavailable", reopened.statusBar().currentMessage())

    def test_failed_transfer_keeps_original_recovery_copy(self):
        self.edit_untitled()
        source = self.interrupt()
        with patch("core.recovery.os.replace", side_effect=OSError("disk full")):
            reopened, _ = self.reopen()
        self.assertTrue(source.exists())
        self.assertEqual(reopened.tabs.currentWidget().text(), "unsaved café 😀")
