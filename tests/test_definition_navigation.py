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

from core.definitions import DefinitionLocation, DefinitionResult, resolve_definition
from gui.ui.settings.store import Settings
from gui.windows.main import MainWindow


class DefinitionNavigationTests(unittest.TestCase):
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
        self.window.new_file()
        self.editor = self.window.tabs.current_editor()

    def tearDown(self):
        self.wait(lambda: self.window.definitions.job is None)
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
        self.assertTrue(condition(), "Definition request timed out")

    def source(self, text):
        self.editor.set_text(text)
        self.editor.document().setModified(False)
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.app.processEvents()

    def finish(self):
        self.wait(lambda: self.window.definitions.job is None)

    def test_ctrl_right_click_jumps_to_local_function_without_saving(self):
        text = "def greet(name):\n    return name\n\ngreet('Piuma')\n"
        self.source(text)
        self.editor.document().setModified(True)
        cursor = QTextCursor(self.editor.document())
        cursor.setPosition(text.index("greet('Piuma')") + 2)
        point = self.editor.cursorRect(cursor).center()
        QTest.mouseClick(self.editor.viewport(), Qt.MouseButton.RightButton, Qt.KeyboardModifier.ControlModifier, point)
        self.finish()
        self.assertEqual(self.editor.textCursor().blockNumber(), 0)
        self.assertEqual(self.editor.textCursor().positionInBlock(), 4)
        self.assertTrue(self.editor.document().isModified())
        self.assertIsNone(self.editor.file)

    def test_click_after_emoji_uses_python_column_and_qt_target_position(self):
        text = "value = 1\nprint('😀', value)\n"
        self.source(text)
        cursor = QTextCursor(self.editor.document())
        offset = text.rindex("value") + 2
        cursor.setPosition(len(text[:offset].encode("utf-16-le")) // 2)
        QTest.mouseClick(self.editor.viewport(), Qt.MouseButton.RightButton, Qt.KeyboardModifier.ControlModifier, self.editor.cursorRect(cursor).center())
        self.finish()
        self.assertEqual(self.editor.textCursor().position(), 0)

    def test_import_navigation_reuses_unsaved_target_buffer(self):
        helper = self.root / "helper.py"
        helper.write_text("def old():\n    pass\n")
        self.window.open_file(str(helper))
        target = self.window.tabs.current_editor()
        target.set_text("# unsaved\n\ndef greet():\n    return 42\n")
        target.document().setModified(True)
        self.window.tabs.setCurrentWidget(self.editor)
        self.source("from helper import greet\ngreet()")
        count = self.window.tabs.count()
        self.editor.definition_requested.emit(2, 2)
        self.finish()
        self.assertIs(self.window.tabs.current_editor(), target)
        self.assertEqual(target.textCursor().blockNumber(), 2)
        self.assertTrue(target.document().isModified())
        self.assertEqual(self.window.tabs.count(), count)
        self.assertEqual(helper.read_text(), "def old():\n    pass\n")

    def test_builtin_and_unresolved_symbols_leave_selection_unchanged(self):
        self.source("len([])\nunknown()")
        cursor = self.editor.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(3, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        for line in (1, 2):
            self.editor.definition_requested.emit(line, 2)
            self.finish()
            self.assertEqual((self.editor.textCursor().anchor(), self.editor.textCursor().position()), (0, 3))
            self.assertIs(self.window.tabs.current_editor(), self.editor)
            self.assertFalse(self.editor.document().isModified())

    def test_changed_source_rejects_stale_background_result(self):
        self.source("value=1\nvalue")
        started, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def delayed(request):
            started.set()
            release.wait(5)
            return resolve_definition(request)

        with patch("gui.ui.state.definitions.resolve_definition", side_effect=delayed):
            self.editor.definition_requested.emit(2, 2)
            self.wait(started.is_set)
            self.editor.insertPlainText(" # edit")
            position = self.editor.textCursor().position()
            release.set()
            self.finish()
        self.assertEqual(self.editor.textCursor().position(), position)
        self.assertIn("changed", self.window.statusBar().currentMessage())

    def test_changed_target_is_not_overwritten_or_selected(self):
        helper = self.root / "helper.py"
        helper.write_text("def greet():\n    return 1\n")
        self.window.open_file(str(helper))
        target = self.window.tabs.current_editor()
        self.window.tabs.setCurrentWidget(self.editor)
        self.source("from helper import greet\ngreet()")
        ready, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def delayed(request):
            result = resolve_definition(request)
            ready.set()
            release.wait(5)
            return result

        with patch("gui.ui.state.definitions.resolve_definition", side_effect=delayed):
            self.editor.definition_requested.emit(2, 2)
            self.wait(ready.is_set)
            target.insertPlainText("# edit\n")
            release.set()
            self.finish()
        self.assertIs(self.window.tabs.current_editor(), self.editor)
        self.assertTrue(target.document().isModified())
        self.assertIn("target buffer changed", self.window.statusBar().currentMessage())

    def test_newest_request_replaces_queued_older_request(self):
        self.source("def alpha():\n    pass\ndef beta():\n    pass\nalpha()\nbeta()")
        ready, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        calls = []

        def delayed(request):
            calls.append(request.line)
            if len(calls) == 1:
                ready.set()
                release.wait(5)
            return resolve_definition(request)

        with patch("gui.ui.state.definitions.resolve_definition", side_effect=delayed):
            self.editor.definition_requested.emit(5, 2)
            self.wait(ready.is_set)
            self.editor.definition_requested.emit(6, 2)
            release.set()
            self.finish()
        self.assertEqual(calls, [5, 6])
        self.assertEqual(self.editor.textCursor().blockNumber(), 2)

    def test_closing_source_tab_ignores_pending_result(self):
        self.source("value=1\nvalue")
        ready, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def delayed(request):
            ready.set()
            release.wait(5)
            return resolve_definition(request)

        with patch("gui.ui.state.definitions.resolve_definition", side_effect=delayed):
            self.editor.definition_requested.emit(2, 2)
            self.wait(ready.is_set)
            self.window.close_file()
            self.app.processEvents()
            release.set()
            self.finish()
        self.assertEqual(self.window.tabs.count(), 0)

    def test_ambiguous_definition_can_be_cancelled(self):
        self.source("first=1\nsecond=2\nfirst")
        before = self.editor.textCursor().position()

        def ambiguous(request):
            return DefinitionResult(tuple(DefinitionLocation(request.source.path, line, 0, name, request.source.text) for line, name in ((1, "first"), (2, "second"))), "")

        with patch("gui.ui.state.definitions.resolve_definition", side_effect=ambiguous), patch(
            "gui.ui.state.definitions.QInputDialog.getItem", return_value=("", False),
        ) as choices:
            self.editor.definition_requested.emit(3, 2)
            self.finish()
        choices.assert_called_once()
        self.assertEqual(self.editor.textCursor().position(), before)

    def test_background_failure_is_reported_without_moving_cursor(self):
        self.source("value=1\nvalue")
        before = self.editor.textCursor().position()
        with self.assertLogs(level="ERROR"), patch("gui.ui.state.definitions.resolve_definition", side_effect=RuntimeError("fixture failure")):
            self.editor.definition_requested.emit(2, 2)
            self.finish()
        self.assertEqual(self.editor.textCursor().position(), before)
        self.assertIn("fixture failure", self.window.statusBar().currentMessage())
