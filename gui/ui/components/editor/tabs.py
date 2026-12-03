from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QFileInfo, QSize, Qt, Signal
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QMessageBox,
    QTabBar,
    QTabWidget,
    QWidget,
)

from core.files import TextFile
from gui.ui.components.buttons.close import CloseButton
from gui.ui.components.editor.autosave import AutoSave
from gui.ui.components.editor.indentation import Indentation, detect_indentation
from gui.ui.diagnostics.python import PythonDiagnostics
from gui.ui.highlighting.highlighter import SyntaxHighlighter
from gui.ui.icons.files import PiumaFileIconProvider
from gui.ui.settings.store import DEFAULTS
from gui.ui.state.external_files import ExternalChange
from gui.views.editor import PiumaEditor
from gui.views.image_preview import ImagePreview


class FileEditor(PiumaEditor):
    def __init__(self, file: TextFile | None, name: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.file = file
        self.external_change: ExternalChange | None = None
        self.recovery_pending: bool = False
        self.indentation: Indentation = detect_indentation(file.text) if file else Indentation()
        self.name = name
        self.document().setMetaInformation(
            QTextDocument.MetaInformation.DocumentUrl, str(file.path) if file else "",
        )
        self.set_text(file.text if file else "")
        self.document().setModified(False)
        self.highlighter = SyntaxHighlighter(self.document(), file.path if file else name)
        self.auto_save = AutoSave(self)
        self.diagnostics = PythonDiagnostics(self, file.path if file else name)


DocumentView = FileEditor | ImagePreview


class EditorTabs(QTabWidget):
    document_changed = Signal()
    auto_save_requested = Signal(object)
    diagnostics_changed = Signal()
    save_requested = Signal(object)
    save_as_requested = Signal(object)
    reload_requested = Signal(object)
    definition_requested = Signal(object, int, int)

    def __init__(self, settings=None, parent: QWidget | None = None):
        super().__init__(parent)
        self.settings = settings
        if settings is not None:
            settings.changed.connect(self.apply_settings)
        self._untitled_count = 0
        self.icon_provider = PiumaFileIconProvider()
        self.setIconSize(QSize(16, 16))
        self.setObjectName("EditorTabs")
        self.setDocumentMode(True)
        self.setTabsClosable(False)
        self.setMovable(True)
        self.setUsesScrollButtons(True)
        self.tabBar().setExpanding(False)
        self.tabBar().setDrawBase(False)
        self.tabBar().setElideMode(Qt.TextElideMode.ElideRight)
        self.currentChanged.connect(self._current_changed)
        self.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabBar().customContextMenuRequested.connect(self._tab_menu)

    def find_file(self, path: str | Path) -> int:
        resolved = Path(path).resolve()
        for index in range(self.count()):
            file = self.widget(index).file
            if file and file.path == resolved:
                return index
        return -1

    def add_file(self, file: TextFile | None = None) -> FileEditor:
        if file:
            name = file.path.name
        else:
            self._untitled_count += 1
            name = f"Untitled-{self._untitled_count}"
        editor = FileEditor(file, name)
        editor.document().modificationChanged.connect(
            lambda modified: self._modified(editor, modified)
        )
        editor.definition_requested.connect(lambda line, column: self.definition_requested.emit(editor, line, column))
        editor.auto_save.save_requested.connect(self.auto_save_requested.emit)
        editor.diagnostics.changed.connect(self.diagnostics_changed.emit)
        self._add_view(editor)
        return editor

    def add_image(self, path: Path) -> ImagePreview:
        preview = ImagePreview(path)
        preview.reload_requested.connect(lambda: self.reload_requested.emit(preview))
        self._add_view(preview)
        return preview

    def text_editors(self) -> Iterator[FileEditor]:
        for index in range(self.count()):
            widget = self.widget(index)
            if isinstance(widget, FileEditor):
                yield widget

    def current_editor(self) -> FileEditor | None:
        widget = self.currentWidget()
        return widget if isinstance(widget, FileEditor) else None

    def _add_view(self, view: DocumentView) -> None:
        index = self.addTab(view, view.name)
        self.update_file_icon(view)
        self.setTabToolTip(index, str(view.file.path) if view.file else view.name)
        close_button = CloseButton(self.tabBar())
        close_button.clicked.connect(lambda: self.close_tab(self.indexOf(view)))
        self.tabBar().setTabButton(index, QTabBar.ButtonPosition.RightSide, close_button)
        self.apply_settings()
        self.setCurrentIndex(index)
        view.setFocus()

    def _tab_menu(self, position):
        index = self.tabBar().tabAt(position)
        editor = self.widget(index)
        if editor is None:
            return
        menu = QMenu(self)
        if isinstance(editor, FileEditor):
            save = menu.addAction("Save\tCtrl+S")
            save.triggered.connect(lambda: self.save_requested.emit(editor))
            save_as = menu.addAction("Save As...\tCtrl+Shift+S")
            save_as.triggered.connect(lambda: self.save_as_requested.emit(editor))
        if editor.file:
            reload_action = menu.addAction("Reload from disk")
            reload_action.triggered.connect(lambda: self.reload_requested.emit(editor))
            copy_path = menu.addAction("Copy file path")
            copy_path.triggered.connect(lambda: QApplication.clipboard().setText(str(editor.file.path)))
        menu.addSeparator()
        close = menu.addAction("Close\tCtrl+W")
        close.triggered.connect(lambda: self.close_tab(self.indexOf(editor)))
        menu.exec(self.tabBar().mapToGlobal(position))
        menu.deleteLater()

    def update_file_icon(self, editor: DocumentView) -> None:
        path = editor.file.path if editor.file else editor.name
        self.setTabIcon(self.indexOf(editor), self.icon_provider.icon(QFileInfo(str(path))))

    def apply_settings(self, key=None, value=None) -> None:
        values = self.settings.values if self.settings is not None else DEFAULTS
        self.tabBar().setProperty("compact", values["compact_tabs"])
        self.tabBar().style().unpolish(self.tabBar())
        self.tabBar().style().polish(self.tabBar())
        for index in range(self.count()):
            editor = self.widget(index)
            if isinstance(editor, FileEditor):
                if key in {"tab_size", "insert_spaces"}:
                    editor.indentation = replace(editor.indentation, **{key: None})
                editor.apply_settings(dict(values, **editor.indentation.as_options()))
                editor.highlighter.set_enabled(values["syntax_highlighting"])
                editor.auto_save.configure(values)
                editor.diagnostics.set_enabled(values["python_diagnostics"])
            button = self.tabBar().tabButton(index, QTabBar.ButtonPosition.RightSide)
            if button:
                button.setVisible(values["tab_close_buttons"])
        self.tabBar().updateGeometry()

    def _modified(self, editor: FileEditor, modified: bool) -> None:
        index = self.indexOf(editor)
        if index < 0:
            return
        self.setTabText(index, editor.name + (" •" if modified else ""))
        self.document_changed.emit()

    def _current_changed(self, index: int) -> None:
        if index >= 0:
            self.widget(index).setFocus()
        self.document_changed.emit()

    def confirm_close(self, editor: DocumentView) -> bool:
        if isinstance(editor, ImagePreview) or not editor.document().isModified():
            return True
        answer = QMessageBox.warning(
            self,
            "Unsaved changes",
            f"Save changes to {editor.name} before closing?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if answer == QMessageBox.StandardButton.Save:
            self.save_requested.emit(editor)
            return editor.file is not None and not editor.document().isModified()
        return answer == QMessageBox.StandardButton.Discard

    def close_tab(self, index: int) -> None:
        editor = self.widget(index)
        if editor is None:
            return
        if isinstance(editor, FileEditor):
            editor.auto_save.save()
            if not self.confirm_close(editor):
                return
            editor.auto_save.timer.stop()
            editor.diagnostics.stop()
        self.removeTab(index)
        editor.deleteLater()
