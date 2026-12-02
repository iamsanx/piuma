from pathlib import Path

from PySide6.QtCore import Qt, Signal, QRect
from core.icons import load_icon
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QCursor, QPainter, QPalette
from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QToolButton,
    QTreeView,
    QStyleFactory,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QLabel,
    QFileDialog,
    QFileSystemModel
)

from core.file_icons import PiumaFileIconProvider


class ExplorerItemDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        clean = QStyleOptionViewItem(option)
        if option.state & QStyle.StateFlag.State_Selected:
            clean.palette.setColor(QPalette.ColorRole.Text, QColor("#D5C9F0"))
        clean.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver | QStyle.StateFlag.State_HasFocus)
        super().paint(painter, clean, index)


class ExplorerTree(QTreeView):
    """Keep branch rendering independent of the platform selection style."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tree_style = QStyleFactory.create("Fusion")
        self._tree_style.setParent(self)
        self.setStyle(self._tree_style)
        self.setItemDelegate(ExplorerItemDelegate(self))
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._closed = load_icon("chevron-right.svg")
        self._opened = load_icon("chevron-down.svg")

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.viewport().update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.viewport().update()

    def selectionChanged(self, selected, deselected):
        super().selectionChanged(selected, deselected)
        self.viewport().update()

    def drawRow(self, painter, option, index):
        selected = self.selectionModel().isSelected(index)
        hovered = (
            self.viewport().underMouse()
            and self.indexAt(self.viewport().mapFromGlobal(QCursor.pos())) == index
        )
        painter.save()
        if selected or hovered:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#302C39" if selected else "#252529"))
            row = QRect(2, option.rect.top() + 1, self.viewport().width() - 4, option.rect.height() - 2)
            painter.drawRoundedRect(row, 4, 4)
        painter.restore()
        clean = QStyleOptionViewItem(option)
        clean.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver | QStyle.StateFlag.State_HasFocus)
        if selected:
            clean.palette.setColor(QPalette.ColorRole.Text, QColor("#D5C9F0"))
        # Paint the cell directly. QTreeView.drawRow also fills the ancestor
        # indentation with the system highlight, even with custom branches.
        clean.rect = self.visualRect(index)
        branches = QRect(option.rect.left(), option.rect.top(),
                         clean.rect.left() - option.rect.left(), option.rect.height())
        self.drawBranches(painter, branches, index)
        self.itemDelegate(index).paint(painter, clean, index)

    def drawBranches(self, painter, rect, index):
        # Do not draw native branch primitives: Windows can repeat the
        # selection accent in every ancestor's indentation slot.
        if not self.model().hasChildren(index):
            return
        size = 12
        x = rect.right() - (self.indentation() + size) // 2 + 1
        if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            x = rect.left() + (self.indentation() - size) // 2
        target = QRect(x, rect.center().y() - size // 2 + 1, size, size)
        glyph = self._opened if self.isExpanded(index) else self._closed
        glyph.paint(painter, target)


class PiumaSidebar(QWidget):
    file_opened = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Activity bar
        self.activity_bar = QWidget()
        self.activity_bar.setFixedWidth(44)
        self.activity_bar.setObjectName("ActivityBar")

        activity_layout = QVBoxLayout(self.activity_bar)
        activity_layout.setContentsMargins(4, 8, 4, 8)
        activity_layout.setSpacing(4)

        self.btn_explorer = self._button(
            "files.svg", "Explorer"
        )
        self.btn_folder = self._button(
            "folder-open.svg", "Open folder"
        )
        self.btn_settings = self._button(
            "settings.svg", "Settings"
        )
        self.btn_settings.setEnabled(False)
        self.btn_explorer.setCheckable(True)
        self.btn_explorer.setChecked(True)

        activity_layout.addWidget(self.btn_explorer)
        activity_layout.addWidget(self.btn_folder)
        activity_layout.addStretch()
        activity_layout.addWidget(self.btn_settings)

        # Explorer panel
        self.explorer = QWidget()
        self.explorer.setObjectName("Explorer")
        self.explorer.setMinimumWidth(140)

        explorer_layout = QVBoxLayout(self.explorer)
        explorer_layout.setContentsMargins(0, 0, 0, 0)
        explorer_layout.setSpacing(0)

        title = QLabel("EXPLORER")
        title.setObjectName("ExplorerTitle")

        self.model = QFileSystemModel(self)
        self.model.setReadOnly(True)
        self.icon_provider = PiumaFileIconProvider()
        self.model.setIconProvider(self.icon_provider)

        self.tree = ExplorerTree()
        self.tree.setModel(self.model)
        self.tree.setHeaderHidden(True)
        self.tree.setAnimated(False)
        self.tree.setIndentation(18)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setMouseTracking(True)
        self.tree.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.header().setStretchLastSection(True)
        self.tree.setUniformRowHeights(True)

        for column in range(1, 4):
            self.tree.hideColumn(column)

        explorer_layout.addWidget(title)
        explorer_layout.addWidget(self.tree)

        layout.addWidget(self.activity_bar)
        layout.addWidget(self.explorer)

        self.btn_explorer.clicked.connect(
            self._toggle_explorer
        )
        self.btn_folder.clicked.connect(self._open_folder)
        self.tree.doubleClicked.connect(self._open_file)

        self.set_folder(Path.cwd())

    def _button(self, name: str, tooltip: str) -> QToolButton:
        button = QToolButton()
        button.setIcon(load_icon(name))
        button.setIconSize(QSize(20, 20))
        button.setToolTip(tooltip)
        button.setFixedSize(36, 36)
        button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        return button

    def _toggle_explorer(self) -> None:
        self.explorer.setVisible(
            self.btn_explorer.isChecked()
        )

    def _open_folder(self) -> None:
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
        index = self.model.setRootPath(str(path))
        self.tree.setRootIndex(index)
        self.explorer.setToolTip(str(Path(path).resolve()))
