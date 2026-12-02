from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QToolButton, QWidget

from gui.ui.icons.svg import load_icon


class IconButton(QToolButton):
    def __init__(self, name: str, tooltip: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setIcon(load_icon(name))
        self.setIconSize(QSize(20, 20))
        self.setToolTip(tooltip)
        self.setFixedSize(36, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
