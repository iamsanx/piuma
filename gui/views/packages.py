from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from core.packages import PackageManager, canonical_name
from gui.ui.components.packages.index import PackageIndex
from gui.ui.components.runner.console import tool_button
from gui.ui.components.runner.output import RunOutput


class PackagesView(QWidget):
    close_requested = Signal()

    def __init__(self, run_panel, parent=None):
        super().__init__(parent)
        self.run_panel = run_panel
        self.manager = PackageManager(self)
        self.index = PackageIndex(self)
        self._active = False
        self._pending_interpreter = False
        self._result = None
        self._installed = {}
        self._refresh_status = None
        self.setObjectName("PackagesView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.manager.workspace = run_panel.folder
        self.manager.log.connect(self._log)
        self.manager.inventory_ready.connect(self._inventory_ready)
        self.manager.busy_changed.connect(self._busy_changed)
        self.manager.operation_finished.connect(self._operation_finished)
        self.manager.environment_created.connect(self._environment_created)
        self.index.found.connect(self._package_found)
        self.index.failed.connect(self._lookup_failed)
        run_panel.interpreters_changed.connect(self.sync_interpreters)
        run_panel.runner.running_changed.connect(self._runner_changed)

        title = QLabel("Packages")
        title.setObjectName("PackagesTitle")
        back = QPushButton("Back to editor")
        back.setObjectName("PackagesSecondary")
        back.clicked.connect(self.close_requested)
        heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        heading.addWidget(back)
        subtitle = QLabel("Install and manage dependencies without leaving Piuma.")
        subtitle.setObjectName("PackagesSubtitle")
        subtitle.setWordWrap(True)

        environment = QFrame()
        environment.setObjectName("PackageEnvironment")
        self.interpreters = QComboBox()
        self.interpreters.setObjectName("PackageInterpreter")
        self.interpreters.setMinimumWidth(180)
        self.interpreters.setAccessibleName("Package interpreter")
        self.interpreters.currentIndexChanged.connect(self._interpreter_selected)
        self.environment_label = QLabel("Select a Python environment")
        self.environment_label.setObjectName("PackageEnvironmentLabel")
        self.refresh = tool_button("refresh.svg", "Refresh installed packages")
        self.refresh.clicked.connect(self.manager.refresh)
        self.create_venv = QPushButton("Create .venv")
        self.create_venv.setObjectName("PackagesSecondary")
        self.create_venv.clicked.connect(self.manager.create_environment)
        self.setup_pip = QPushButton("Install pip")
        self.setup_pip.setObjectName("PackagesSecondary")
        self.setup_pip.clicked.connect(lambda: self.manager.install_pip(self.user_install.isChecked()))
        self.setup_pip.hide()
        environment_layout = QHBoxLayout(environment)
        environment_layout.setContentsMargins(12, 10, 12, 10)
        environment_layout.setSpacing(12)
        environment_layout.addWidget(self.interpreters, 1)
        environment_layout.addWidget(self.environment_label)
        environment_layout.addWidget(self.refresh)
        environment_layout.addWidget(self.setup_pip)
        environment_layout.addWidget(self.create_venv)

        self.search = QLineEdit()
        self.search.setObjectName("PackageSearch")
        self.search.setPlaceholderText("Package name or version, e.g. requests==2.32.3")
        self.search.setAccessibleName("Find a package by name")
        self.search.returnPressed.connect(self.lookup)
        self.find = QPushButton("Find package")
        self.find.setObjectName("PackagesSecondary")
        self.find.clicked.connect(self.lookup)
        self.install_entered = QPushButton("Install")
        self.install_entered.setObjectName("PackagesPrimary")
        self.install_entered.clicked.connect(self.install_entered_requirement)
        self.files = QToolButton()
        self.files.setObjectName("PackageFileMenu")
        self.files.setText("From file")
        self.files.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        file_menu = QMenu(self.files)
        file_menu.addAction("Install requirements.txt...", self.import_requirements)
        file_menu.addAction("Install local package...", self.install_local)
        file_menu.addSeparator()
        file_menu.addAction("Export requirements.txt...", self.export_requirements)
        self.files.setMenu(file_menu)
        search_layout = QHBoxLayout()
        search_layout.setSpacing(10)
        search_layout.addWidget(self.search, 1)
        search_layout.addWidget(self.find)
        search_layout.addWidget(self.install_entered)
        search_layout.addWidget(self.files)
        self.search_message = QLabel("Find packages by their exact PyPI name, or install a local distribution.")
        self.search_message.setObjectName("PackageSearchMessage")
        self.search_message.setWordWrap(True)
        self.search_message.setTextFormat(Qt.TextFormat.PlainText)

        self.result = QFrame()
        self.result.setObjectName("PackageResult")
        self.result_name = QLabel()
        self.result_name.setObjectName("PackageResultName")
        self.result_name.setTextFormat(Qt.TextFormat.PlainText)
        self.result_version = QLabel()
        self.result_version.setObjectName("PackageVersion")
        self.result_summary = QLabel()
        self.result_summary.setObjectName("PackageSummary")
        self.result_summary.setWordWrap(True)
        self.result_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.install = QPushButton("Install")
        self.install.setObjectName("PackagesPrimary")
        self.install.clicked.connect(self.install_result)
        result_heading = QHBoxLayout()
        result_heading.addWidget(self.result_name)
        result_heading.addWidget(self.result_version)
        result_heading.addStretch()
        result_heading.addWidget(self.install)
        dismiss = tool_button("close.svg", "Dismiss package details")
        dismiss.clicked.connect(self.result.hide)
        result_heading.addWidget(dismiss)
        result_layout = QVBoxLayout(self.result)
        result_layout.setContentsMargins(16, 14, 16, 14)
        result_layout.setSpacing(8)
        result_layout.addLayout(result_heading)
        result_layout.addWidget(self.result_summary)
        self.result.hide()

        self.user_install = QCheckBox("Install for current user")
        self.user_install.setToolTip("Use the user site-packages folder instead of changing the base Python installation.")
        self.user_install.setChecked(True)
        self.user_install.setObjectName("PackageUserInstall")
        self.count = QLabel("INSTALLED")
        self.count.setObjectName("PackageSection")
        self.filter = QLineEdit()
        self.filter.setObjectName("PackageFilter")
        self.filter.setPlaceholderText("Filter installed packages...")
        self.filter.setAccessibleName("Filter installed packages")
        self.filter.textChanged.connect(self.filter_packages)
        self.upgrade = QPushButton("Upgrade")
        self.upgrade.setObjectName("PackagesSecondary")
        self.upgrade.clicked.connect(self.upgrade_selected)
        self.uninstall = QPushButton("Uninstall")
        self.uninstall.setObjectName("PackagesDanger")
        self.uninstall.clicked.connect(self.uninstall_selected)
        list_heading = QHBoxLayout()
        list_heading.addWidget(self.count)
        list_heading.addStretch()
        list_heading.addWidget(self.user_install)
        list_heading.addWidget(self.upgrade)
        list_heading.addWidget(self.uninstall)
        self.table = QTableWidget(0, 2)
        self.table.setObjectName("PackageTable")
        self.table.setHorizontalHeaderLabels(["Package", "Version"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._update_controls)
        installed = QWidget()
        installed_layout = QVBoxLayout(installed)
        installed_layout.setContentsMargins(0, 0, 0, 0)
        installed_layout.setSpacing(10)
        installed_layout.addLayout(list_heading)
        installed_layout.addWidget(self.filter)
        installed_layout.addWidget(self.table)

        activity = QWidget()
        activity_layout = QVBoxLayout(activity)
        activity_layout.setContentsMargins(0, 12, 0, 0)
        activity_layout.setSpacing(8)
        activity_heading = QHBoxLayout()
        activity_title = QLabel("ACTIVITY")
        activity_title.setObjectName("PackageSection")
        self.status = QLabel("Ready")
        self.status.setObjectName("RunBadge")
        self.status.setFixedHeight(24)
        self.cancel = QPushButton("Cancel operation")
        self.cancel.setObjectName("PackagesSecondary")
        self.cancel.clicked.connect(self.manager.cancel)
        self.cancel.hide()
        activity_heading.addWidget(activity_title)
        activity_heading.addStretch()
        activity_heading.addWidget(self.status)
        activity_heading.addWidget(self.cancel)
        self.log = RunOutput()
        self.log.setObjectName("PackageLog")
        self.log.setPlaceholderText("Installation details and errors will appear here.")
        activity_layout.addLayout(activity_heading)
        activity_layout.addWidget(self.log)
        split = QSplitter(Qt.Orientation.Vertical)
        split.setHandleWidth(3)
        split.addWidget(installed)
        split.addWidget(activity)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setChildrenCollapsible(False)
        installed.setMinimumHeight(140)
        activity.setMinimumHeight(100)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 20)
        layout.setSpacing(12)
        layout.addLayout(heading)
        layout.addWidget(subtitle)
        layout.addWidget(environment)
        layout.addLayout(search_layout)
        layout.addWidget(self.search_message)
        layout.addWidget(self.result)
        layout.addWidget(split, 1)
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sync_interpreters()
        self._update_controls()

    def activate(self):
        self._active = True
        self.sync_interpreters()
        if self.manager.interpreter and not self.manager.environment and not self.manager.busy:
            self.manager.refresh()
        self.search.setFocus()

    def sync_interpreters(self):
        if self.manager.busy:
            self._pending_interpreter = True
            return
        source = self.run_panel.interpreters
        self.interpreters.blockSignals(True)
        self.interpreters.clear()
        for index in range(source.count()):
            self.interpreters.addItem(source.itemText(index), source.itemData(index))
        self.interpreters.setCurrentIndex(source.currentIndex())
        self.interpreters.blockSignals(False)
        path = source.currentData()
        self.interpreters.setToolTip(path or "Choose a Python interpreter")
        self.manager.workspace = self.run_panel.folder
        if path and path != self.manager.interpreter:
            self._installed = {}
            self.table.setRowCount(0)
            if self._active:
                self.manager.set_interpreter(path)
            else:
                self.manager.interpreter = path
                self.manager.environment = {}
        self._update_controls()

    def _interpreter_selected(self, index):
        self.run_panel.interpreters.setCurrentIndex(index)

    def _environment_created(self, path):
        self.run_panel.select_interpreter(path, "Python · workspace .venv")

    def _runner_changed(self, running):
        self._update_controls()

    def _inventory_ready(self, environment):
        self.environment_label.setText("Virtual env" if environment["is_venv"] else "Base Python")
        self.environment_label.setToolTip(environment["executable"])
        self._installed = {canonical_name(item["name"]): item for item in environment["packages"]}
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(environment["packages"]))
        for row, item in enumerate(environment["packages"]):
            self.table.setItem(row, 0, QTableWidgetItem(item["name"]))
            self.table.setItem(row, 1, QTableWidgetItem(item["version"]))
        self.table.setSortingEnabled(True)
        self.table.sortItems(0, Qt.SortOrder.AscendingOrder)
        self.count.setText(f"INSTALLED · {len(environment['packages'])}")
        self.user_install.setChecked(not environment["is_venv"] and environment["user_site"])
        self.setup_pip.setVisible(not environment["pip"])
        self.filter_packages(self.filter.text())
        self._update_controls()

    def _busy_changed(self, busy):
        self.run_panel.set_environment_busy(busy)
        self.cancel.setVisible(busy)
        if busy:
            if self.manager.operation == "refresh":
                self._refresh_status = (self.status.text(), self.status.property("state"))
            self.status.setText("Loading..." if self.manager.operation == "refresh" else "Working...")
            self._status_style("running")
        self._update_controls()
        if not busy and self._pending_interpreter:
            self._pending_interpreter = False
            self.sync_interpreters()

    def _operation_finished(self, success, message):
        if self.manager.operation != "refresh" or not success:
            self.status.setText("Completed" if success else "Failed")
            self._status_style("success" if success else "error")
        elif self.status.text() == "Loading...":
            previous = self._refresh_status
            if previous and previous[0] in {"Completed", "Failed"}:
                self.status.setText(previous[0])
                self._status_style(previous[1])
            else:
                self.status.setText("Ready")
                self._status_style("idle")
        if not success:
            self._log(message + "\n", "stderr")
        self._update_controls()

    def _status_style(self, state):
        self.status.setProperty("state", state)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _log(self, text, channel):
        self.log.append_output(text, channel)

    def lookup(self):
        self._result = None
        self.result.hide()
        self.search_message.setText("Searching PyPI...")
        self.find.setEnabled(False)
        self.index.lookup(self.search.text())

    def _package_found(self, result):
        self._result = result
        self.result_name.setText(result["name"])
        self.result_version.setText(f"Latest on PyPI · {result['version']}")
        self.result_summary.setText(result["summary"])
        self.search_message.setText(f"Install {result['requirement']} in the selected Python environment.")
        self.result.show()
        self.find.setEnabled(True)
        self._update_controls()

    def _lookup_failed(self, message):
        self.search_message.setText(message)
        self.find.setEnabled(True)

    def install_entered_requirement(self):
        self.manager.install(self.search.text(), self.user_install.isChecked(), upgrade=True)

    def install_result(self):
        if self._result:
            installed = canonical_name(self._result["name"]) in self._installed
            self.manager.install(self._result["requirement"], self.user_install.isChecked(), upgrade=installed)

    def selected_package(self):
        row = self.table.currentRow()
        return self.table.item(row, 0).text() if row >= 0 and self.table.item(row, 0) else None

    def upgrade_selected(self):
        name = self.selected_package()
        if name:
            self.manager.install(name, self.user_install.isChecked(), upgrade=True)

    def uninstall_selected(self):
        name = self.selected_package()
        if not name:
            return
        answer = QMessageBox.question(
            self, "Uninstall package", f"Uninstall {name} from the selected Python environment?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.manager.uninstall(name)

    def filter_packages(self, text):
        query = text.strip().lower()
        for row in range(self.table.rowCount()):
            self.table.setRowHidden(row, query not in self.table.item(row, 0).text().lower())

    def _update_controls(self):
        idle = not self.manager.busy and not self.run_panel.runner.running
        pip = bool(self.manager.environment.get("pip"))
        self.interpreters.setEnabled(idle)
        self.refresh.setEnabled(idle and bool(self.manager.interpreter))
        self.create_venv.setEnabled(idle and bool(self.manager.interpreter) and not (self.run_panel.folder / ".venv").exists())
        self.setup_pip.setEnabled(idle and bool(self.manager.environment))
        self.user_install.setEnabled(idle and not self.manager.environment.get("is_venv") and self.manager.environment.get("user_site", False))
        self.upgrade.setEnabled(idle and pip and bool(self.selected_package()))
        self.uninstall.setEnabled(idle and pip and bool(self.selected_package()))
        self.files.setEnabled(idle and pip)
        self.install_entered.setEnabled(idle and pip)
        self.install.setEnabled(idle and pip and self._result is not None)
        if self._result:
            installed = self._installed.get(canonical_name(self._result["name"]))
            constrained = any(char in self._result["requirement"] for char in "=<>~!")
            self.install.setText("Install version" if constrained else ("Upgrade" if installed else "Install"))

    def import_requirements(self):
        path, _ = QFileDialog.getOpenFileName(self, "Install requirements", str(self.run_panel.folder), "Requirements (*.txt *.in);;All files (*)")
        if path:
            self.manager.install_requirements(path, self.user_install.isChecked())

    def install_local(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Install local packages", str(self.run_panel.folder), "Python distributions (*.whl *.tar.gz *.zip);;All files (*)")
        if paths:
            self.manager.install_files(paths, self.user_install.isChecked())

    def export_requirements(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export requirements", str(self.run_panel.folder / "requirements.txt"), "Requirements (*.txt)")
        if path:
            text = "".join(f"{item['name']}=={item['version']}\n" for item in sorted(self._installed.values(), key=lambda item: item['name'].lower()))
            try:
                Path(path).write_text(text, encoding="utf-8")
                self._log(f"Exported {len(self._installed)} packages to {path}\n", "meta")
            except OSError as error:
                self._log(str(error) + "\n", "stderr")

    def shutdown(self):
        self.index.cancel()
        self.manager.shutdown()
