import codecs
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtGui import QTextCursor, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from gui.ui.settings.store import Settings
from gui.ui.state.session import SESSION_KEY, load_session
from gui.windows.main import MainWindow


class DocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.backend = QSettings(str(self.root / "preferences.ini"), QSettings.Format.IniFormat)
        settings = Settings(backend=self.backend)
        settings.set("auto_save", False)
        settings.set("python_diagnostics", False)
        self.windows = []
        self.window = self.make_window(settings)
        self.window.sidebar.set_folder(self.root)

    def tearDown(self):
        for window in reversed(self.windows):
            with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
                window.close()
            window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.directory.cleanup()

    def make_window(self, settings=None):
        window = MainWindow("test", settings or Settings(backend=self.backend))
        window.resize(900, 600)
        window.show()
        self.app.processEvents()
        self.windows.append(window)
        return window

    def open_editor(self, name="file.py", text="value = 1\n"):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        self.window.open_file(str(path))
        return self.window.tabs.currentWidget()

    def change_text(self, editor, text):
        editor.selectAll()
        editor.insertPlainText(text)

    def test_close_save_writes_and_closes(self):
        editor = self.open_editor()
        self.change_text(editor, "value = 2\n")
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Save):
            self.window.close_file()
        self.assertEqual(self.window.tabs.count(), 0)
        self.assertEqual((self.root / "file.py").read_text(), "value = 2\n")

    def test_close_discard_keeps_disk_contents(self):
        editor = self.open_editor()
        self.change_text(editor, "value = 2\n")
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close_file()
        self.assertEqual(self.window.tabs.count(), 0)
        self.assertEqual((self.root / "file.py").read_text(), "value = 1\n")

    def test_close_cancel_preserves_buffer(self):
        editor = self.open_editor()
        self.change_text(editor, "value = 2\n")
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Cancel):
            self.window.close_file()
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertEqual(editor.text(), "value = 2\n")
        self.assertTrue(editor.document().isModified())

    def test_untitled_save_cancel_keeps_tab(self):
        self.window.new_file()
        editor = self.window.tabs.currentWidget()
        editor.insertPlainText("work in progress")
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Save), patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=("", "")):
            self.window.close_file()
        self.assertIs(self.window.tabs.currentWidget(), editor)
        self.assertTrue(editor.document().isModified())
        self.assertIsNone(editor.file)

    def test_untitled_save_on_close_creates_file(self):
        self.window.new_file()
        self.window.tabs.currentWidget().insertPlainText("new document")
        target = self.root / "new.txt"
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Save), patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            self.window.close_file()
        self.assertEqual(target.read_text(), "new document")
        self.assertEqual(self.window.tabs.count(), 0)

    def test_failed_save_keeps_tab_open(self):
        editor = self.open_editor()
        self.change_text(editor, "new content")
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Save), patch("gui.windows.main.QSaveFile") as output, patch.object(self.window, "save_error"):
            output.return_value.open.return_value = False
            self.window.close_file()
        self.assertIs(self.window.tabs.currentWidget(), editor)
        self.assertTrue(editor.document().isModified())
        self.assertEqual(editor.file.path.read_text(), "value = 1\n")

    def test_background_tab_saves_its_own_document(self):
        first = self.open_editor("first.py")
        self.change_text(first, "first = 2\n")
        second = self.open_editor("second.py", "second = 1\n")
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Save):
            self.window.tabs.close_tab(0)
        self.assertEqual((self.root / "first.py").read_text(), "first = 2\n")
        self.assertIs(self.window.tabs.currentWidget(), second)

    def test_cancel_window_close_leaves_all_buffers_and_session_intact(self):
        first = self.open_editor("first.py")
        self.change_text(first, "first changed")
        second = self.open_editor("second.py")
        self.change_text(second, "second changed")
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", side_effect=[QMessageBox.StandardButton.Discard, QMessageBox.StandardButton.Cancel]):
            self.assertFalse(self.window.close())
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertEqual(first.text(), "first changed")
        self.assertEqual(second.text(), "second changed")
        self.assertFalse(self.backend.contains(SESSION_KEY))

    def test_save_on_close_external_conflict_can_be_cancelled(self):
        editor = self.open_editor()
        self.change_text(editor, "local change")
        editor.file.path.write_text("external change")
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", side_effect=[QMessageBox.StandardButton.Save, QMessageBox.StandardButton.Cancel]):
            self.window.close_file()
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertEqual(editor.text(), "local change")
        self.assertEqual(editor.file.path.read_text(), "external change")

    def test_save_as_updates_path_icon_highlighter_and_diagnostics(self):
        editor = self.open_editor("notes.txt", "print(value)\n")
        old = editor.file.path
        old_icon = self.window.tabs.tabIcon(0).cacheKey()
        target = self.root / "program.py"
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            self.assertTrue(self.window.save_editor_as(editor))
        self.assertEqual(editor.file.path, target)
        self.assertEqual(editor.name, "program.py")
        self.assertEqual(self.window.tabs.tabText(0), "program.py")
        self.assertNotEqual(self.window.tabs.tabIcon(0).cacheKey(), old_icon)
        self.assertEqual(editor.highlighter._path, target)
        self.assertEqual(editor.diagnostics.path, target)
        self.assertEqual(editor.document().metaInformation(QTextDocument.MetaInformation.DocumentUrl), str(target))
        self.assertFalse(editor.document().isModified())
        self.assertEqual(old.read_text(), target.read_text())

    def test_save_as_cancel_keeps_identity_and_modifications(self):
        editor = self.open_editor()
        old = editor.file
        self.change_text(editor, "unsaved")
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=("", "")):
            self.assertFalse(self.window.save_editor_as(editor))
        self.assertIs(editor.file, old)
        self.assertEqual(editor.text(), "unsaved")
        self.assertTrue(editor.document().isModified())

    def test_save_as_rejects_another_open_file(self):
        first = self.open_editor("first.py", "first = 1")
        second = self.open_editor("second.py", "second = 1")
        self.change_text(second, "second = 2")
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(first.file.path), "")), patch.object(self.window, "save_error") as error:
            self.assertFalse(self.window.save_editor_as(second))
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertEqual(first.file.path.read_text(), "first = 1")
        self.assertEqual(second.file.path.name, "second.py")
        self.assertTrue(second.document().isModified())
        error.assert_called_once()

    def test_save_as_to_same_file_is_allowed(self):
        editor = self.open_editor()
        self.change_text(editor, "changed = 1\n")
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(editor.file.path), "")):
            self.assertTrue(self.window.save_editor_as(editor))
        self.assertEqual(editor.file.path.read_text(), "changed = 1\n")

    def test_save_as_preserves_bom_and_line_endings(self):
        path = self.root / "unicode.txt"
        original = codecs.BOM_UTF16_BE + "café\r\n".encode("utf-16-be")
        path.write_bytes(original)
        self.window.open_file(str(path))
        editor = self.window.tabs.currentWidget()
        target = self.root / "copy.txt"
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            self.assertTrue(self.window.save_editor_as(editor))
        self.assertEqual(target.read_bytes(), original)

    def test_mixed_line_endings_survive_save_as(self):
        path = self.root / "mixed.txt"
        for name, original in (
            ("utf8", b"first\r\nsecond\nthird\rfourth\n"),
            ("utf16", codecs.BOM_UTF16_BE + "first\r\nsecond\nthird\r".encode("utf-16-be")),
        ):
            with self.subTest(encoding=name):
                path = self.root / f"mixed-{name}.txt"
                path.write_bytes(original)
                self.window.open_file(str(path))
                target = self.root / f"mixed-copy-{name}.txt"
                editor = self.window.tabs.currentWidget()
                with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                    self.assertTrue(self.window.save_editor_as(editor))
                self.assertEqual(target.read_bytes(), original)

    def test_mixed_line_endings_preserve_unchanged_lines_after_edit(self):
        path = self.root / "mixed.txt"
        path.write_bytes(b"first\r\nsecond\nthird\r")
        self.window.open_file(str(path))
        editor = self.window.tabs.currentWidget()
        self.change_text(editor, "first\nchanged\nthird\nnew\n")
        self.assertTrue(self.window.save_editor(editor))
        self.assertEqual(path.read_bytes(), b"first\r\nchanged\r\nthird\rnew\r\n")
        self.assertTrue(self.window.save_editor(editor))
        self.assertEqual(path.read_bytes(), b"first\r\nchanged\r\nthird\rnew\r\n")

    def test_save_as_write_failure_does_not_switch_files(self):
        editor = self.open_editor()
        old = editor.file
        self.change_text(editor, "new")
        target = self.root / "other.py"
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(target), "")), patch("gui.windows.main.QSaveFile") as output, patch.object(self.window, "save_error"):
            output.return_value.open.return_value = False
            self.assertFalse(self.window.save_editor_as(editor))
        self.assertIs(editor.file, old)
        self.assertFalse(target.exists())
        self.assertTrue(editor.document().isModified())

    def test_save_as_keyboard_shortcut(self):
        editor = self.open_editor()
        target = self.root / "shortcut.py"
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            QTest.keyClick(editor, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(editor.file.path, target)

    def test_restore_workspace_tab_order_active_file_and_cursor(self):
        first = self.open_editor("first.py", "title = 'é😀'\nvalue = 1\n")
        second = self.open_editor("second.py", "second = 1\n")
        self.window.tabs.tabBar().moveTab(1, 0)
        self.window.tabs.setCurrentWidget(first)
        cursor = first.textCursor()
        cursor.setPosition(9)
        cursor.setPosition(12, QTextCursor.MoveMode.KeepAnchor)
        first.setTextCursor(cursor)
        self.window.close()
        reopened = self.make_window()
        self.assertEqual(Path(reopened.sidebar.model.rootPath()), self.root)
        self.assertEqual([reopened.tabs.widget(i).name for i in range(reopened.tabs.count())], ["second.py", "first.py"])
        self.assertEqual(reopened.tabs.currentWidget().name, "first.py")
        self.assertEqual(reopened.tabs.currentWidget().textCursor().position(), 12)
        self.assertEqual(reopened.tabs.currentWidget().textCursor().anchor(), 9)
        self.assertFalse(reopened.tabs.currentWidget().document().isModified())

    def test_restore_scroll_position(self):
        source = "# " + "x" * 400 + "\n" + "\n".join(f"value_{i} = {i}" for i in range(150))
        editor = self.open_editor(text=source)
        self.app.processEvents()
        editor.verticalScrollBar().setValue(50)
        editor.horizontalScrollBar().setValue(100)
        vertical = editor.verticalScrollBar().value()
        horizontal = editor.horizontalScrollBar().value()
        self.window.close()
        reopened = self.make_window()
        self.app.processEvents()
        restored = reopened.tabs.currentWidget()
        self.assertEqual(restored.verticalScrollBar().value(), vertical)
        self.assertEqual(restored.horizontalScrollBar().value(), horizontal)

    def test_restore_horizontal_scroll_without_vertical_offset(self):
        editor = self.open_editor(text="# " + "x" * 400 + "\n")
        self.app.processEvents()
        editor.horizontalScrollBar().setValue(100)
        self.window.close()
        reopened = self.make_window()
        self.app.processEvents()
        self.assertEqual(reopened.tabs.currentWidget().horizontalScrollBar().value(), 100)

    def test_restore_uses_saved_encoding_without_prompt(self):
        path = self.root / "legacy.txt"
        path.write_bytes("café\n".encode("cp1252"))
        with patch("gui.windows.main.QInputDialog.getText", return_value=("cp1252", True)):
            self.window.open_file(str(path))
        self.window.close()
        with patch("gui.windows.main.QInputDialog.getText") as prompt:
            reopened = self.make_window()
            prompt.assert_not_called()
        self.assertEqual(reopened.tabs.currentWidget().text(), "café\n")
        self.assertEqual(reopened.tabs.currentWidget().file.encoding, "cp1252")

    def test_missing_session_file_is_skipped(self):
        first = self.open_editor("first.py")
        second = self.open_editor("second.py")
        self.window.close()
        second.file.path.unlink()
        with patch("gui.windows.main.QMessageBox.warning") as dialog:
            reopened = self.make_window()
            dialog.assert_not_called()
        self.assertEqual(reopened.tabs.count(), 1)
        self.assertEqual(reopened.tabs.currentWidget().file.path, first.file.path)
        self.assertIn("could not be reopened", reopened.statusBar().currentMessage())

    def test_restore_can_be_disabled_and_clears_history(self):
        self.open_editor()
        self.window.close()
        self.assertTrue(self.backend.contains(SESSION_KEY))
        settings = Settings(backend=self.backend)
        settings.set("restore_session", False)
        reopened = self.make_window(settings)
        self.assertEqual(reopened.tabs.count(), 0)
        reopened.close()
        self.assertFalse(self.backend.contains(SESSION_KEY))

    def test_corrupted_session_is_ignored(self):
        for raw in ("not json", "[]", '{"version": 2}', '{"version": 1, "workspace": 1, "files": []}'):
            self.backend.setValue(SESSION_KEY, raw)
            self.assertIsNone(load_session(self.backend))

    def test_invalid_and_duplicate_session_entries_are_filtered(self):
        path = self.root / "one.py"
        state = {"version": 1, "workspace": str(self.root), "files": [None, {"path": str(path), "cursor": -2, "anchor": "bad"}, {"path": str(path)}]}
        self.backend.setValue(SESSION_KEY, json.dumps(state))
        restored = load_session(self.backend)
        self.assertEqual(len(restored["files"]), 1)
        self.assertEqual(restored["files"][0]["cursor"], 0)
        self.assertEqual(restored["files"][0]["anchor"], 0)

    def test_corrupted_positions_and_active_path_do_not_break_startup(self):
        path = self.root / "position.py"
        path.write_text("value = 1\n")
        state = {
            "version": 1, "workspace": str(self.root), "active": "\0",
            "files": [{"path": str(path), "cursor": 10**30, "anchor": -10, "scroll_x": 10**30, "scroll_y": 10**30}],
        }
        self.backend.setValue(SESSION_KEY, json.dumps(state))
        reopened = self.make_window()
        editor = reopened.tabs.currentWidget()
        self.assertIsNotNone(editor)
        self.assertEqual(editor.textCursor().position(), editor.document().characterCount() - 1)
        self.assertEqual(editor.textCursor().anchor(), 0)

    def test_discarded_untitled_document_is_not_restored(self):
        self.window.new_file()
        self.window.tabs.currentWidget().insertPlainText("discard me")
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close()
        reopened = self.make_window()
        self.assertEqual(reopened.tabs.count(), 0)
        self.assertIs(reopened.workspace.currentWidget(), reopened.welcome)


if __name__ == "__main__":
    unittest.main()
