"""Regenerate README screenshots from real, isolated Qt application workflows.

Run with the Piuma development interpreter: python docs/capture_screenshots.py
No project/user preferences or Python environments are modified.
"""

import base64
import csv
import hashlib
import io
import os
import shutil
import sys
import tempfile
import time
import venv
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.recovery import RecoveryDocument, RecoverySnapshot, RecoveryStore
from core.version import APP_VERSION
from gui.ui.settings.store import Settings
from gui.ui.styles.fonts import load_fonts
from gui.ui.styles.theme import apply_theme
from gui.windows.main import MainWindow


@dataclass(frozen=True)
class DemoPaths:
    project: Path
    settings: Path
    python: Path


def wait_until(condition: Callable[[], bool], seconds: float = 25) -> None:
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        QApplication.instance().processEvents()
        time.sleep(0.01)
    if not condition():
        raise RuntimeError("Timed out waiting for the demonstration workflow.")


def demo_wheel(folder: Path) -> Path:
    info = "piuma_demo-1.0.0.dist-info"
    files = {
        "piuma_demo/__init__.py": b'VERSION = "1.0.0"\n',
        f"{info}/METADATA": b"Metadata-Version: 2.1\nName: piuma-demo\nVersion: 1.0.0\nSummary: Local documentation demo package.\n",
        f"{info}/WHEEL": b"Wheel-Version: 1.0\nGenerator: piuma-docs\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    rows = []
    for name, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        rows.append((name, "sha256=" + digest, str(len(data))))
    rows.append((f"{info}/RECORD", "", ""))
    record = io.StringIO()
    csv.writer(record, lineterminator="\n").writerows(rows)
    files[f"{info}/RECORD"] = record.getvalue().encode()
    wheel = folder / "piuma_demo-1.0.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return wheel


def capture(window: MainWindow, name: str) -> None:
    QTest.qWait(120)
    path = ROOT / "docs" / "screenshots" / f"{name}.png"
    if not window.grab().save(str(path)):
        raise OSError(f"Could not save {path}")
    print(f"Captured {name}", flush=True)


def create_demo(root: Path) -> DemoPaths:
    project = root / "piuma-demo"
    project.mkdir()
    (project / "hello.py").write_text(
        '# Write Python, then press F5 to run.\n\n'
        'def summarize(values):\n'
        '    return {"total": sum(values), "count": len(values)}\n\n'
        'values = [12, 18, 24, 30]\n'
        'result = summarize(values)\n\n'
        'print("Hello from Piuma!")\n'
        'print(f"Values: {values}")\n'
        'print("Total:", result["total"])\n'
        'print("Count:", result["count"])\n', encoding="utf-8",
    )
    (project / "notes.txt").write_text("Piuma demo workspace\nOpen files, run Python and preview image assets.\n", encoding="utf-8")
    (project / "diagnostics_demo.py").write_text(
        '# Diagnostics show problems beside the affected line.\n\n'
        'def greet(name):\n'
        '    return f"Hello, {name}!"\n\n'
        'print(greet(user_name))\n', encoding="utf-8",
    )
    (project / "math_tools.py").write_text(
        '# A project function, opened from another Python file.\n\n'
        'def calculate_total(values):\n'
        '    return sum(values)\n', encoding="utf-8",
    )
    (project / "navigation_demo.py").write_text(
        'from math_tools import calculate_total\n\n'
        'result = calculate_total([12, 18, 24])\n'
        'print(result)\n', encoding="utf-8",
    )
    shutil.copyfile(ROOT / "assets" / "logos" / "piuma.svg", project / "piuma.svg")
    environment = root / "demo-environment"
    venv.EnvBuilder(with_pip=True).create(environment)
    return DemoPaths(project, root / "settings.ini", environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))


def main() -> None:
    app = QApplication([])
    app.setCursorFlashTime(0)
    load_fonts()
    apply_theme(app)
    with tempfile.TemporaryDirectory(prefix="piuma-docs-") as temporary:
        root = Path(temporary)
        paths = create_demo(root)
        settings = Settings(backend=QSettings(str(paths.settings), QSettings.Format.IniFormat))
        settings.set("auto_save", False)
        settings.set("restore_session", False)
        windows: list[MainWindow] = []
        try:
            window = MainWindow(APP_VERSION.display, settings)
            windows.append(window)
            window.sidebar.set_folder(paths.project)
            window.resize(1280, 800)
            window.show()
            app.processEvents()
            capture(window, "welcome")
            window.run_panel.select_interpreter(str(paths.python), "Python · demo environment")
            window.open_file(str(paths.project / "notes.txt"))
            window.open_file(str(paths.project / "hello.py"))
            window.run_file()
            wait_until(lambda: not window.run_panel.runner.running)
            if "Hello from Piuma!" not in window.run_panel.console.output.toPlainText():
                raise RuntimeError("The demo script did not finish successfully.")
            capture(window, "editor")
            window.run_panel.console.hide()
            window.find_panel.open_replace()
            window.find_panel.query.setText("values")
            window.find_panel.replacement.setText("numbers")
            window.find_panel.words.setChecked(True)
            window.find_panel.refresh()
            window.find_panel.next_match()
            capture(window, "find-replace")
            window.find_panel.close_search()
            window.open_file(str(paths.project / "navigation_demo.py"))
            navigation = window.tabs.current_editor()
            cursor = QTextCursor(navigation.document().findBlockByNumber(2))
            cursor.setPosition(cursor.position() + 15)
            QTest.mouseClick(navigation.viewport(), Qt.MouseButton.RightButton, Qt.KeyboardModifier.ControlModifier, navigation.cursorRect(cursor).center())
            wait_until(lambda: window.definitions.job is None)
            if window.tabs.current_editor().file.path != paths.project / "math_tools.py":
                raise RuntimeError("Definition navigation did not reach the local source file.")
            capture(window, "definitions")
            window.open_workspace_search()
            window.search_view.query.setText("calculate_total")
            window.search_view.search()
            wait_until(lambda: window.search_view.job is None)
            if len(window.search_view.last_result.hits) != 3:
                raise RuntimeError("The demo project search did not return the expected matches.")
            result = window.search_view.results.topLevelItem(1).child(1)
            QTest.mouseClick(window.search_view.results.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                             window.search_view.results.visualItemRect(result).center())
            if window.tabs.current_editor().textCursor().selectedText() != "calculate_total":
                raise RuntimeError("The search result click did not select its source match.")
            capture(window, "workspace-search")
            window.sidebar.show_explorer()
            window.close_settings()
            window.open_file(str(paths.project / "diagnostics_demo.py"))
            editor = window.tabs.current_editor()
            wait_until(lambda: editor.diagnostics.state == "ready")
            if not editor.diagnostics.diagnostics:
                raise RuntimeError("Expected an undefined-name diagnostic.")
            editor.setTextCursor(QTextCursor(editor.document().findBlockByNumber(5)))
            capture(window, "diagnostics")
            window.open_settings()
            capture(window, "settings")
            window.open_packages()
            manager = window.packages_view.manager
            wait_until(lambda: not manager.busy)
            wheel = demo_wheel(root)
            if not manager.install_files([str(wheel)]):
                raise RuntimeError("Could not start the local demo package installation.")
            wait_until(lambda: not manager.busy)
            if "Successfully installed piuma-demo" not in window.packages_view.log.toPlainText():
                raise RuntimeError("The local demo package was not installed successfully.")
            capture(window, "packages")
            window.close_settings()
            window.open_file(str(paths.project / "piuma.svg"))
            capture(window, "images")
            hello = paths.project / "hello.py"
            window.open_file(str(hello))
            hello.write_text('# Updated outside Piuma\nprint("New disk version")\n', encoding="utf-8")
            window.external_files.poll(force=True)
            capture(window, "external-changes")
            window.close()
            store = RecoveryStore(root / "recovery")
            store.save(RecoverySnapshot(str(paths.project), (
                RecoveryDocument("Untitled-1", 'print("Recovered work")'),
                RecoveryDocument("Untitled-2", "# Unsaved notes"),
            )))
            reopened = MainWindow(APP_VERSION.display, settings)
            windows.append(reopened)
            reopened.resize(1280, 800)
            reopened.show()
            saved = False

            def capture_recovery() -> None:
                nonlocal saved
                dialog = app.activeModalWidget()
                if not isinstance(dialog, QMessageBox):
                    raise TypeError("Expected the active recovery QMessageBox.")
                saved = dialog.grab().save(str(ROOT / "docs" / "screenshots" / "recovery.png"))
                dialog.button(QMessageBox.StandardButton.Cancel).click()

            QTimer.singleShot(100, capture_recovery)
            app.processEvents()
            reopened.close()
            if not saved:
                raise RuntimeError("Could not capture the recovery dialog.")
            print("Captured recovery", flush=True)
        finally:
            for opened in windows:
                opened.packages_view.shutdown()
                opened.run_panel.shutdown()
                opened.close()



if __name__ == "__main__":
    main()
