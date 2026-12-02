from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPalette
from PySide6.QtWidgets import QStyle, QStyleFactory, QStyleOptionViewItem, QTreeView

from gui.ui.icons.svg import load_icon
from .delegate import ExplorerItemDelegate


class ExplorerTree(QTreeView):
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
        self.setHeaderHidden(True)
        self.setAnimated(False)
        self.setIndentation(18)
        self.setIconSize(QSize(16, 16))
        self.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.header().setStretchLastSection(True)
        self.setUniformRowHeights(True)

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
            row = QRect(
                2, option.rect.top() + 1,
                self.viewport().width() - 4, option.rect.height() - 2,
            )
            painter.drawRoundedRect(row, 4, 4)
        painter.restore()
        clean = QStyleOptionViewItem(option)
        clean.state &= ~(
            QStyle.StateFlag.State_Selected
            | QStyle.StateFlag.State_MouseOver
            | QStyle.StateFlag.State_HasFocus
        )
        if selected:
            clean.palette.setColor(QPalette.ColorRole.Text, QColor("#D5C9F0"))
        clean.rect = self.visualRect(index)
        branches = QRect(option.rect.left(), option.rect.top(),
                         clean.rect.left() - option.rect.left(), option.rect.height())
        self.drawBranches(painter, branches, index)
        self.itemDelegate(index).paint(painter, clean, index)

    def drawBranches(self, painter, rect, index):
        if not self.model().hasChildren(index):
            return
        size = 12
        x = rect.right() - (self.indentation() + size) // 2 + 1
        if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            x = rect.left() + (self.indentation() - size) // 2
        target = QRect(x, rect.center().y() - size // 2 + 1, size, size)
        glyph = self._opened if self.isExpanded(index) else self._closed
        glyph.paint(painter, target)
