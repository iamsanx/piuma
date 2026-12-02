import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtGui import QHelpEvent, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.diagnostics import parse_diagnostics, ruff_arguments
from gui.ui.settings.store import Settings
from gui.windows.main import MainWindow


def analyze(text, filename="example.py"):
    result = subprocess.run(
        [sys.executable, *ruff_arguments(filename)], input=text.encode("utf-8"),
        capture_output=True, timeout=5,
    )
    if result.returncode not in (0, 1):
        raise AssertionError(result.stderr.decode())
    return parse_diagnostics(result.stdout)


class PythonAnalysisTests(unittest.TestCase):
    def test_undefined_name(self):
        issues = analyze("print(bite)\n")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "F821")
        self.assertIn("bite", issues[0].message)
        self.assertEqual((issues[0].row, issues[0].column, issues[0].end_column), (1, 7, 11))

    def test_scopes_builtins_and_imports(self):
        source = "from math import sqrt\n\ndef square(value):\n    return value * value\n\nprint(sqrt(square(3)))\n"
        self.assertEqual(analyze(source), [])
        issues = analyze("def outer():\n    value = 1\n\nprint(value)\n")
        self.assertEqual([issue.code for issue in issues], ["F821"])

    def test_syntax_errors(self):
        for source in ("if True\n    pass\n", "def repeat(value, value):\n    pass\n", "values = [1, 2\n"):
            with self.subTest(source=source):
                self.assertTrue(any(issue.code == "invalid-syntax" for issue in analyze(source)))

    def test_common_mistakes(self):
        self.assertIn("F631", [issue.code for issue in analyze("assert (True, 'message')\n")])
        issues = analyze("values = {'name': 1, 'name': 2}\n")
        self.assertEqual(issues[0].code, "F601")
        self.assertEqual(issues[0].severity, "warning")

    def test_no_style_noise(self):
        self.assertEqual(analyze("import os\n\nvalue=1\n"), [])

    def test_code_is_not_executed(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "must-not-exist.txt"
            source = f"from pathlib import Path\nPath({str(target)!r}).write_text('executed')\nprint(unknown)\n"
            self.assertTrue(analyze(source))
            self.assertFalse(target.exists())


class EditorDiagnosticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.settings = Settings(backend=QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat))
        self.settings.set("auto_save", False)
        self.window = MainWindow("test", self.settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.directory.cleanup()

    def open_editor(self, text, name="example.py"):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        self.window.open_file(str(path))
        return self.window.tabs.currentWidget()

    def wait_ready(self, editor):
        for _ in range(150):
            if editor.diagnostics.state in {"ready", "failed"}:
                break
            QTest.qWait(20)
        self.assertEqual(editor.diagnostics.state, "ready", editor.diagnostics.error)

    def test_underline_tooltip_gutter_and_status(self):
        editor = self.open_editor("print(bite)\n")
        self.wait_ready(editor)
        selections = editor._diagnostic_selections
        self.assertEqual(len(selections), 1)
        self.assertEqual(selections[0].cursor.selectedText(), "bite")
        self.assertEqual(editor.diagnostic_lines, {1: "error"})
        self.assertEqual(self.window.problems_button.text(), "1 error")
        self.assertFalse(editor.document().isModified())
        cursor = QTextCursor(editor.document())
        cursor.setPosition(8)
        position = editor.cursorRect(cursor).center()
        event = QHelpEvent(QEvent.Type.ToolTip, position, editor.viewport().mapToGlobal(position))
        with patch("gui.ui.diagnostics.python.QToolTip.showText") as tooltip:
            self.app.sendEvent(editor.viewport(), event)
            self.assertIn("bite", tooltip.call_args.args[1])
            self.assertIn("F821", tooltip.call_args.args[1])

    def test_unicode_locations(self):
        editor = self.open_editor("print('é😀', bite)\n")
        self.wait_ready(editor)
        selection = editor._diagnostic_selections[0]
        self.assertEqual(selection.cursor.selectedText(), "bite")
        self.assertEqual(selection.cursor.selectionStart(), 13)

    def test_edits_remove_obsolete_errors(self):
        editor = self.open_editor("print(bite)\n")
        self.wait_ready(editor)
        cursor = editor.textCursor()
        cursor.setPosition(0)
        cursor.insertText("bite = 1\n")
        self.assertEqual(editor._diagnostic_selections, [])
        self.wait_ready(editor)
        self.assertEqual(editor.diagnostics.diagnostics, [])
        self.assertEqual(self.window.problems_button.text(), "No problems")
        self.assertTrue(editor.document().isModified())
        editor.undo()
        self.wait_ready(editor)
        self.assertEqual(len(editor.diagnostics.diagnostics), 1)
        self.assertFalse(editor.document().isModified())

    def test_stale_process_results_are_discarded(self):
        editor = self.open_editor("print(unknown)\n")
        editor.diagnostics.timer.stop()
        editor.diagnostics._analyze()
        editor.set_text("value = 1\nprint(value)\n")
        self.wait_ready(editor)
        self.assertEqual(editor.diagnostics.diagnostics, [])

    def test_disabled_setting_and_non_python_file(self):
        editor = self.open_editor("print(bite)\n")
        self.wait_ready(editor)
        self.settings.set("python_diagnostics", False)
        self.assertEqual(editor._diagnostic_selections, [])
        self.assertTrue(self.window.problems_button.isHidden())
        self.assertFalse(editor.document().isModified())
        self.settings.set("python_diagnostics", True)
        self.wait_ready(editor)
        self.assertEqual(len(editor.diagnostics.diagnostics), 1)
        plain = self.open_editor("print(bite)\n", "notes.txt")
        self.assertEqual(plain.diagnostics.state, "idle")
        self.assertFalse(plain.diagnostics.timer.isActive())
        self.assertTrue(self.window.problems_button.isHidden())

    def test_diagnostics_survive_active_line_highlight(self):
        editor = self.open_editor("print(first)\nprint(second)\n")
        self.wait_ready(editor)
        editor.moveCursor(QTextCursor.MoveOperation.End)
        self.assertEqual(len(editor._diagnostic_selections), 2)
        self.assertEqual(len(editor.extraSelections()), 5)
        self.window.next_problem()
        self.assertEqual(editor.textCursor().position(), 6)
        self.window.next_problem()
        self.assertEqual(editor.textCursor().position(), 19)
        self.window.previous_problem()
        self.assertEqual(editor.textCursor().position(), 6)
        self.settings.set("highlight_current_line", False)
        self.assertEqual(len(editor.extraSelections()), 4)

    def test_inline_message_and_full_line_background(self):
        editor = self.open_editor("print(bite)\n")
        self.wait_ready(editor)
        self.app.processEvents()
        editor.viewport().repaint()
        self.assertEqual(len(editor.diagnostic_regions), 1)
        rect, issues = editor.diagnostic_regions[0]
        self.assertEqual(issues[0].code, "F821")
        self.assertGreater(rect.left(), editor.cursorRect(editor._diagnostic_selections[0].cursor).right())
        from gui.ui.diagnostics.annotations import inline_message
        self.assertEqual(inline_message(issues[0]), '\"bite\" is not defined')
        backgrounds = [selection for selection in editor.extraSelections() if selection.format.background().color().name() == "#261e25"]
        self.assertEqual(len(backgrounds), 1)
        self.assertFalse(editor.document().isModified())
        self.assertEqual(editor.text(), "print(bite)\n")

    def test_long_inline_message_keeps_full_tooltip(self):
        from unittest.mock import MagicMock
        from gui.ui.diagnostics.annotations import paint_annotations
        name = "missing_variable_with_a_long_name"
        editor = self.open_editor(f"print({name})\n")
        self.window.resize(820, 500)
        self.wait_ready(editor)
        self.app.processEvents()
        painter = MagicMock()
        editor.diagnostic_regions = paint_annotations(editor, painter, editor.viewport().rect())
        self.assertIn("…", painter.drawText.call_args.args[2])
        rect, issues = editor.diagnostic_regions[0]
        self.assertLessEqual(rect.right(), editor.viewport().width())
        point = rect.center().toPoint()
        event = QHelpEvent(QEvent.Type.ToolTip, point, editor.viewport().mapToGlobal(point))
        with patch("gui.ui.diagnostics.python.QToolTip.showText") as tooltip:
            self.app.sendEvent(editor.viewport(), event)
            self.assertIn(name, tooltip.call_args.args[1])
            self.assertNotIn("…", tooltip.call_args.args[1])
        self.assertEqual(editor.text(), f"print({name})\n")

    def test_save_activates_analysis_for_new_python_file(self):
        self.window.new_file()
        editor = self.window.tabs.currentWidget()
        editor.insertPlainText("print(bite)\n")
        self.assertEqual(editor.diagnostics.state, "idle")
        target = self.root / "new.py"
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            self.window.save_file()
        self.wait_ready(editor)
        self.assertEqual(editor.diagnostics.diagnostics[0].code, "F821")
        self.assertFalse(editor.document().isModified())


if __name__ == "__main__":
    unittest.main()
