from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .buttons.icon import IconButton


class ActivityBar(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("ActivityBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(44)

        self.explorer = IconButton("files.svg", "Explorer")
        self.explorer.setCheckable(True)
        self.explorer.setChecked(True)
        self.search = IconButton("search.svg", "Search project · Ctrl+Shift+F")
        self.search.setCheckable(True)
        self.packages = IconButton("package.svg", "Packages")
        self.packages.setCheckable(True)
        self.folder = IconButton("folder-open.svg", "Open folder")
        self.settings = IconButton("settings.svg", "Settings")
        self.settings.setCheckable(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(4)
        layout.addWidget(self.explorer)
        layout.addWidget(self.folder)
        layout.addWidget(self.search)
        layout.addWidget(self.packages)
        layout.addStretch()
        layout.addWidget(self.settings)
