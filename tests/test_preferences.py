import codecs
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtGui import QFontInfo, QTextCursor, QTextOption
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit

from gui.ui.styles.fonts import load_fonts
from gui.ui.settings.store import DEFAULTS, Settings
from gui.windows.main import MainWindow


class PreferencesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        load_fonts()

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.backend = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings = Settings(backend=self.backend)
        self.settings.set("auto_save_delay", 300)
        self.window = MainWindow("test", settings=self.settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.directory.cleanup()

    def open_editor(self, name="example.py", data=b"value = 1\n"):
        path = self.root / name
        path.write_bytes(data)
        self.window.open_file(str(path))
        return self.window.tabs.currentWidget()

    def edit(self, editor, text="# edited\n"):
        editor.moveCursor(QTextCursor.MoveOperation.End)
        editor.insertPlainText(text)

    def test_auto_save_background_tab_keeps_settings_open(self):
        editor = self.open_editor()
        self.edit(editor)
        self.open_editor("second.py")
        self.window.open_settings()
        QTest.qWait(550)
        self.assertEqual(editor.file.path.read_text(), "value = 1\n# edited\n")
        self.assertFalse(editor.document().isModified())
        self.assertIs(self.window.workspace.currentWidget(), self.window.settings_view)
        self.assertEqual(self.window.windowTitle(), "Settings | Piuma")

    def test_auto_save_debounces_typing(self):
        editor = self.open_editor()
        self.edit(editor, "first")
        QTest.qWait(200)
        self.edit(editor, " second")
        QTest.qWait(200)
        self.assertEqual(editor.file.path.read_text(), "value = 1\n")
        QTest.qWait(250)
        self.assertTrue(editor.file.path.read_text().endswith("first second"))

    def test_disable_and_reenable_auto_save(self):
        editor = self.open_editor()
        self.edit(editor)
        self.settings.set("auto_save", False)
        QTest.qWait(400)
        self.assertEqual(editor.file.path.read_text(), "value = 1\n")
        self.settings.set("auto_save", True)
        QTest.qWait(450)
        self.assertFalse(editor.document().isModified())

    def test_untitled_never_opens_save_dialog_automatically(self):
        self.window.new_file()
        editor = self.window.tabs.currentWidget()
        with patch("gui.windows.main.QFileDialog.getSaveFileName") as dialog:
            self.edit(editor)
            QTest.qWait(450)
            dialog.assert_not_called()
        self.assertIsNone(editor.file)
        self.assertTrue(editor.document().isModified())

    def test_external_change_is_not_overwritten(self):
        editor = self.open_editor()
        self.edit(editor)
        editor.file.path.write_text("external change\n")
        with patch("gui.windows.main.QMessageBox.warning") as dialog:
            QTest.qWait(450)
            dialog.assert_not_called()
        self.assertEqual(editor.file.path.read_text(), "external change\n")
        self.assertTrue(editor.document().isModified())
        self.assertIn("changed on disk", self.window.statusBar().currentMessage())

    def test_deleted_file_is_not_recreated_by_auto_save(self):
        editor = self.open_editor()
        self.edit(editor)
        path = editor.file.path
        path.unlink()
        QTest.qWait(450)
        self.assertFalse(path.exists())
        self.assertTrue(editor.document().isModified())

    def test_auto_save_write_failure_keeps_document_dirty(self):
        editor = self.open_editor()
        self.edit(editor)
        with patch("gui.windows.main.QSaveFile") as output, patch("gui.windows.main.QMessageBox.warning") as dialog:
            output.return_value.open.return_value = False
            output.return_value.errorString.return_value = "Permission denied"
            QTest.qWait(450)
            dialog.assert_not_called()
        self.assertEqual(editor.file.path.read_text(), "value = 1\n")
        self.assertTrue(editor.document().isModified())
        self.assertIn("Permission denied", self.window.statusBar().currentMessage())
        self.settings.set("auto_save", False)

    def test_pending_auto_save_flushes_on_tab_close(self):
        editor = self.open_editor()
        path = editor.file.path
        self.edit(editor)
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning") as dialog:
            self.window.close_file()
            dialog.assert_not_called()
        self.assertEqual(path.read_text(), "value = 1\n# edited\n")
        self.assertEqual(self.window.tabs.count(), 0)

    def test_preferences_apply_to_existing_and_new_tabs(self):
        editor = self.open_editor()
        self.settings.set("font_size", 20)
        self.settings.set("line_numbers", False)
        self.settings.set("word_wrap", True)
        self.settings.set("show_whitespace", True)
        self.settings.set("highlight_current_line", False)
        self.settings.set("syntax_highlighting", False)
        self.assertEqual(QFontInfo(editor.font()).pixelSize(), 20)
        self.assertEqual(editor.viewportMargins().left(), 0)
        self.assertEqual(editor.lineWrapMode(), QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.assertTrue(editor.document().defaultTextOption().flags() & QTextOption.Flag.ShowTabsAndSpaces)
        self.assertEqual(editor.extraSelections(), [])
        self.assertFalse(editor.highlighter._enabled)
        self.assertFalse(editor.document().isModified())
        self.settings.set("syntax_highlighting", True)
        self.assertTrue(editor.document().firstBlock().layout().formats())
        self.assertFalse(editor.document().isModified())
        self.window.new_file()
        self.assertEqual(QFontInfo(self.window.tabs.currentWidget().font()).pixelSize(), 20)
        self.assertEqual(self.window.tabs.currentWidget().viewportMargins().left(), 0)

    def test_editing_preferences(self):
        self.window.new_file()
        editor = self.window.tabs.currentWidget()
        self.settings.set("tab_size", 2)
        QTest.keyClicks(editor, "if ready:")
        QTest.keyClick(editor, Qt.Key.Key_Return)
        self.assertEqual(editor.text(), "if ready:\n  ")
        self.settings.set("auto_pairs", False)
        QTest.keyClicks(editor, "(")
        self.assertTrue(editor.text().endswith("("))
        self.settings.set("auto_indent", False)
        QTest.keyClick(editor, Qt.Key.Key_Return)
        self.assertEqual(editor.textCursor().positionInBlock(), 0)
        self.settings.set("insert_spaces", False)
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertTrue(editor.text().endswith("\t"))

    def test_detected_indentation_drives_keyboard_editing(self):
        self.settings.set("auto_save", False)
        editor = self.open_editor(data=b"if ready:\n  pass\n")
        self.assertEqual(editor.options["tab_size"], 2)
        self.assertTrue(editor.options["insert_spaces"])
        editor.moveCursor(QTextCursor.MoveOperation.End)
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        self.assertTrue(editor.text().endswith("\n  "))
        self.assertEqual(self.settings.values["tab_size"], 4)

    def test_tabs_detected_per_document_without_changing_defaults(self):
        editor = self.open_editor(data=b"if ready:\n\tpass\n")
        self.assertFalse(editor.options["insert_spaces"])
        self.settings.set("font_size", 18)
        self.assertFalse(editor.options["insert_spaces"])
        self.window.new_file()
        self.assertTrue(self.window.tabs.currentWidget().options["insert_spaces"])
        self.assertFalse(editor.options["insert_spaces"])

    def test_explicit_indentation_setting_overrides_detection(self):
        editor = self.open_editor(data=b"if ready:\n  pass\n")
        self.settings.set("tab_size", 8)
        self.assertEqual(editor.options["tab_size"], 8)
        self.settings.set("font_size", 18)
        self.assertEqual(editor.options["tab_size"], 8)

    def test_indentation_detection_falls_back_for_ambiguous_input(self):
        from gui.ui.components.editor.indentation import Indentation, detect_indentation
        for text in ("", "value = 1\n", "  first\n\tsecond", "   first\n    second"):
            with self.subTest(text=text):
                self.assertEqual(detect_indentation(text), Indentation())
        self.assertEqual(detect_indentation("# comment\n    first\n        second"), Indentation(insert_spaces=True, tab_size=4))
        self.assertEqual(detect_indentation("        first\n                second"), Indentation(insert_spaces=True, tab_size=8))

    def test_controls_search_reset_and_persistence(self):
        self.window.open_settings()
        view = self.window.settings_view
        view.controls["font_size"].setValue(18)
        view.controls["auto_save"].setChecked(False)
        self.assertEqual(self.settings.values["font_size"], 18)
        self.assertFalse(self.settings.values["auto_save"])
        self.assertFalse(view.controls["auto_save_delay"].isEnabled())
        reloaded = Settings(backend=QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat))
        self.assertEqual(reloaded.values["font_size"], 18)
        self.assertFalse(reloaded.values["auto_save"])
        view.search.setText("brackets")
        self.assertEqual(sum(not row.isHidden() for _, rows in view.sections for row in rows), 1)
        view.search.setText("no setting matches this")
        self.assertFalse(view.empty.isHidden())
        self.settings.reset()
        self.assertEqual(self.settings.values, DEFAULTS)
        self.assertEqual(view.controls["font_size"].value(), DEFAULTS["font_size"])
        QTest.keyClick(view.search, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
        self.assertIs(self.window.workspace.currentWidget(), self.window.welcome)
        QTest.keyClick(self.window, Qt.Key.Key_Comma, Qt.KeyboardModifier.ControlModifier)
        self.assertIs(self.window.workspace.currentWidget(), view)

    def test_save_uses_new_file_line_endings(self):
        self.settings.set("default_newline", "\r\n")
        self.window.new_file()
        editor = self.window.tabs.currentWidget()
        self.edit(editor, "one\ntwo\n")
        target = self.root / "new.txt"
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            self.window.save_file()
        self.assertEqual(target.read_bytes(), b"one\r\ntwo\r\n")

    def test_save_preserves_encoding_bom_and_line_endings(self):
        for marker, codec in (
            (codecs.BOM_UTF16_BE, "utf-16-be"),
            (codecs.BOM_UTF16_LE, "utf-16-le"),
            (codecs.BOM_UTF32_BE, "utf-32-be"),
            (codecs.BOM_UTF8, "utf-8"),
        ):
            with self.subTest(codec=codec):
                original = marker + "café\r\n".encode(codec)
                editor = self.open_editor(f"encoded-{codec}.txt", original)
                self.edit(editor, "next\n")
                QTest.qWait(450)
                self.assertEqual(editor.file.path.read_bytes(), marker + "café\r\nnext\r\n".encode(codec))
                self.assertFalse(editor.document().isModified())


if __name__ == "__main__":
    unittest.main()
