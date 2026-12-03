import codecs
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from gui.ui.settings.store import Settings
from gui.windows.main import MainWindow


class ExternalFileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.settings = Settings(backend=QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat))
        self.settings.set("auto_save", False)
        self.settings.set("python_diagnostics", False)
        self.window = MainWindow("test", self.settings)
        self.window.show()
        self.app.processEvents()
        self.path = self.root / "file.py"
        self.path.write_bytes(b"value = 1\n")
        self.window.open_file(str(self.path))
        self.editor = self.window.tabs.currentWidget()

    def tearDown(self):
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.temporary.cleanup()

    def change_disk(self, data=b"external = 2\n"):
        self.path.write_bytes(data)
        self.window.external_files.poll(force=True)

    def test_change_is_noticed_without_replacing_buffer(self):
        self.change_disk()
        self.assertEqual(self.editor.text(), "value = 1\n")
        self.assertEqual(self.editor.external_change.kind, "changed")
        self.assertTrue(self.window.external_button.isVisible())
        self.assertIn("Changed on disk", self.window.tabs.tabToolTip(0))

    def test_reload_button_updates_clean_document_and_baseline(self):
        self.change_disk()
        self.window.external_button.click()
        self.assertEqual(self.editor.text(), "external = 2\n")
        self.assertEqual(self.editor.file.disk_data, b"external = 2\n")
        self.assertFalse(self.editor.document().isModified())
        self.assertIsNone(self.editor.external_change)
        self.assertFalse(self.window.external_button.isVisible())

    def test_reload_cancel_preserves_dirty_buffer_and_recovery(self):
        self.editor.insertPlainText("local ")
        self.change_disk()
        before = self.editor.text()
        with patch("gui.windows.main.QMessageBox.warning", return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(self.window.reload_editor(self.editor))
        self.assertEqual(self.editor.text(), before)
        self.assertTrue(self.editor.document().isModified())
        self.assertTrue(self.window.recovery.store.path.exists())
        self.assertEqual(self.path.read_bytes(), b"external = 2\n")

    def test_reload_confirmation_replaces_dirty_buffer_and_updates_format(self):
        self.editor.insertPlainText("local ")
        original = codecs.BOM_UTF16_BE + "if ready:\r\n  pass\r\n".encode("utf-16-be")
        self.change_disk(original)
        with patch("gui.windows.main.QMessageBox.warning", return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(self.window.reload_editor(self.editor))
        self.assertEqual(self.editor.file.encoding, "utf-16")
        self.assertEqual(self.editor.file.newline, "\r\n")
        self.assertEqual(self.editor.options["tab_size"], 2)
        self.assertFalse(self.editor.document().isModified())
        self.assertFalse(self.window.recovery.store.path.exists())
        self.assertTrue(self.window.save_editor(self.editor))
        self.assertEqual(self.path.read_bytes(), original)

    def test_deleted_file_and_failed_reload_keep_open_buffer(self):
        self.path.unlink()
        self.window.external_files.poll(force=True)
        self.assertEqual(self.editor.external_change.kind, "missing")
        with patch("gui.windows.main.QMessageBox.warning") as dialog:
            self.assertFalse(self.window.reload_editor(self.editor))
        dialog.assert_called_once()
        self.assertEqual(self.editor.text(), "value = 1\n")
        self.assertFalse(self.path.exists())
        self.path.write_bytes(b"value = 1\n")
        self.window.external_files.poll(force=True)
        self.assertIsNone(self.editor.external_change)

    def test_own_save_is_not_reported_as_external_change(self):
        self.editor.insertPlainText("# local\n")
        self.assertTrue(self.window.save_editor(self.editor))
        self.window.external_files.poll(force=True)
        self.assertIsNone(self.editor.external_change)

    def test_watcher_handles_atomic_replacement_and_subsequent_changes(self):
        replacement = self.root / "replacement.py"
        replacement.write_bytes(b"replacement = 1\n")
        replacement.replace(self.path)
        QTest.qWait(2200)
        self.assertEqual(self.editor.external_change.kind, "changed")
        self.assertIn(str(self.path.parent), self.window.external_files.watcher.directories())
        self.assertTrue(self.window.reload_editor(self.editor))
        self.path.write_bytes(b"replacement = 2\n")
        QTest.qWait(2200)
        self.assertEqual(self.editor.external_change.kind, "changed")

    def test_background_change_follows_selected_tab_and_save_as_target(self):
        self.window.new_file()
        self.change_disk()
        self.assertFalse(self.window.external_button.isVisible())
        self.window.tabs.setCurrentWidget(self.editor)
        self.assertTrue(self.window.external_button.isVisible())
        target = self.root / "new.py"
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            self.assertTrue(self.window.save_editor_as(self.editor))
        self.window.external_files.poll(force=True)
        self.assertIsNone(self.editor.external_change)
        self.assertNotIn(self.path, self.window.external_files.observations)
        self.assertIn(target, self.window.external_files.observations)

    def test_unreadable_or_binary_disk_version_does_not_destroy_buffer(self):
        self.change_disk(b"\0binary")
        with patch("gui.windows.main.QMessageBox.warning"):
            self.assertFalse(self.window.reload_editor(self.editor))
        self.assertEqual(self.editor.text(), "value = 1\n")
        with patch.object(Path, "read_bytes", side_effect=PermissionError("denied")):
            self.window.external_files.poll(force=True)
        self.assertEqual(self.editor.external_change.kind, "unreadable")
