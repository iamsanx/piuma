import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from core.execution import ScriptRunner


ENVIRONMENT_PROBE = """
import importlib.metadata, importlib.util, json, pathlib, re, site, sys, sysconfig
packages = {}
for distribution in importlib.metadata.distributions():
    name = distribution.metadata.get('Name')
    if name:
        packages[re.sub(r'[-_.]+', '-', name).lower()] = {'name': name, 'version': distribution.version}
print(json.dumps({
    'executable': sys.executable,
    'version': sys.version.split()[0],
    'is_venv': sys.prefix != sys.base_prefix,
    'user_site': bool(site.ENABLE_USER_SITE),
    'pip': importlib.util.find_spec('pip') is not None,
    'managed': (pathlib.Path(sysconfig.get_path('stdlib')) / 'EXTERNALLY-MANAGED').exists(),
    'packages': sorted(packages.values(), key=lambda item: item['name'].lower()),
}))
"""


@dataclass(frozen=True)
class PackageRequirement:
    name: str
    value: str

    def __str__(self):
        return self.value


def package_requirement(text: str) -> PackageRequirement:
    text = text.strip()
    name = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
    extras = r"(?:\[[A-Za-z0-9._-]+(?:,[A-Za-z0-9._-]+)*\])?"
    version = r"(?:===|==|!=|~=|<=|>=|<|>)\s*[A-Za-z0-9.*+!_-]+"
    pattern = rf"(?P<name>{name}){extras}(?:\s*{version}(?:\s*,\s*{version})*)?"
    match = re.fullmatch(pattern, text)
    if not match or "\n" in text or "\r" in text:
        raise ValueError("Enter a package name with an optional version, such as requests==2.32.3.")
    return PackageRequirement(match["name"], text)


def canonical_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


class PackageManager(QObject):
    busy_changed = Signal(bool)
    inventory_ready = Signal(object)
    log = Signal(str, str)
    operation_finished = Signal(bool, str)
    environment_created = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.interpreter = ""
        self.workspace = Path.cwd()
        self.environment = {}
        self.busy = False
        self.operation = ""
        self.runner = ScriptRunner(self)
        self.runner.output.connect(self._output)
        self.runner.finished.connect(self._finished)
        self.runner.failed.connect(self._failed)
        self._stdout = ""
        self._stderr = ""
        self._label = ""
        self._new_environment = None

    def set_interpreter(self, interpreter: str) -> bool:
        if self.busy:
            return False
        self.interpreter = interpreter
        self.environment = {}
        return self.refresh()

    def _start(self, operation: str, arguments: list[str], label: str) -> bool:
        if self.busy or not self.interpreter:
            return False
        self.operation = operation
        self._label = label
        self._stdout = ""
        self._stderr = ""
        self.busy = True
        self.busy_changed.emit(True)
        if operation != "refresh":
            self.log.emit(f"\n› {label}\n\n", "meta")
        return self.runner.start_command(self.interpreter, arguments, self.workspace)

    def refresh(self) -> bool:
        return self._start("refresh", ["-c", ENVIRONMENT_PROBE], "Loading environment")

    def _pip(self, arguments: list[str], label: str, user: bool = False) -> bool:
        if not self.environment.get("pip"):
            self.operation_finished.emit(False, "pip is not available in this interpreter. Use Install pip first.")
            return False
        if user and (self.environment.get("is_venv") or not self.environment.get("user_site")):
            self.operation_finished.emit(False, "This interpreter does not support user-site installations.")
            return False
        command = ["-m", "pip", "--disable-pip-version-check", "--no-color", "--no-input", *arguments]
        if user:
            command.append("--user")
        return self._start("pip", command, label)

    def install(self, text: str, user=False, upgrade=False) -> bool:
        try:
            requirement = package_requirement(text)
        except ValueError as error:
            self.operation_finished.emit(False, str(error))
            return False
        arguments = ["install", "--progress-bar", "off"]
        if upgrade:
            arguments.append("--upgrade")
        arguments.append(str(requirement))
        return self._pip(arguments, f"{'Upgrade' if upgrade else 'Install'} {requirement}", user)

    def uninstall(self, name: str) -> bool:
        try:
            name = package_requirement(name).name
        except ValueError as error:
            self.operation_finished.emit(False, str(error))
            return False
        return self._pip(["uninstall", "--yes", name], f"Uninstall {name}")

    def install_requirements(self, path: str, user=False) -> bool:
        path = Path(path).resolve()
        if not path.is_file():
            self.operation_finished.emit(False, "The requirements file does not exist.")
            return False
        return self._pip(["install", "--progress-bar", "off", "--requirement", str(path)], f"Install {path.name}", user)

    def install_files(self, paths: list[str], user=False) -> bool:
        files = [Path(path).resolve() for path in paths]
        if not files or any(not path.is_file() for path in files):
            self.operation_finished.emit(False, "Select existing Python distribution files.")
            return False
        return self._pip(["install", "--progress-bar", "off", *map(str, files)], "Install local packages", user)

    def install_pip(self, user=False) -> bool:
        arguments = ["-m", "ensurepip", "--upgrade"]
        if user and not self.environment.get("is_venv"):
            arguments.append("--user")
        return self._start("ensurepip", arguments, "Install pip")

    def create_environment(self) -> bool:
        target = self.workspace / ".venv"
        if target.exists():
            self.operation_finished.emit(False, "A .venv already exists. Select its Python interpreter instead.")
            return False
        self._new_environment = target
        return self._start("venv", ["-m", "venv", str(target)], "Create workspace .venv")

    def _output(self, text, channel):
        if self.operation == "refresh":
            if channel == "stdout":
                self._stdout += text
            else:
                self._stderr += text
        else:
            self.log.emit(text, channel)

    def _failed(self, message):
        self.busy = False
        self.busy_changed.emit(False)
        self.log.emit(message + "\n", "stderr")
        self.operation_finished.emit(False, message)

    def _finished(self, code, status, duration):
        operation = self.operation
        success = status == "success"
        message = f"{self._label} {'completed' if success else 'failed'}"
        if status == "stopped":
            message = "Operation cancelled." if operation == "refresh" else "Operation cancelled. Refreshing the installed package list."
        if operation == "refresh":
            if success:
                try:
                    environment = json.loads(self._stdout)
                    if not isinstance(environment.get("packages"), list):
                        raise ValueError("Invalid package inventory")
                    self.environment = environment
                except (ValueError, TypeError, AttributeError):
                    success = False
                    message = "Unable to read the Python environment."
            elif self._stderr:
                self.log.emit(self._stderr, "stderr")
            if success:
                self.inventory_ready.emit(self.environment)
        else:
            self.log.emit(f"\n{message} · {duration:.2f}s\n", "meta" if success else "stderr")
        self.busy = False
        self.busy_changed.emit(False)
        self.operation_finished.emit(success, message)
        if operation == "venv" and success:
            relative = "Scripts/python.exe" if os.name == "nt" else "bin/python"
            self.interpreter = str(self._new_environment / relative)
            self.environment_created.emit(self.interpreter)
        if operation != "refresh" and self.interpreter and not self.busy:
            self.refresh()

    def cancel(self):
        self.runner.stop()

    def shutdown(self):
        self.runner.shutdown()
        self.busy = False
