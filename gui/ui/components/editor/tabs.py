from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QMessageBox, QTabBar, QTabWidget, QWidget

from core.files import TextFile
from gui.views.editor import PiumaEditor
from gui.ui.components.buttons.close import CloseButton


class FileEditor(PiumaEditor):
    def __init__(self, file: TextFile, parent: QWidget | None = None):
        super().__init__(parent)
        self.file = file
        self.set_text(file.text)
        self.document().setModified(False)


class EditorTabs(QTabWidget):
    document_changed = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("EditorTabs")
        self.setDocumentMode(True)
        self.setTabsClosable(False)
        self.setMovable(True)
        self.setUsesScrollButtons(True)
        self.tabBar().setExpanding(False)
        self.tabBar().setDrawBase(False)
        self.tabBar().setElideMode(Qt.TextElideMode.ElideRight)
        self.currentChanged.connect(self._current_changed)

    def find_file(self, path: str | Path) -> int:
        resolved = Path(path).resolve()
        for index in range(self.count()):
            if self.widget(index).file.path == resolved:
                return index
        return -1

    def add_file(self, file: TextFile) -> None:
        editor = FileEditor(file)
        index = self.addTab(editor, file.path.name)
        self.setTabToolTip(index, str(file.path))
        close_button = CloseButton(self.tabBar())
        close_button.clicked.connect(lambda: self.close_tab(self.indexOf(editor)))
        self.tabBar().setTabButton(index, QTabBar.ButtonPosition.RightSide, close_button)
        editor.document().modificationChanged.connect(
            lambda modified: self._modified(editor, modified)
        )
        self.setCurrentIndex(index)
        editor.setFocus()

    def _modified(self, editor: FileEditor, modified: bool) -> None:
        index = self.indexOf(editor)
        if index < 0:
            return
        self.setTabText(index, editor.file.path.name + (" •" if modified else ""))
        self.document_changed.emit()

    def _current_changed(self, index: int) -> None:
        if index >= 0:
            self.widget(index).setFocus()
        self.document_changed.emit()

    def confirm_close(self, editor: FileEditor) -> bool:
        if not editor.document().isModified():
            return True
        answer = QMessageBox.warning(
            self,
            "Modifications non enregistrées",
            f"Abandonner les modifications de {editor.file.path.name} ?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return answer == QMessageBox.StandardButton.Discard

    def close_tab(self, index: int) -> None:
        editor = self.widget(index)
        if editor is None or not self.confirm_close(editor):
            return
        self.removeTab(index)
        editor.deleteLater()
