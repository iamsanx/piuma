import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings, QThreadPool, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.execution import ScriptRunner
from gui.ui.settings.store import Settings
from gui.windows.main import MainWindow


def wait_for(condition, timeout=4000):
    deadline = time.monotonic() + timeout / 1000
    while not condition() and time.monotonic() < deadline:
        QTest.qWait(20)
    if not condition():
        raise AssertionError("Timed out waiting for the program")


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.runner = ScriptRunner()
        self.output = []
        self.results = []
        self.errors = []
        self.runner.output.connect(lambda text, channel: self.output.append((channel, text)))
        self.runner.finished.connect(lambda code, status, duration: self.results.append((code, status, duration)))
        self.runner.failed.connect(self.errors.append)

    def tearDown(self):
        self.runner.shutdown()
        self.directory.cleanup()

    def run_script(self, source, arguments=None, name="script.py"):
        path = self.root / name
        path.write_text(source, encoding="utf-8")
        self.assertTrue(self.runner.start(sys.executable, path, self.root, arguments or []))
        return path

    def finish(self):
        wait_for(lambda: not self.runner.running)
        return "".join(text for _, text in self.output)

    def test_stdout_stderr_and_unicode_streams(self):
        self.run_script("import os, sys, time\nprint('hello')\nprint('error output', file=sys.stderr)\nfor byte in 'été 😀'.encode('utf-8'):\n    os.write(sys.stdout.fileno(), bytes([byte]))\n    time.sleep(0.002)\n")
        output = self.finish()
        self.assertIn("hello", output)
        self.assertIn("été 😀", "".join(text for channel, text in self.output if channel == "stdout"))
        self.assertIn("error output\n", "".join(text for channel, text in self.output if channel == "stderr").replace("\r\n", "\n"))
        self.assertEqual(self.results[0][:2], (0, "success"))

    def test_arguments_and_working_directory(self):
        args = ["hello world", 'a"b', r"C:\some folder\file.txt"]
        self.run_script("import json, os, sys\nprint(json.dumps([os.getcwd(), sys.argv[1:]]))\n", args, "with spaces.py")
        output = json.loads(self.finish())
        self.assertEqual(Path(output[0]), self.root)
        self.assertEqual(output[1], args)

    def test_runtime_error(self):
        self.run_script("print('starting')\nraise ValueError('example failure')\n")
        output = self.finish()
        self.assertIn("ValueError: example failure", output)
        self.assertIn("starting", output)
        self.assertEqual(self.results[0][:2], (1, "error"))

    def test_interactive_input(self):
        self.run_script("name = input('Name: ')\nprint(f'Hello {name}')\n")
        wait_for(lambda: "Name:" in "".join(text for _, text in self.output))
        self.assertTrue(self.runner.send_input("Piuma 😀"))
        self.assertIn("Hello Piuma 😀", self.finish())

    def test_stdin_eof(self):
        self.run_script("import sys\nprint('ready')\nprint(repr(sys.stdin.read()))\n")
        wait_for(lambda: bool(self.output))
        self.runner.close_input()
        self.assertIn("''", self.finish())

    def test_stop_and_reject_concurrent_run(self):
        path = self.run_script("import time\nprint('ready')\ntime.sleep(30)\n")
        wait_for(lambda: bool(self.output))
        self.assertFalse(self.runner.start(sys.executable, path, self.root, []))
        self.runner.stop()
        self.finish()
        self.assertEqual(self.results[0][1], "stopped")
        self.assertFalse(self.runner.send_input("late input"))

    def test_large_input_does_not_block_the_interface(self):
        self.run_script("import time\nprint('ready')\ntime.sleep(30)\n")
        wait_for(lambda: bool(self.output))
        before = time.monotonic()
        self.assertTrue(self.runner.send_input("x" * 1000000))
        self.assertLess(time.monotonic() - before, 0.3)
        self.runner.stop()
        self.finish()

    def test_stop_terminates_descendants(self):
        marker = self.root / "child-survived.txt"
        child = f"import time; from pathlib import Path; time.sleep(1.2); Path({str(marker)!r}).write_text('alive')"
        self.run_script(f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {child!r}])\nprint('child started')\ntime.sleep(30)\n")
        wait_for(lambda: bool(self.output))
        self.runner.stop()
        self.finish()
        QTest.qWait(1400)
        self.assertFalse(marker.exists())

    def test_invalid_interpreter(self):
        self.assertFalse(self.runner.start(str(self.root / "missing-python"), self.root / "script.py", self.root, []))
        self.assertFalse(self.runner.running)
        self.assertTrue(self.errors)


class RunWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.settings = Settings(backend=QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat))
        self.settings.set("auto_save", False)
        self.settings.set("python_diagnostics", False)
        self.window = MainWindow("test", self.settings)
        self.window.sidebar.set_folder(self.root)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.run_panel.runner.shutdown()
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.directory.cleanup()

    def open_editor(self, source, name="example.py"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
        self.window.open_file(str(path))
        return self.window.tabs.currentWidget()

    def finish(self):
        wait_for(lambda: not self.window.run_panel.runner.running)
        return self.window.run_panel.console.output.toPlainText()

    def test_save_before_run_and_f5_shortcut(self):
        editor = self.open_editor("print('old')\n")
        editor.set_text("print('updated')\n")
        editor.document().setModified(True)
        QTest.keyClick(editor, Qt.Key.Key_F5)
        output = self.finish()
        self.assertIn("updated", output)
        self.assertEqual(editor.file.path.read_text(), "print('updated')\n")
        self.assertFalse(editor.document().isModified())
        self.assertEqual(self.window.run_panel.console.badge.property("state"), "success")

    def test_new_file_save_cancel_does_not_execute(self):
        self.window.new_file()
        self.window.tabs.currentWidget().insertPlainText("print('new')")
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=("", "")), patch.object(self.window.run_panel, "run_file") as run:
            self.window.run_file()
            run.assert_not_called()

    def test_new_file_save_and_run(self):
        self.window.new_file()
        self.window.tabs.currentWidget().insertPlainText("print('new file')")
        path = self.root / "new.py"
        with patch("gui.windows.main.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            self.window.run_file()
        self.assertIn("new file", self.finish())
        self.assertTrue(path.exists())

    def test_arguments_script_directory_and_clear_preference(self):
        editor = self.open_editor("import os, sys\nprint(os.getcwd())\nprint(repr(sys.argv[1:]))\n", "folder/script.py")
        panel = self.window.run_panel
        panel.arguments.setText('--name "hello there"')
        self.settings.set("run_working_directory", "script")
        self.window.run_file()
        output = self.finish()
        self.assertIn(str(editor.file.path.parent), output)
        self.assertIn("['--name', 'hello there']", output)
        self.settings.set("clear_output_on_run", False)
        self.window.run_file()
        self.assertEqual(self.finish().count("['--name', 'hello there']"), 2)
        self.assertEqual(self.settings.backend.value(panel._key("arguments")), '--name "hello there"')

    def test_console_input_and_visibility(self):
        self.open_editor("value = input('Value: ')\nprint('got ' + value)\n")
        self.window.run_file()
        panel = self.window.run_panel
        wait_for(lambda: "Value:" in panel.console.output.toPlainText())
        self.assertFalse(panel.console.input_row.isHidden())
        panel.console.input.setText("hello")
        QTest.keyClick(panel.console.input, Qt.Key.Key_Return)
        self.assertIn("got hello", self.finish())
        self.assertTrue(panel.console.input_row.isHidden())
        panel.toggle_output()
        self.assertTrue(panel.console.isHidden())
        panel.toggle_output()
        self.assertFalse(panel.console.isHidden())

    def test_non_python_file_cannot_run(self):
        self.open_editor("plain text", "notes.txt")
        self.assertFalse(self.window.run_panel.run_button.isEnabled())
        self.window.run_file()
        self.assertFalse(self.window.run_panel.runner.running)

    def test_missing_interpreter_is_reported_without_crashing(self):
        editor = self.open_editor("print('test')\n")
        panel = self.window.run_panel
        panel.interpreters.blockSignals(True)
        panel.interpreters.clear()
        panel.interpreters.blockSignals(False)
        self.window.run_file()
        self.assertFalse(panel.runner.running)
        self.assertIn("Choose a Python interpreter", panel.console.output.toPlainText())

    def test_close_cancels_pending_interpreter_scan(self):
        def delayed_scan(folder):
            time.sleep(0.1)
            return [("Python test", sys.executable)]
        with patch("gui.ui.components.runner.interpreters.detect_interpreters", side_effect=delayed_scan):
            self.window.run_panel.set_workspace(self.root)
            scan = self.window.run_panel._scan
            self.window.run_panel.shutdown()
            self.assertTrue(scan.cancelled.is_set())
            self.assertTrue(QThreadPool.globalInstance().waitForDone(3000))
        self.app.processEvents()

    def test_traceback_location_opens_existing_tab(self):
        editor = self.open_editor("print('start')\nraise ValueError('failure')\n")
        self.window.run_file()
        self.assertIn("ValueError: failure", self.finish())
        self.window.open_location(str(editor.file.path), 2)
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertEqual(editor.textCursor().blockNumber(), 1)


if __name__ == "__main__":
    unittest.main()
