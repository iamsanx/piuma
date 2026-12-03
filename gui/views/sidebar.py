from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFileSystemModel,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ui.components.activity_bar import ActivityBar
from gui.ui.components.explorer.folder_header import FolderHeader
from gui.ui.components.explorer.tree import ExplorerTree
from gui.ui.icons.files import PiumaFileIconProvider


class PiumaSidebar(QWidget):
    file_opened = Signal(str)
    folder_changed = Signal(str)
    panel_visibility_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.activity_bar = ActivityBar()
        self.btn_explorer = self.activity_bar.explorer
        self.btn_folder = self.activity_bar.folder
        self.btn_settings = self.activity_bar.settings

        self.explorer = QWidget()
        self.explorer.setObjectName("Explorer")
        self.explorer.setMinimumWidth(140)

        explorer_layout = QVBoxLayout(self.explorer)
        explorer_layout.setContentsMargins(0, 0, 0, 0)
        explorer_layout.setSpacing(0)

        title = QLabel("EXPLORER")
        title.setObjectName("ExplorerTitle")

        self.folder_header = FolderHeader()

        self.model = QFileSystemModel(self)
        self.model.setReadOnly(True)
        self.icon_provider = PiumaFileIconProvider()
        self.model.setIconProvider(self.icon_provider)

        self.tree = ExplorerTree()
        self.tree.setModel(self.model)
        for column in range(1, 4):
            self.tree.hideColumn(column)

        explorer_layout.addWidget(title)
        explorer_layout.addWidget(self.folder_header)
        explorer_layout.addWidget(self.tree)

        self.panels = QStackedWidget()
        self.panels.setObjectName("SidebarPanels")
        self.panels.setMinimumWidth(180)
        self.panels.addWidget(self.explorer)
        self.search_view: QWidget | None = None
        layout.addWidget(self.activity_bar)
        layout.addWidget(self.panels, 1)

        self.btn_explorer.clicked.connect(
            self._toggle_explorer
        )
        self.btn_folder.clicked.connect(self.open_folder)
        self.tree.clicked.connect(self._open_file)

        self.set_folder(Path.cwd())

    def set_search_view(self, view: QWidget) -> None:
        self.search_view = view
        self.panels.addWidget(view)

    def show_explorer(self) -> None:
        hidden = self.panels.isHidden()
        self.panels.setCurrentWidget(self.explorer)
        self.panels.show()
        self.btn_explorer.setChecked(True)
        self.activity_bar.search.setChecked(False)
        if hidden:
            self.panel_visibility_changed.emit(True)

    def show_search(self) -> None:
        if self.search_view is None:
            return
        hidden = self.panels.isHidden()
        self.panels.setCurrentWidget(self.search_view)
        self.panels.show()
        self.btn_explorer.setChecked(False)
        self.activity_bar.search.setChecked(True)
        if hidden:
            self.panel_visibility_changed.emit(True)

    def hide_panel(self) -> None:
        self.panels.hide()
        self.btn_explorer.setChecked(False)
        self.activity_bar.search.setChecked(False)
        self.panel_visibility_changed.emit(False)

    def _toggle_explorer(self) -> None:
        if self.btn_explorer.isChecked():
            self.show_explorer()
        else:
            self.hide_panel()

    def open_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Open folder"
        )

        if folder:
            self.set_folder(folder)

    def _open_file(self, index) -> None:
        path = self.model.filePath(index)

        if Path(path).is_file():
            self.file_opened.emit(path)

    def set_folder(self, path: str | Path) -> None:
        path = Path(path).resolve()
        index = self.model.setRootPath(str(path))
        self.tree.setRootIndex(index)
        self.folder_header.set_folder(path)
        self.explorer.setToolTip(str(path))
        self.folder_changed.emit(str(path))
