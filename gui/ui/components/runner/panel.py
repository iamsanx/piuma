import hashlib
import platform
import time
from pathlib import Path

from PySide6.QtCore import QProcess, QThreadPool, QTimer, QSize, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QSplitter, QVBoxLayout, QWidget,
)

from core.execution import ScriptRunner
from core.interpreter import current_interpreter
from gui.ui.icons.svg import load_icon
from .console import RunConsole, tool_button
from .interpreters import InterpreterScan


class RunPanel(QWidget):
    run_requested = Signal()
    file_requested = Signal(str, int)
    interpreters_changed = Signal()

    def __init__(self, workspace, settings, folder, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.folder = Path(folder)
        self.target = None
        self.target_name = None
        self._scan_generation = 0
        self.environment_busy = False
        self.editor_tools_visible = True
        self._scan = None
        self._pending_interpreters = None
        self.runner = ScriptRunner(self)
        self.runner.output.connect(self._output)
        self.runner.running_changed.connect(self._running_changed)
        self.runner.finished.connect(self._finished)
        self.runner.failed.connect(self._failed)
        self.runner.stopping.connect(self._stopping)
        self.console = RunConsole()
        self.console.hide_requested.connect(self.toggle_output)
        self.console.input_submitted.connect(self._send_input)
        self.console.eof_requested.connect(self._close_input)
        self.console.output.file_requested.connect(self.file_requested)

        self.toolbar = QFrame()
        self.toolbar.setObjectName("RunToolbar")
        self.toolbar.setFixedHeight(44)
        self.interpreters = QComboBox()
        self.interpreters.setObjectName("RunInterpreter")
        self.interpreters.setMinimumWidth(180)
        self.interpreters.setMaximumWidth(270)
        self.interpreters.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.interpreters.setMinimumContentsLength(18)
        self.interpreters.setAccessibleName("Python interpreter")
        self.interpreters.currentIndexChanged.connect(self._interpreter_selected)
        self.target_label = QLabel()
        self.target_label.setObjectName("RunTarget")
        self.target_label.setTextFormat(Qt.TextFormat.PlainText)
        self.target_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.run_button = QPushButton("Run file")
        self.run_button.setObjectName("RunButton")
        self.run_button.setIcon(load_icon("play.svg", "#211C2B"))
        self.run_button.setIconSize(QSize(14, 14))
        self.run_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_button.setToolTip("Save and run Python file · F5")
        self.run_button.clicked.connect(self.run_requested)
        self.stop_button = tool_button("stop.svg", "Stop program · Shift+F5")
        self.stop_button.setObjectName("RunStopButton")
        self.stop_button.setIcon(load_icon("stop.svg", "#E58F9B"))
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.runner.stop)
        self.output_button = tool_button("terminal.svg", "Toggle output · Ctrl+J")
        self.output_button.setCheckable(True)
        self.output_button.clicked.connect(self.toggle_output)
        options = tool_button("sliders.svg", "Run options")
        options.setCheckable(True)
        options.toggled.connect(self._toggle_options)
        toolbar_layout = QHBoxLayout(self.toolbar)
        toolbar_layout.setContentsMargins(12, 0, 10, 0)
        toolbar_layout.setSpacing(8)
        toolbar_layout.addWidget(self.interpreters)
        toolbar_layout.addWidget(self.target_label, 1)
        toolbar_layout.addWidget(options)
        toolbar_layout.addWidget(self.output_button)
        toolbar_layout.addWidget(self.stop_button)
        toolbar_layout.addWidget(self.run_button)

        self.options = QFrame()
        self.options.setObjectName("RunOptions")
        arguments_label = QLabel("Arguments")
        arguments_label.setObjectName("RunOptionLabel")
        self.arguments = QLineEdit()
        self.arguments.setObjectName("RunArguments")
        self.arguments.setPlaceholderText('e.g. --name "Piuma"')
        self.arguments.setAccessibleName("Program arguments")
        self.arguments.editingFinished.connect(self._save_arguments)
        cwd_label = QLabel("Run from")
        cwd_label.setObjectName("RunOptionLabel")
        self.working_directory = QComboBox()
        self.working_directory.setObjectName("RunWorkingDirectory")
        self.working_directory.addItem("Workspace folder", "workspace")
        self.working_directory.addItem("Script folder", "script")
        self.working_directory.setCurrentIndex(self.working_directory.findData(settings.values["run_working_directory"]))
        self.working_directory.currentIndexChanged.connect(
            lambda index: settings.set("run_working_directory", self.working_directory.itemData(index))
        )
        self.settings.changed.connect(self._setting_changed)
        options_layout = QHBoxLayout(self.options)
        options_layout.setContentsMargins(14, 8, 12, 10)
        options_layout.setSpacing(12)
        options_layout.addWidget(arguments_label)
        options_layout.addWidget(self.arguments, 1)
        options_layout.addWidget(cwd_label)
        options_layout.addWidget(self.working_directory)
        self.options.hide()

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setHandleWidth(3)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(workspace)
        self.splitter.addWidget(self.console)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        self.console.hide()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.options)
        layout.addWidget(self.splitter, 1)
        self.elapsed_timer = QTimer(self)
        self.elapsed_timer.setInterval(100)
        self.elapsed_timer.timeout.connect(self._update_elapsed)
        self.toolbar.hide()
        self.set_workspace(folder)

    def _key(self, name):
        digest = hashlib.sha256(str(self.folder).encode("utf-8")).hexdigest()[:16]
        return f"run/{digest}/{name}"

    def set_workspace(self, folder) -> None:
        if self._scan is not None:
            self._scan.cancel()
        self.folder = Path(folder)
        self._scan_generation += 1
        self._pending_interpreters = None
        self.arguments.setText(self.settings.backend.value(self._key("arguments"), "", type=str))
        self._fill_interpreters([(f"Python {platform.python_version()}", current_interpreter())])
        self._scan = InterpreterScan(self.folder, self._scan_generation)
        self._scan.signals.finished.connect(self._interpreters_found)
        self.destroyed.connect(self._scan.cancel)
        QThreadPool.globalInstance().start(self._scan)

    @Slot(int, object)
    def _interpreters_found(self, generation, interpreters):
        if generation != self._scan_generation:
            return
        if self.runner.running:
            self._pending_interpreters = interpreters
        else:
            self._fill_interpreters(interpreters)

    def _fill_interpreters(self, interpreters):
        saved = self.settings.backend.value(self._key("interpreter"), "", type=str)
        self.interpreters.blockSignals(True)
        self.interpreters.clear()
        for version, path in interpreters:
            name = version
            for folder in (".venv", "venv", "env"):
                if self.folder / folder in Path(path).parents:
                    name += f" · {folder}"
                    break
            self.interpreters.addItem(name, path)
            self.interpreters.setItemData(self.interpreters.count() - 1, path, Qt.ItemDataRole.ToolTipRole)
        if saved and self.interpreters.findData(saved) < 0 and Path(saved).is_file():
            self.interpreters.addItem(f"Custom Python · {Path(saved).parent.name}", saved)
        self.interpreters.addItem("Choose interpreter...", None)
        index = self.interpreters.findData(saved) if saved else 0
        self.interpreters.setCurrentIndex(max(0, index))
        self.interpreters.blockSignals(False)
        self.interpreters.setToolTip(self.interpreters.currentData() or "Choose a Python interpreter")
        self._update_controls()
        self.interpreters_changed.emit()

    def select_interpreter(self, path, label=None):
        index = self.interpreters.findData(path)
        self.interpreters.blockSignals(True)
        if index < 0:
            self.interpreters.insertItem(0, label or f"Custom Python · {Path(path).parent.name}", path)
            index = 0
        self.interpreters.setCurrentIndex(index)
        self.interpreters.blockSignals(False)
        self._interpreter_selected(index)

    def _interpreter_selected(self, index):
        path = self.interpreters.itemData(index)
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Select Python interpreter")
            if not path:
                self.interpreters.setCurrentIndex(0)
                return
            self.interpreters.blockSignals(True)
            self.interpreters.insertItem(0, f"Custom Python · {Path(path).parent.name}", path)
            self.interpreters.setCurrentIndex(0)
            self.interpreters.blockSignals(False)
        self.settings.backend.setValue(self._key("interpreter"), path)
        self.settings.backend.sync()
        self.interpreters.setToolTip(path)
        self._update_controls()
        self.interpreters_changed.emit()

    def _save_arguments(self):
        self.settings.backend.setValue(self._key("arguments"), self.arguments.text())
        self.settings.backend.sync()

    def _setting_changed(self, key, value):
        if key == "run_working_directory":
            self.working_directory.blockSignals(True)
            self.working_directory.setCurrentIndex(self.working_directory.findData(value))
            self.working_directory.blockSignals(False)

    def set_target(self, path, name) -> None:
        self.target = Path(path) if path else None
        self.target_name = name
        self.target_label.setToolTip(str(path) if path else name or "")
        self._update_controls()

    def set_environment_busy(self, busy):
        self.environment_busy = busy
        self._update_controls()

    def set_editor_tools_visible(self, visible):
        self.editor_tools_visible = visible
        if not visible:
            self.options.hide()
        self._update_controls()

    def _update_controls(self):
        supported = self.target_name is not None and (self.target is None or self.target.suffix.lower() in {".py", ".pyw"})
        self.run_button.setEnabled(supported and bool(self.interpreters.currentData()) and not self.runner.running and not self.environment_busy)
        self.interpreters.setEnabled(not self.runner.running and not self.environment_busy)
        self.arguments.setEnabled(not self.runner.running)
        self.working_directory.setEnabled(not self.runner.running)
        self.stop_button.setEnabled(self.runner.running)
        if not self.runner.running:
            self.target_label.setText(self.target_name or "")
        self.toolbar.setVisible(self.editor_tools_visible and (self.target_name is not None or self.runner.running or not self.console.isHidden()))

    def _toggle_options(self, checked):
        self.options.setVisible(checked)

    def show_output(self):
        was_hidden = self.console.isHidden()
        self.console.show()
        self.output_button.setChecked(True)
        if was_hidden:
            height = max(400, self.splitter.height())
            self.splitter.setSizes([int(height * 0.62), int(height * 0.38)])
        self.toolbar.setVisible(self.editor_tools_visible)

    def toggle_output(self):
        if self.console.isHidden():
            self.show_output()
        else:
            self.console.hide()
            self.output_button.setChecked(False)
            self._update_controls()

    def run_file(self, path: Path) -> bool:
        if self.runner.running or self.environment_busy:
            return False
        interpreter = self.interpreters.currentData()
        if not interpreter:
            self.show_output()
            self._failed("Choose a Python interpreter before running.")
            return False
        self._save_arguments()
        if self.settings.values["clear_output_on_run"]:
            self.console.output.clear()
        elif self.console.output.toPlainText():
            self.console.output.append_output("\n", "meta")
        self.console.file_label.setText(path.name)
        cwd = self.folder if self.settings.values["run_working_directory"] == "workspace" else path.parent
        self.console.output.cwd = cwd
        self.console.file_label.setToolTip(str(path))
        self.working_directory.setToolTip(str(cwd))
        self.show_output()
        arguments = QProcess.splitCommand(self.arguments.text())
        command = " ".join(["python", path.name, *arguments])
        self.console.output.append_output(f"› {command}\n\n", "meta")
        self.target_label.setText(path.name)
        return self.runner.start(interpreter, path, cwd, arguments)

    def _output(self, text, channel):
        self.console.output.append_output(text, channel)

    def _running_changed(self, running):
        self.console.input_row.setVisible(running)
        self.console.input.clear()
        self.console.input.setEnabled(running)
        self.console.input.setPlaceholderText("Send input to the running program...")
        if running:
            self.elapsed_timer.start()
            self._update_elapsed()
        else:
            self.elapsed_timer.stop()
            if self._pending_interpreters is not None:
                self._fill_interpreters(self._pending_interpreters)
                self._pending_interpreters = None
        self._update_controls()

    def _update_elapsed(self):
        elapsed = time.monotonic() - self.runner.started_at
        self.console.set_status(f"Running · {elapsed:.1f}s", "running")

    def _stopping(self):
        self.elapsed_timer.stop()
        self.console.set_status("Stopping...", "stopped")

    def _finished(self, code, status, duration):
        if status == "stopped":
            text = f"Stopped · {duration:.2f}s"
        elif status == "success":
            text = f"Finished · {duration:.2f}s"
        else:
            text = f"Exit {code} · {duration:.2f}s"
        self.console.set_status(text, status)

    def _failed(self, message):
        self.console.set_status("Failed to start", "error")
        self.console.output.append_output(f"Unable to start Python: {message}\n", "stderr")
        self._update_controls()

    def _send_input(self, text):
        if self.runner.send_input(text):
            self.console.output.append_output(text + "\n", "input")
            self.console.input.clear()

    def _close_input(self):
        self.runner.close_input()
        self.console.input.setEnabled(False)
        self.console.input.setPlaceholderText("Input closed")

    def shutdown(self):
        self.elapsed_timer.stop()
        if self._scan is not None:
            self._scan.cancel()
        self.runner.shutdown()
