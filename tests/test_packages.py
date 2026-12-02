import base64
import csv
import hashlib
import importlib.util
import io
import os
import subprocess
import tempfile
import time
import unittest
import venv
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.packages import PackageManager, canonical_name, package_requirement
from gui.ui.settings.store import Settings
from gui.windows.main import MainWindow


def wait_for(condition, seconds=15):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        QTest.qWait(20)
    if not condition():
        raise AssertionError("Package operation timed out")


def make_wheel(folder, version="1.0.0"):
    info = f"piuma_fixture-{version}.dist-info"
    files = {
        "piuma_fixture/__init__.py": f"VALUE = {version!r}\n".encode(),
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: piuma-fixture\nVersion: {version}\n".encode(),
        f"{info}/WHEEL": b"Wheel-Version: 1.0\nGenerator: piuma-test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    rows = []
    for name, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        rows.append((name, "sha256=" + digest, str(len(data))))
    record = f"{info}/RECORD"
    rows.append((record, "", ""))
    content = io.StringIO()
    csv.writer(content, lineterminator="\n").writerows(rows)
    files[record] = content.getvalue().encode()
    path = folder / f"piuma_fixture-{version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return path


class RequirementTests(unittest.TestCase):
    def test_names_versions_and_extras(self):
        for text in ("requests", "requests==2.32.3", "numpy>=1.26,<3", "requests[socks]>=2", "a"):
            self.assertEqual(str(package_requirement(text)), text)
        self.assertEqual(package_requirement("requests[socks]>=2").name, "requests")
        self.assertEqual(canonical_name("Some_Package.Name"), "some-package-name")

    def test_flags_urls_and_shell_input_are_rejected(self):
        for text in ("", "--target=/tmp", "requests --user", "requests; echo test", "name @ https://example.com/file.whl", "requests\n--target=x", "$(echo test)"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                package_requirement(text)


class PackageBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.directory = tempfile.TemporaryDirectory()
        cls.root = Path(cls.directory.name)
        cls.env = cls.root / "environment"
        venv.EnvBuilder(with_pip=True).create(cls.env)
        cls.python = cls.env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        cls.wheel = make_wheel(cls.root)
        cls.wheel_v2 = make_wheel(cls.root, "2.0.0")

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def setUp(self):
        self.manager = PackageManager()
        self.manager.workspace = self.root
        self.events = []
        self.manager.operation_finished.connect(lambda success, message: self.events.append((success, message)))
        self.manager.set_interpreter(str(self.python))
        self.wait()

    def tearDown(self):
        if self.manager.busy:
            self.manager.shutdown()
        if any(item["name"] == "piuma-fixture" for item in self.manager.environment.get("packages", [])):
            self.manager.uninstall("piuma-fixture")
            self.wait()
        self.manager.shutdown()

    def wait(self):
        wait_for(lambda: not self.manager.busy)

    def test_inventory_and_user_site(self):
        self.assertTrue(self.manager.environment["is_venv"])
        self.assertTrue(self.manager.environment["pip"])
        self.assertFalse(self.manager.environment["user_site"])
        self.assertEqual(Path(self.manager.environment["executable"]), self.python)
        self.assertFalse(self.manager.install("requests", user=True))
        self.assertIn("user-site", self.events[-1][1])

    def test_local_wheel_install_upgrade_and_uninstall(self):
        self.assertTrue(self.manager.install_files([str(self.wheel)]))
        self.wait()
        installed = {item["name"]: item["version"] for item in self.manager.environment["packages"]}
        self.assertEqual(installed["piuma-fixture"], "1.0.0")
        output = subprocess.check_output([str(self.python), "-c", "import piuma_fixture; print(piuma_fixture.VALUE)"], text=True)
        self.assertEqual(output.strip(), "1.0.0")
        self.assertTrue(self.manager.install_files([str(self.wheel_v2)]))
        self.wait()
        installed = {item["name"]: item["version"] for item in self.manager.environment["packages"]}
        self.assertEqual(installed["piuma-fixture"], "2.0.0")
        self.assertTrue(self.manager.uninstall("piuma-fixture"))
        self.wait()
        self.assertNotIn("piuma-fixture", {item["name"] for item in self.manager.environment["packages"]})
        self.assertIsNone(importlib.util.find_spec("piuma_fixture"))

    def test_requirements_file_install(self):
        requirements = self.root / "requirements.txt"
        requirements.write_text(str(self.wheel) + "\n", encoding="utf-8")
        self.assertTrue(self.manager.install_requirements(str(requirements)))
        self.wait()
        self.assertIn("piuma-fixture", {item["name"] for item in self.manager.environment["packages"]})

    def test_invalid_input_never_starts_pip(self):
        with patch.object(self.manager.runner, "start_command") as start:
            self.assertFalse(self.manager.install("--target /tmp"))
            self.assertFalse(self.manager.uninstall("x; echo y"))
            start.assert_not_called()

    def test_failed_install_keeps_inventory(self):
        broken = self.root / "broken-1.0-py3-none-any.whl"
        broken.write_bytes(b"not a wheel")
        self.assertTrue(self.manager.install_files([str(broken)]))
        self.wait()
        self.assertTrue(any(not success for success, _ in self.events))
        self.assertTrue(self.manager.environment["pip"])

    def test_busy_operations_do_not_overlap(self):
        self.assertTrue(self.manager.refresh())
        self.assertFalse(self.manager.install_files([str(self.wheel)]))
        self.wait()

    def test_bootstrap_pip_in_an_environment_without_pip(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "environment"
            venv.EnvBuilder(with_pip=False).create(target)
            python = target / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            self.manager.set_interpreter(str(python))
            self.wait()
            self.assertFalse(self.manager.environment["pip"])
            self.assertTrue(self.manager.install_pip())
            self.wait()
            self.assertTrue(self.manager.environment["pip"])
            self.manager.shutdown()
            self.manager.interpreter = str(self.python)

    def test_create_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            self.manager.workspace = Path(directory)
            created = []
            self.manager.environment_created.connect(created.append)
            self.assertTrue(self.manager.create_environment())
            self.wait()
            self.assertEqual(len(created), 1)
            self.assertTrue(Path(created[0]).is_file())
            self.assertTrue(self.manager.environment["is_venv"])
            self.assertTrue(self.manager.environment["pip"])
            self.assertFalse(self.manager.create_environment())
            self.manager.shutdown()
            self.manager.interpreter = str(self.python)


class PackageWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.settings = Settings(backend=QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat))
        self.window = MainWindow("test", self.settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.packages_view.shutdown()
        self.window.run_panel.shutdown()
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
            self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.directory.cleanup()

    def open_packages(self):
        self.window.open_packages()
        view = self.window.packages_view
        wait_for(lambda: not view.manager.busy)
        return view

    def test_navigation_inventory_and_filter(self):
        view = self.open_packages()
        self.assertIs(self.window.workspace.currentWidget(), view)
        self.assertTrue(self.window.sidebar.activity_bar.packages.isChecked())
        self.assertGreater(view.table.rowCount(), 0)
        self.assertTrue(self.window.run_panel.toolbar.isHidden())
        view.filter.setText("not-an-installed-package")
        self.assertTrue(all(view.table.isRowHidden(row) for row in range(view.table.rowCount())))
        self.window.close_file()
        self.assertIs(self.window.workspace.currentWidget(), self.window.welcome)

    def test_lookup_result_and_direct_install_without_lookup(self):
        view = self.open_packages()
        result = {"name": "requests", "version": "2.32.3", "summary": "HTTP library", "requirement": "requests==2.32.3"}
        view._package_found(result)
        self.assertFalse(view.result.isHidden())
        self.assertIn("2.32.3", view.result_version.text())
        with patch.object(view.manager, "install", return_value=True) as install:
            view.search.setText("requests==2.32.3")
            view.install_entered_requirement()
            self.assertEqual(install.call_args.args[0], "requests==2.32.3")
        view._lookup_failed("Network unavailable")
        self.assertTrue(view.install_entered.isEnabled())

    def test_export_requirements_and_uninstall_cancel(self):
        view = self.open_packages()
        target = self.root / "requirements.txt"
        with patch("gui.views.packages.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            view.export_requirements()
        self.assertIn("==", target.read_text())
        view.table.selectRow(0)
        with patch("gui.views.packages.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel), patch.object(view.manager, "uninstall") as uninstall:
            view.uninstall_selected()
            uninstall.assert_not_called()

    def test_create_environment_switches_runner_and_package_target(self):
        self.window.sidebar.set_folder(self.root)
        view = self.open_packages()
        view.create_venv.click()
        wait_for(lambda: not view.manager.busy and view.manager.environment.get("is_venv"))
        expected = self.root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        self.assertEqual(self.window.run_panel.interpreters.currentData(), str(expected))
        self.assertEqual(view.manager.interpreter, str(expected))
        self.assertFalse(view.user_install.isChecked())
        self.assertFalse(view.user_install.isEnabled())
        self.assertTrue(view.manager.environment["pip"])

    def test_environment_busy_locks_run_controls(self):
        view = self.open_packages()
        view._busy_changed(True)
        self.assertFalse(self.window.run_panel.interpreters.isEnabled())
        self.assertTrue(self.window.run_panel.environment_busy)
        view._busy_changed(False)
        self.assertFalse(self.window.run_panel.environment_busy)


if __name__ == "__main__":
    unittest.main()
