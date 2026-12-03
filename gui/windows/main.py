from pathlib import Path

from PySide6.QtCore import QDir, QIODevice, QSaveFile, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QToolButton,
)

from core.files import TextFile, encode_text, read_text_file
from core.paths import logos
from core.search import utf16_offsets
from core.version import APP_VERSION
from core.workspace_search import WorkspaceDocument, WorkspaceHit
from gui.ui.components.editor.find import FindReplacePanel
from gui.ui.components.editor.indentation import detect_indentation
from gui.ui.components.editor.tabs import DocumentView, EditorTabs, FileEditor
from gui.ui.components.runner.panel import RunPanel
from gui.ui.images import IMAGE_SUFFIXES
from gui.ui.settings.store import Settings
from gui.ui.state.definitions import DefinitionController
from gui.ui.state.external_files import ExternalFileMonitor
from gui.ui.state.recovery import RecoveryManager
from gui.ui.state.session import clear_session, load_session, save_session
from gui.views.image_preview import ImagePreview
from gui.views.packages import PackagesView
from gui.views.workspace_search import WorkspaceSearchView

from ..views.settings import SettingsView
from ..views.sidebar import PiumaSidebar
from ..views.welcome import WelcomeView


class MainWindow(QMainWindow):
    def __init__(self, version: str = APP_VERSION.display, settings: Settings | None = None) -> None:
        super().__init__()

        self.setWindowTitle("Piuma")
        self.setWindowIcon(QIcon(str(logos("piuma.ico"))))
        self.resize(1280, 720)

        self.settings = settings if settings is not None else Settings(self)
        self.sidebar = PiumaSidebar()
        self.tabs = EditorTabs(self.settings)
        self.welcome = WelcomeView()
        self.workspace = QStackedWidget()
        self.workspace.addWidget(self.welcome)
        self.workspace.addWidget(self.tabs)
        self.settings_view = SettingsView(self.settings)
        self.workspace.addWidget(self.settings_view)
        self.run_panel = RunPanel(self.workspace, self.settings, self.sidebar.model.rootPath())
        self.find_panel = FindReplacePanel(self.tabs)
        self.run_panel.layout().insertWidget(2, self.find_panel)
        self.packages_view = PackagesView(self.run_panel)
        self.workspace.addWidget(self.packages_view)
        self.search_view = WorkspaceSearchView(self.workspace_documents)
        self.sidebar.set_search_view(self.search_view)
        self.search_view.close_requested.connect(self.sidebar.show_explorer)
        self.search_view.result_requested.connect(self.open_workspace_hit)
        self.sidebar.folder_changed.connect(self.search_view.set_workspace)
        self.search_view.set_workspace(self.sidebar.model.rootPath())
        self.sidebar.activity_bar.search.clicked.connect(self.toggle_workspace_search)
        self.packages_view.close_requested.connect(self.close_settings)
        self.sidebar.activity_bar.packages.clicked.connect(self.toggle_packages)
        self.run_panel.run_requested.connect(self.run_file)
        self.run_panel.file_requested.connect(self.open_location)
        self.sidebar.folder_changed.connect(self.run_panel.set_workspace)
        self.settings_view.close_requested.connect(self.close_settings)
        self.sidebar.btn_settings.clicked.connect(self.toggle_settings)
        self.tabs.auto_save_requested.connect(self.auto_save)
        self.tabs.save_requested.connect(self.save_editor)
        self.tabs.save_as_requested.connect(self.save_editor_as)
        self.tabs.reload_requested.connect(self.reload_document)
        self.settings.changed.connect(self.apply_workspace_settings)
        self.apply_workspace_settings()
        self.welcome.new_file_requested.connect(self.new_file)
        self.welcome.open_file_requested.connect(self.choose_file)
        self.welcome.open_folder_requested.connect(self.sidebar.open_folder)
        self.sidebar.file_opened.connect(self.open_file)
        self.tabs.document_changed.connect(self._update_title)
        self.tabs.diagnostics_changed.connect(self._update_problems)
        self.problems_button = QToolButton()
        self.problems_button.setObjectName("ProblemsButton")
        self.problems_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.problems_button.setAccessibleName("Python diagnostics")
        self.problems_button.clicked.connect(self.next_problem)
        self.statusBar().addPermanentWidget(self.problems_button)
        self.problems_button.hide()
        self.external_button = QPushButton()
        self.external_button.setObjectName("ExternalChangeButton")
        self.external_button.setAccessibleName("External file change — reload from disk")
        self.external_button.clicked.connect(self.reload_file)
        self.statusBar().addPermanentWidget(self.external_button)
        self.external_button.hide()
        self.setWindowTitle("Piuma[*]")

        self._sidebar_width = 240
        self._search_sidebar_opened = False
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter = splitter
        self.sidebar.panel_visibility_changed.connect(self._sidebar_visibility_changed)
        splitter.addWidget(self.sidebar)
        splitter.addWidget(self.run_panel)

        splitter.setSizes([240, 1040])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setHandleWidth(1)

        self.setCentralWidget(splitter)

        for key, callback in (
            (QKeySequence(QKeySequence.StandardKey.New), self.new_file),
            (QKeySequence(QKeySequence.StandardKey.Open), self.choose_file),
            (QKeySequence(QKeySequence.StandardKey.Save), self.save_file),
            (QKeySequence(QKeySequence.StandardKey.SaveAs), self.save_file_as),
            (QKeySequence(QKeySequence.StandardKey.Close), self.close_file),
            (QKeySequence("Ctrl+K, Ctrl+O"), self.sidebar.open_folder),
            (QKeySequence("Ctrl+,"), self.open_settings),
            (QKeySequence(QKeySequence.StandardKey.Find), self.find_panel.open_find),
            (QKeySequence("Ctrl+H"), self.find_panel.open_replace),
            (QKeySequence("Ctrl+Shift+F"), self.open_workspace_search),
            (QKeySequence("F3"), self.find_panel.next_match),
            (QKeySequence("Shift+F3"), lambda: self.find_panel.next_match(True)),
            (QKeySequence("F8"), self.next_problem),
            (QKeySequence("Shift+F8"), self.previous_problem),
            (QKeySequence("F5"), self.run_file),
            (QKeySequence("Ctrl+F5"), self.run_file),
            (QKeySequence("Shift+F5"), self.run_panel.runner.stop),
            (QKeySequence("Ctrl+J"), self.run_panel.toggle_output),
        ):
            action = QAction(self)
            action.setShortcut(key)
            action.triggered.connect(callback)
            self.addAction(action)

        self._scroll_restore = []
        self._restore_timer = QTimer(self)
        self._restore_timer.setSingleShot(True)
        self._restore_timer.timeout.connect(self._restore_scroll)
        self.restore_session()
        self.recovery = RecoveryManager(self)
        self.external_files = ExternalFileMonitor(self.tabs)
        self.external_files.changed.connect(self._update_external_notice)
        self._update_external_notice()
        self.definitions = DefinitionController(self)

    def restore_session(self) -> None:
        if not self.settings.values["restore_session"]:
            return
        state = load_session(self.settings.backend)
        if state is None:
            return
        skipped = 0
        folder = Path(state["workspace"])
        try:
            workspace_available = folder.is_dir()
        except (OSError, ValueError):
            workspace_available = False
        if workspace_available:
            self.sidebar.set_folder(folder)
        for item in state["files"]:
            if item["kind"] == "image":
                try:
                    self.tabs.add_image(Path(item["path"]))
                except (OSError, ValueError):
                    skipped += 1
                continue
            try:
                file = read_text_file(item["path"], item["encoding"])
            except (OSError, ValueError, LookupError):
                skipped += 1
                continue
            editor = self.tabs.add_file(file)
            end = editor.document().characterCount() - 1
            cursor = editor.textCursor()
            cursor.setPosition(min(item["anchor"], end))
            cursor.setPosition(min(item["cursor"], end), QTextCursor.MoveMode.KeepAnchor)
            editor.setTextCursor(cursor)
            self._scroll_restore.append((file.path, item["scroll_x"], item["scroll_y"]))
        if state["active"]:
            index = self.tabs.find_file(state["active"])
            if index >= 0:
                self.tabs.setCurrentIndex(index)
        self._update_title()
        self._restore_timer.start(0)
        if not workspace_available:
            self.statusBar().showMessage("The previous workspace is unavailable. Files were reopened where possible.", 8000)
        elif skipped:
            self.statusBar().showMessage(f"Session restored. {skipped} file(s) could not be reopened.", 8000)

    def _restore_scroll(self):
        for path, horizontal, vertical in self._scroll_restore:
            index = self.tabs.find_file(path)
            if index >= 0:
                editor = self.tabs.widget(index)
                editor.ensureCursorVisible()
                editor.verticalScrollBar().setValue(vertical)
                editor.horizontalScrollBar().setValue(horizontal)
        self._scroll_restore.clear()

    def run_file(self) -> None:
        editor = self.tabs.current_editor()
        if editor is None or self.run_panel.runner.running:
            return
        if self.packages_view.manager.busy:
            self.statusBar().showMessage("Wait for the package operation to finish before running code.", 4000)
            return
        if editor.file and editor.file.path.suffix.lower() not in {".py", ".pyw"}:
            self.statusBar().showMessage("Open a Python file to run.", 3000)
            return
        if (editor.file is None or editor.document().isModified()) and not self.save_editor(editor, default_suffix=".py"):
            return
        if editor.file.path.suffix.lower() not in {".py", ".pyw"}:
            self.statusBar().showMessage("Save the file with a .py extension to run it.", 4000)
            return
        self.close_settings()
        self.run_panel.run_file(editor.file.path)

    def open_location(self, path: str, line: int) -> None:
        self.open_file(path)
        editor = self.tabs.current_editor()
        if editor and editor.file and editor.file.path == Path(path).resolve():
            block = editor.document().findBlockByNumber(max(0, line - 1))
            if block.isValid():
                editor.setTextCursor(QTextCursor(block))
                editor.centerCursor()
                editor.setFocus()

    def _update_problems(self) -> None:
        editor = self.tabs.current_editor()
        if editor is None or not editor.diagnostics.enabled or not editor.diagnostics.supports_file():
            self.problems_button.hide()
            return
        self.problems_button.show()
        diagnostics = editor.diagnostics
        self.problems_button.setEnabled(diagnostics.state == "ready" and bool(diagnostics.diagnostics))
        if diagnostics.state == "checking":
            text = "Checking Python..."
        elif diagnostics.state == "failed":
            text = "Python diagnostics unavailable"
        else:
            errors = sum(item.severity == "error" for item in diagnostics.diagnostics)
            warnings = len(diagnostics.diagnostics) - errors
            parts = []
            if errors:
                parts.append(f"{errors} error" + ("s" if errors != 1 else ""))
            if warnings:
                parts.append(f"{warnings} warning" + ("s" if warnings != 1 else ""))
            text = " · ".join(parts) or "No problems"
        self.problems_button.setText(text)
        self.problems_button.setToolTip(diagnostics.error or "Python diagnostics · F8: next problem · Shift+F8: previous problem")

    def next_problem(self) -> None:
        editor = self.tabs.current_editor()
        if editor:
            self.close_settings()
            editor.diagnostics.next_problem()

    def previous_problem(self) -> None:
        editor = self.tabs.current_editor()
        if editor:
            self.close_settings()
            editor.diagnostics.next_problem(backwards=True)

    def new_file(self) -> None:
        self.close_settings()
        self.tabs.add_file()

    def workspace_documents(self) -> tuple[WorkspaceDocument, ...]:
        return tuple(WorkspaceDocument(editor.file.path, editor.text()) for editor in self.tabs.text_editors() if editor.file is not None)

    def open_workspace_search(self) -> None:
        editor = self.tabs.current_editor()
        selected = editor.textCursor().selectedText() if editor is not None and editor.hasFocus() and self.workspace.currentWidget() is self.tabs else ""
        self.sidebar.btn_settings.setChecked(False)
        self.sidebar.activity_bar.packages.setChecked(False)
        self.close_settings()
        self.sidebar.show_search()
        if not self._search_sidebar_opened:
            self._search_sidebar_opened = True
            sizes = self.main_splitter.sizes()
            total = sum(sizes) or self.width()
            if sizes[0] < 320:
                self._sidebar_width = min(360, max(260, total // 3))
                self.main_splitter.setSizes([self._sidebar_width, max(1, total - self._sidebar_width)])
        self.search_view.activate(selected)
        self._update_title()

    def _sidebar_visibility_changed(self, visible: bool) -> None:
        sizes = self.main_splitter.sizes()
        total = sum(sizes) or self.width()
        if not visible:
            self._sidebar_width = max(sizes[0], 240)
        width = self._sidebar_width if visible else 44
        self.main_splitter.setSizes([width, max(1, total - width)])

    def toggle_workspace_search(self) -> None:
        if self.sidebar.activity_bar.search.isChecked():
            self.open_workspace_search()
        else:
            self.sidebar.hide_panel()

    def open_workspace_hit(self, hit: WorkspaceHit) -> None:
        root = Path(self.sidebar.model.rootPath()).resolve()
        if not hit.path.is_relative_to(root):
            self.statusBar().showMessage("The workspace changed. Search again to refresh results.", 6000)
            return
        index = self.tabs.find_file(hit.path)
        view = self.tabs.widget(index) if index >= 0 else None
        if isinstance(view, FileEditor):
            editor = view
            if editor.text() != hit.source_text:
                self.statusBar().showMessage("The result buffer changed. Search again to refresh results.", 6000)
                return
        else:
            try:
                file = read_text_file(hit.path)
            except (OSError, ValueError, LookupError) as error:
                self.statusBar().showMessage(f"Unable to open the result: {error}", 6000)
                return
            if file.text.replace("\r\n", "\n").replace("\r", "\n") != hit.source_text:
                self.statusBar().showMessage("The result file changed. Search again to refresh results.", 6000)
                return
            if view is not None:
                self.tabs.close_tab(index)
            editor = self.tabs.add_file(file)
        offsets = utf16_offsets(hit.source_text)
        cursor = editor.textCursor()
        cursor.setPosition(offsets[hit.start])
        cursor.setPosition(offsets[hit.end], QTextCursor.MoveMode.KeepAnchor)
        self.close_settings()
        self.tabs.setCurrentWidget(editor)
        editor.setTextCursor(cursor)
        editor.centerCursor()
        editor.setFocus()
        self.statusBar().showMessage(f"Search result: {hit.path.name}:{hit.line}", 5000)

    def open_packages(self) -> None:
        self.sidebar.show_explorer()
        self.sidebar.btn_settings.setChecked(False)
        self.sidebar.activity_bar.packages.setChecked(True)
        self.workspace.setCurrentWidget(self.packages_view)
        self.packages_view.activate()
        self._update_title()

    def toggle_packages(self) -> None:
        if self.sidebar.activity_bar.packages.isChecked():
            self.open_packages()
        else:
            self.close_settings()

    def open_settings(self) -> None:
        self.sidebar.show_explorer()
        self.sidebar.activity_bar.packages.setChecked(False)
        self.workspace.setCurrentWidget(self.settings_view)
        self.sidebar.btn_settings.setChecked(True)
        self._update_title()
        self.settings_view.search.setFocus()

    def close_settings(self) -> None:
        self.sidebar.activity_bar.packages.setChecked(False)
        self.sidebar.btn_settings.setChecked(False)
        self.workspace.setCurrentWidget(self.tabs if self.tabs.count() else self.welcome)
        self._update_title()
        if self.tabs.currentWidget():
            self.tabs.currentWidget().setFocus()

    def toggle_settings(self) -> None:
        if self.sidebar.btn_settings.isChecked():
            self.open_settings()
        else:
            self.close_settings()

    def apply_workspace_settings(self, key=None, value=None) -> None:
        filters = QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot
        if self.settings.values["show_hidden_files"]:
            filters |= QDir.Filter.Hidden
        if key == "restore_session" and not value:
            clear_session(self.settings.backend)
        self.sidebar.model.setFilter(filters)

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open file", self.sidebar.model.rootPath(),
        )
        if path:
            self.open_file(path)

    def close_file(self) -> None:
        if self.workspace.currentWidget() in (self.settings_view, self.packages_view):
            self.close_settings()
            return
        self.tabs.close_tab(self.tabs.currentIndex())

    def save_file(self) -> None:
        editor = self.tabs.current_editor()
        if editor is not None:
            self.save_editor(editor)

    def save_file_as(self) -> None:
        editor = self.tabs.current_editor()
        if editor is not None:
            self.save_editor_as(editor)

    def save_editor_as(self, editor) -> bool:
        return self.save_editor(editor, save_as=True)

    def auto_save(self, editor) -> None:
        self.save_editor(editor, automatic=True)

    def save_error(self, message: str, automatic: bool) -> None:
        if automatic:
            self.statusBar().showMessage(f"Auto save failed: {message}")
        else:
            QMessageBox.warning(self, "Unable to save file", message)

    def save_editor(self, editor: FileEditor, automatic=False, default_suffix="", save_as=False) -> bool:
        if automatic and editor.recovery_pending:
            return False
        file = editor.file
        if automatic and (file is None or not editor.document().isModified()):
            return False
        if save_as or file is None:
            suggestion = file.path if file else Path(self.sidebar.model.rootPath()) / (editor.name + default_suffix)
            name, _ = QFileDialog.getSaveFileName(
                self, "Save As" if save_as else "Save file", str(suggestion),
            )
            if not name:
                return False
            try:
                path = Path(name).resolve()
            except (OSError, ValueError) as error:
                self.save_error(str(error), False)
                return False
            index = self.tabs.find_file(path)
            if index >= 0 and self.tabs.widget(index) is not editor:
                self.save_error("This file is already open in another tab. Choose a different name or switch to that tab.", False)
                return False
        else:
            path = file.path
        if file and path == file.path:
            try:
                current_data = path.read_bytes()
            except OSError as error:
                if automatic:
                    self.save_error(str(error), True)
                    return False
                current_data = None
            if file.disk_data is not None and current_data is not None and current_data != file.disk_data:
                if automatic:
                    self.save_error(f"{path.name} changed on disk. Save manually to resolve the conflict.", True)
                    return False
                answer = QMessageBox.warning(
                    self, "File changed on disk",
                    f"{path.name} has changed outside Piuma. Overwrite it?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return False
        encoding = file.encoding if file else "utf-8"
        newline = file.newline if file else self.settings.values["default_newline"]
        text = editor.text()
        try:
            data = encode_text(text, encoding, newline, file.disk_data if file else None)
        except (UnicodeError, LookupError) as error:
            self.save_error(str(error), automatic)
            return False
        output = QSaveFile(str(path))
        if not output.open(QIODevice.OpenModeFlag.WriteOnly):
            self.save_error(output.errorString(), automatic)
            return False
        if output.write(data) != len(data):
            message = output.errorString()
            output.cancelWriting()
            self.save_error(message, automatic)
            return False
        if not output.commit():
            self.save_error(output.errorString(), automatic)
            return False
        editor.file = TextFile(path, text, encoding, newline, data)
        editor.name = path.name
        editor.document().setMetaInformation(QTextDocument.MetaInformation.DocumentUrl, str(path))
        if not file or file.path != path:
            editor.highlighter.set_path(path)
            editor.diagnostics.set_path(path)
        index = self.tabs.indexOf(editor)
        self.tabs.setTabText(index, editor.name)
        self.tabs.update_file_icon(editor)
        self.tabs.setTabToolTip(index, str(path))
        editor.recovery_pending = False
        editor.document().setModified(False)
        self.statusBar().showMessage(f"Saved {path.name}", 2500)
        self._update_title()
        return True

    def open_file(self, path: str) -> None:
        index = self.tabs.find_file(path)
        if index >= 0:
            self.close_settings()
            self.tabs.setCurrentIndex(index)
            self.tabs.currentWidget().setFocus()
            return

        if Path(path).suffix.lower() in IMAGE_SUFFIXES:
            try:
                self.tabs.add_image(Path(path))
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Unable to open image", str(error))
                return
            self.close_settings()
            return
        encoding = None
        while True:
            try:
                file = read_text_file(path, encoding)
                break
            except (UnicodeError, LookupError):
                encoding, accepted = QInputDialog.getText(
                    self,
                    "File encoding",
                    "Unable to decode this file. Enter the encoding to use:",
                    text=encoding or "windows-1252",
                )
                if not accepted or not encoding.strip():
                    return
                encoding = encoding.strip()
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Unable to open file", str(error))
                return

        self.close_settings()
        self.tabs.add_file(file)

    def _update_external_notice(self) -> None:
        editor = self.tabs.currentWidget()
        change = editor.external_change if isinstance(editor, FileEditor) else None
        self.external_button.setVisible(change is not None)
        if change is not None:
            self.external_button.setText({"changed": "Changed on disk — Reload…", "missing": "File missing — Reload…", "unreadable": "Cannot read file — Retry…"}[change.kind])
            self.external_button.setToolTip(change.message)

    def reload_file(self) -> None:
        editor = self.tabs.currentWidget()
        if editor is not None:
            self.reload_document(editor)

    def reload_document(self, view: DocumentView) -> bool:
        if isinstance(view, ImagePreview):
            try:
                view.reload()
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Unable to reload image", str(error))
                return False
            return True
        return self.reload_editor(view)

    def reload_editor(self, editor: FileEditor) -> bool:
        if editor.file is None:
            return False
        editor.auto_save.timer.stop()
        try:
            try:
                file = read_text_file(editor.file.path)
            except (UnicodeError, LookupError):
                file = read_text_file(editor.file.path, editor.file.encoding)
        except (OSError, ValueError, LookupError) as error:
            QMessageBox.warning(self, "Unable to reload file", str(error))
            editor.auto_save.configure(self.settings.values)
            return False
        if editor.document().isModified():
            answer = QMessageBox.warning(
                self, "Reload file", f"Discard unsaved changes to {editor.name} and reload the disk version?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                editor.auto_save.configure(self.settings.values)
                return False
        cursor = editor.textCursor()
        position, anchor = cursor.position(), cursor.anchor()
        vertical, horizontal = editor.verticalScrollBar().value(), editor.horizontalScrollBar().value()
        editor.file = file
        editor.set_text(file.text)
        end = editor.document().characterCount() - 1
        cursor = editor.textCursor()
        cursor.setPosition(min(anchor, end))
        cursor.setPosition(min(position, end), QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        editor.indentation = detect_indentation(file.text)
        editor.apply_settings(dict(self.settings.values, **editor.indentation.as_options()))
        editor.recovery_pending = False
        editor.document().setModified(False)
        editor.verticalScrollBar().setValue(vertical)
        editor.horizontalScrollBar().setValue(horizontal)
        editor.auto_save.configure(self.settings.values)
        self.external_files.poll(force=True)
        self._update_external_notice()
        self.statusBar().showMessage(f"Reloaded {editor.name}", 3000)
        return True

    def _update_title(self) -> None:
        self.find_panel.set_context_visible(self.workspace.currentWidget() not in (self.settings_view, self.packages_view))
        self._update_problems()
        self._update_external_notice()
        editor = self.tabs.currentWidget()
        self.run_panel.set_target(editor.file.path if editor and editor.file else None, editor.name if editor else None)
        self.run_panel.set_editor_tools_visible(self.workspace.currentWidget() not in (self.settings_view, self.packages_view))
        if self.workspace.currentWidget() is self.packages_view:
            self.setWindowTitle("Packages | Piuma")
            self.setWindowModified(False)
            return
        if self.workspace.currentWidget() is self.settings_view:
            self.setWindowTitle("Settings | Piuma")
            self.setWindowModified(False)
            return
        editor = self.tabs.currentWidget()
        self.workspace.setCurrentWidget(self.tabs if editor else self.welcome)
        if editor is None:
            self.setWindowTitle("Piuma[*]")
            self.setWindowModified(False)
            return
        self.setWindowTitle(f"{editor.name}[*] | Piuma")
        self.setWindowModified(isinstance(editor, FileEditor) and editor.document().isModified())

    def closeEvent(self, event) -> None:
        for editor in self.tabs.text_editors():
            editor.auto_save.save()
            if not self.tabs.confirm_close(editor):
                event.ignore()
                return
        if self.packages_view.manager.busy and self.packages_view.manager.operation != "refresh":
            answer = QMessageBox.question(
                self, "Package operation running", "Cancel the package operation and close Piuma?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        if self.run_panel.runner.running:
            answer = QMessageBox.question(
                self, "Program still running", "Stop the running program and close Piuma?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        if not self.recovery.finish():
            event.ignore()
            return
        if self.settings.values["restore_session"]:
            save_session(self.settings.backend, self.sidebar.model.rootPath(), self.tabs)
        else:
            clear_session(self.settings.backend)
        self._restore_timer.stop()
        self.external_files.stop()
        self.find_panel.timer.stop()
        self.definitions.stop()
        self.search_view.shutdown()
        self.packages_view.shutdown()
        self.run_panel.shutdown()
        for editor in self.tabs.text_editors():
            editor.diagnostics.stop()
        event.accept()
