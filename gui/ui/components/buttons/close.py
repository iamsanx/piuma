from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QToolButton, QWidget

from gui.ui.icons.svg import load_icon


class CloseButton(QToolButton):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("TabCloseButton")
        self.setIcon(load_icon("close.svg"))
        self.setIconSize(QSize(14, 14))
        self.setFixedSize(20, 20)
        self.setAutoRaise(True)
        self.setToolTip("Fermer")
        self.setAccessibleName("Fermer l’onglet")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
