import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.workspace_search import search_workspace
from gui.ui.settings.store import Settings
from gui.views.image_preview import ImagePreview
from gui.windows.main import MainWindow


class WorkspaceSearchViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        settings = Settings(backend=QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat))
        settings.set("auto_save", False)
        settings.set("python_diagnostics", False)
        self.window = MainWindow("test", settings)
        self.window.sidebar.set_folder(self.root)
        self.window.show()
        self.app.processEvents()
        self.one = self.root / "one.py"
        self.one.write_text("name = 'cat'\n", encoding="utf-8")
        self.two = self.root / "two.txt"
        self.two.write_text("😀 cat\ncat dog", encoding="utf-8")
        self.window.open_file(str(self.one))
        self.editor = self.window.tabs.current_editor()
        self.view = self.window.search_view

    def tearDown(self):
        self.wait(lambda: self.view.job is None)
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.temporary.cleanup()

    def wait(self, condition, seconds=8):
        deadline = time.monotonic() + seconds
        while not condition() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(condition(), "Workspace search timed out")

    def search(self, query="cat"):
        self.window.open_workspace_search()
        self.view.query.setText(query)
        self.view.search()
        self.wait(lambda: self.view.job is None)

    def test_ctrl_shift_f_opens_search_and_seeds_selection(self):
        cursor = self.editor.textCursor()
        cursor.setPosition(8)
        cursor.setPosition(11, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        QTest.keyClick(self.editor, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertIs(self.window.sidebar.panels.currentWidget(), self.view)
        self.assertIs(self.window.workspace.currentWidget(), self.window.tabs)
        self.assertEqual(self.view.query.text(), "cat")
        self.assertTrue(self.window.sidebar.activity_bar.search.isChecked())
        self.assertTrue(self.editor.isVisible())
        self.assertTrue(self.window.run_panel.toolbar.isVisible())

    def test_results_group_files_and_open_unicode_match_on_enter(self):
        self.search()
        self.assertEqual(len(self.view.last_result.hits), 3)
        self.assertEqual(self.view.results.topLevelItemCount(), 2)
        group = self.view.results.topLevelItem(1)
        self.assertTrue(group.isExpanded())
        item = group.child(0)
        self.view.results.setCurrentItem(item)
        QTest.keyClick(self.view.results, Qt.Key.Key_Return)
        opened = self.window.tabs.current_editor()
        self.assertEqual(opened.file.path, self.two)
        self.assertEqual(opened.textCursor().selectionStart(), 3)
        self.assertEqual(opened.textCursor().selectedText(), "cat")
        self.assertFalse(opened.document().isModified())
        self.assertTrue(self.view.isVisible())

    def test_unsaved_buffer_is_searched_and_reused_without_saving(self):
        self.editor.insertPlainText("# cat\n")
        count = self.window.tabs.count()
        self.search()
        hits = [hit for hit in self.view.last_result.hits if hit.path == self.one]
        self.assertEqual(len(hits), 2)
        self.window.open_workspace_hit(hits[0])
        self.assertIs(self.window.tabs.current_editor(), self.editor)
        self.assertEqual(self.window.tabs.count(), count)
        self.assertTrue(self.editor.document().isModified())
        self.assertEqual(self.one.read_text(), "name = 'cat'\n")

    def test_stale_disk_result_does_not_open_wrong_line(self):
        self.search()
        hit = next(hit for hit in self.view.last_result.hits if hit.path == self.two)
        self.two.write_text("external change", encoding="utf-8")
        self.window.open_workspace_hit(hit)
        self.assertIs(self.window.sidebar.panels.currentWidget(), self.view)
        self.assertIs(self.window.workspace.currentWidget(), self.window.tabs)
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertIn("result file changed", self.window.statusBar().currentMessage())

    def test_stale_open_buffer_result_is_rejected(self):
        self.search()
        hit = next(hit for hit in self.view.last_result.hits if hit.path == self.one)
        self.editor.insertPlainText("changed ")
        self.assertIs(self.window.sidebar.panels.currentWidget(), self.view)
        self.assertIs(self.window.workspace.currentWidget(), self.window.tabs)
        self.window.open_workspace_hit(hit)
        self.assertIs(self.window.sidebar.panels.currentWidget(), self.view)
        self.assertIs(self.window.workspace.currentWidget(), self.window.tabs)
        self.assertIn("result buffer changed", self.window.statusBar().currentMessage())

    def test_invalid_regex_reports_error_without_results(self):
        self.window.open_workspace_search()
        self.view.regex.setChecked(True)
        self.view.query.setText("[")
        self.view.search()
        self.wait(lambda: self.view.job is None)
        self.assertTrue(self.view.last_result.error)
        self.assertEqual(self.view.results.topLevelItemCount(), 0)
        self.assertFalse(self.view.cancel_button.isEnabled())

    def test_workspace_change_invalidates_pending_results(self):
        ready, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def delayed(request, cancel):
            ready.set()
            release.wait(5)
            return search_workspace(request, cancel)

        with patch("gui.views.workspace_search.search_workspace", side_effect=delayed):
            self.window.open_workspace_search()
            self.view.query.setText("cat")
            self.view.search()
            self.wait(ready.is_set)
            other = self.root / "other"
            other.mkdir()
            self.window.sidebar.set_folder(other)
            release.set()
            self.wait(lambda: self.view.job is None)
        self.assertEqual(self.view.root, other)
        self.assertEqual(self.view.results.topLevelItemCount(), 0)

    def test_cancel_search_reports_cancelled_and_keeps_app_responsive(self):
        ready, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def delayed(request, cancel):
            ready.set()
            release.wait(5)
            return search_workspace(request, cancel)

        with patch("gui.views.workspace_search.search_workspace", side_effect=delayed):
            self.window.open_workspace_search()
            self.view.query.setText("cat")
            self.view.search()
            self.wait(ready.is_set)
            self.view.cancel_button.click()
            release.set()
            self.wait(lambda: self.view.job is None)
        self.assertTrue(self.view.last_result.cancelled)
        self.assertIn("cancelled", self.view.status.text())
        self.assertFalse(self.view.cancel_button.isEnabled())

    def test_newest_query_replaces_pending_request(self):
        ready, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        calls = []

        def delayed(request, cancel):
            calls.append(request.query)
            if len(calls) == 1:
                ready.set()
                release.wait(5)
            return search_workspace(request, cancel)

        with patch("gui.views.workspace_search.search_workspace", side_effect=delayed):
            self.window.open_workspace_search()
            self.view.query.setText("cat")
            self.view.search()
            self.wait(ready.is_set)
            self.view.query.setText("dog")
            self.view.search()
            release.set()
            self.wait(lambda: self.view.job is None)
        self.assertEqual(calls, ["cat", "dog"])
        self.assertEqual(len(self.view.last_result.hits), 1)
        hit = self.view.last_result.hits[0]
        self.assertEqual(hit.source_text[hit.start:hit.end], "dog")

    def test_svg_match_opens_text_source_without_duplicate_preview_tab(self):
        svg = self.root / "image.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><desc>needle</desc><rect width="20" height="20"/></svg>')
        self.window.open_file(str(svg))
        self.assertIsInstance(self.window.tabs.currentWidget(), ImagePreview)
        self.search("needle")
        self.window.open_workspace_hit(self.view.last_result.hits[0])
        opened = self.window.tabs.current_editor()
        self.assertEqual(opened.file.path, svg)
        self.assertEqual(opened.textCursor().selectedText(), "needle")
        self.assertEqual(sum(self.window.tabs.widget(index).file.path == svg for index in range(self.window.tabs.count())), 1)
        self.assertFalse(opened.document().isModified())


    def test_single_click_opens_match_and_keeps_search_visible(self):
        self.search()
        item = self.view.results.topLevelItem(1).child(0)
        point = self.view.results.visualItemRect(item).center()
        QTest.mouseClick(self.view.results.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
        self.assertEqual(self.window.tabs.current_editor().file.path, self.two)
        self.assertTrue(self.view.isVisible())
        self.assertTrue(self.window.tabs.current_editor().isVisible())
        self.assertEqual(len(self.view.last_result.hits), 3)

    def test_typing_runs_debounced_search(self):
        self.window.open_workspace_search()
        self.view.query.setText("dog")
        self.wait(lambda: len(self.view.last_result.hits) == 1)
        self.assertEqual(self.view.last_result.hits[0].path, self.two)

    def test_explorer_switch_and_panel_toggle_preserve_query_and_results(self):
        self.search()
        self.window.sidebar.btn_explorer.click()
        self.assertIs(self.window.sidebar.panels.currentWidget(), self.window.sidebar.explorer)
        self.assertFalse(self.window.sidebar.activity_bar.search.isChecked())
        self.window.sidebar.activity_bar.search.click()
        self.assertTrue(self.view.isVisible())
        self.assertEqual(self.view.query.text(), "cat")
        self.assertEqual(len(self.view.last_result.hits), 3)
        self.window.sidebar.activity_bar.search.click()
        self.assertTrue(self.window.sidebar.panels.isHidden())
        self.app.processEvents()
        self.assertLessEqual(self.window.main_splitter.sizes()[0], 48)
        self.window.sidebar.activity_bar.search.click()
        self.assertTrue(self.view.isVisible())
        self.assertGreater(self.window.main_splitter.sizes()[0], 200)
        self.assertEqual(self.view.query.text(), "cat")
