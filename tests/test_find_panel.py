import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtGui import QImage, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from gui.ui.settings.store import Settings
from gui.windows.main import MainWindow


class FindPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        settings = Settings(backend=QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat))
        settings.set("auto_save", False)
        settings.set("python_diagnostics", False)
        self.window = MainWindow("test", settings)
        self.window.show()
        self.app.processEvents()
        self.window.new_file()
        self.editor = self.window.tabs.current_editor()
        self.source = "cat Cat scatter\ncat"
        self.set_source(self.source)
        self.panel = self.window.find_panel

    def tearDown(self):
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.temporary.cleanup()

    def set_source(self, text):
        self.editor.set_text(text)
        self.editor.document().setModified(False)
        self.editor.moveCursor(QTextCursor.MoveOperation.Start)

    def search(self, query="cat", regex=False):
        self.panel.open_replace()
        self.panel.query.setText(query)
        self.panel.regex.setChecked(regex)
        self.panel.refresh()

    def test_ctrl_f_seeds_selection_and_escape_returns_focus(self):
        cursor = self.editor.textCursor()
        cursor.setPosition(3, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        QTest.keyClick(self.editor, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(self.panel.isVisible())
        self.assertEqual(self.panel.query.text(), "cat")
        self.assertFalse(self.panel.replace_row.isVisible())
        self.assertFalse(self.editor.document().isModified())
        QTest.keyClick(self.panel.query, Qt.Key.Key_Escape)
        self.assertFalse(self.panel.isVisible())
        self.assertEqual(len(self.editor._search_selections), 0)
        QTest.keyClick(self.editor, Qt.Key.Key_H, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(self.panel.isVisible())
        self.assertTrue(self.panel.replace_row.isVisible())
        self.assertFalse(self.editor.document().isModified())

    def test_next_previous_wrap_and_f3_shortcut(self):
        self.search()
        self.panel.next_match()
        self.assertEqual(self.editor.textCursor().selectionStart(), 0)
        self.panel.next_match(True)
        self.assertEqual(self.editor.textCursor().selectionStart(), 16)
        QTest.keyClick(self.panel.query, Qt.Key.Key_F3)
        self.assertEqual(self.editor.textCursor().selectionStart(), 0)

    def test_case_and_whole_word_controls(self):
        self.search()
        self.assertEqual(len(self.panel.result.matches), 4)
        self.panel.words.setChecked(True)
        self.panel.refresh()
        self.assertEqual(len(self.panel.result.matches), 3)
        self.panel.case.setChecked(True)
        self.panel.refresh()
        self.assertEqual(len(self.panel.result.matches), 2)

    def test_replace_all_is_one_undo_action(self):
        self.search()
        self.panel.replacement.setText("dog")
        self.panel.replace_all()
        self.assertEqual(self.editor.text(), "dog dog sdogter\ndog")
        self.assertTrue(self.editor.document().isModified())
        self.editor.undo()
        self.assertEqual(self.editor.text(), self.source)
        self.assertFalse(self.editor.document().isModified())

    def test_regex_capture_replacement_and_invalid_template_are_atomic(self):
        self.set_source("a=12\nb=34")
        self.search(r"(\w)=(\d+)", regex=True)
        self.panel.replacement.setText(r"\9")
        self.panel.replace_all()
        self.assertEqual(self.editor.text(), "a=12\nb=34")
        self.assertTrue(self.panel.status.property("error"))
        self.panel.replacement.setText(r"\2: \1")
        self.panel.replace_all()
        self.assertEqual(self.editor.text(), "12: a\n34: b")

    def test_invalid_regex_disables_controls_and_preserves_document(self):
        self.search("[", regex=True)
        self.assertFalse(self.panel.replace_all_button.isEnabled())
        self.assertTrue(self.panel.status.property("error"))
        self.assertEqual(self.editor.text(), self.source)
        self.assertFalse(self.editor.document().isModified())

    def test_unicode_positions_and_single_replacement(self):
        self.set_source("😀 cat 😀 cat")
        self.search()
        self.panel.next_match()
        self.assertEqual(self.editor.textCursor().selectionStart(), 3)
        self.panel.replacement.setText("dog")
        self.panel.replace_current()
        self.assertEqual(self.editor.text(), "😀 dog 😀 cat")
        self.assertEqual(self.editor.textCursor().selectionStart(), 10)
        self.assertEqual(self.editor.textCursor().selectedText(), "cat")

    def test_zero_width_navigation_and_replacement(self):
        self.set_source("one\ntwo")
        self.search("^", regex=True)
        self.panel.next_match()
        self.assertEqual(self.editor.textCursor().position(), 0)
        self.panel.next_match()
        self.assertEqual(self.editor.textCursor().position(), 4)
        self.panel.replacement.setText("> ")
        self.panel.replace_all()
        self.assertEqual(self.editor.text(), "> one\n> two")
        self.editor.undo()
        self.assertEqual(self.editor.text(), "one\ntwo")

    def test_arbitrary_selection_is_not_replaced(self):
        self.search()
        cursor = self.editor.textCursor()
        cursor.setPosition(4)
        cursor.setPosition(12, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        self.panel.replacement.setText("replacement")
        self.panel.replace_current()
        self.assertEqual(self.editor.text(), self.source)
        self.assertEqual(self.editor.textCursor().selectedText(), "cat")
        self.panel.current_index = -1
        self.panel.replace_current()
        self.assertEqual(self.editor.text(), "cat Cat scatter\nreplacement")

    def test_switching_tabs_rebinds_search_and_clears_old_highlights(self):
        self.search()
        self.window.new_file()
        second = self.window.tabs.current_editor()
        second.insertPlainText("cat cat")
        self.panel.refresh()
        self.assertEqual(len(self.panel.result.matches), 2)
        self.assertEqual(len(self.editor._search_selections), 0)
        self.window.tabs.setCurrentWidget(self.editor)
        self.assertEqual(len(self.panel.result.matches), 4)
        self.assertGreater(len(self.editor.extraSelections()), len(self.panel.ranges))

    def test_image_and_settings_hide_search_then_restore_it(self):
        self.search()
        image = QImage(10, 10, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        path = self.root / "image.png"
        self.assertTrue(image.save(str(path)))
        self.window.open_file(str(path))
        self.assertFalse(self.panel.isVisible())
        self.window.tabs.setCurrentWidget(self.editor)
        self.assertTrue(self.panel.isVisible())
        self.window.open_settings()
        self.assertFalse(self.panel.isVisible())
        self.window.close_settings()
        self.assertTrue(self.panel.isVisible())

    def test_results_update_after_edit_without_dirtying_search_only(self):
        self.search()
        self.assertFalse(self.editor.document().isModified())
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.editor.insertPlainText(" cat")
        QTest.qWait(180)
        self.assertEqual(len(self.panel.result.matches), 5)
        self.panel.close_search()
        self.assertEqual(len(self.editor._search_selections), 0)
