from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from core.paths import logos
from gui.ui.icons.svg import load_icon


class WelcomeAction(QPushButton):
    def __init__(self, text: str, icon: str, shortcut: QKeySequence, parent=None):
        super().__init__(parent)
        self.setObjectName("WelcomeAction")
        self.setAccessibleName(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(56)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(14)
        glyph = QLabel()
        glyph.setPixmap(load_icon(icon, "#B2A5D3").pixmap(QSize(20, 20)))
        label = QLabel(text)
        label.setObjectName("WelcomeActionText")
        keys = QLabel(shortcut.toString(QKeySequence.SequenceFormat.NativeText))
        keys.setObjectName("WelcomeShortcut")
        for widget in (glyph, label, keys):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(glyph)
        layout.addWidget(label)
        layout.addStretch()
        layout.addWidget(keys)


class WelcomeView(QWidget):
    new_file_requested = Signal()
    open_file_requested = Signal()
    open_folder_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("WelcomeView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        panel = QWidget()
        panel.setObjectName("WelcomePanel")
        panel.setMaximumWidth(480)
        content = QVBoxLayout(panel)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)

        brand = QHBoxLayout()
        brand.setSpacing(18)
        logo = QLabel()
        logo.setPixmap(QIcon(str(logos("piuma.svg"))).pixmap(QSize(64, 64)))
        logo.setFixedSize(64, 64)
        title = QLabel("Piuma")
        title.setObjectName("WelcomeTitle")
        brand.addWidget(logo)
        brand.addWidget(title)
        brand.addStretch()
        content.addLayout(brand)
        content.addSpacing(18)

        subtitle = QLabel("Create a file or open a project.")
        subtitle.setObjectName("WelcomeSubtitle")
        subtitle.setWordWrap(True)
        content.addWidget(subtitle)
        content.addSpacing(36)

        self.new_file = WelcomeAction("New file", "file.svg", QKeySequence(QKeySequence.StandardKey.New))
        self.open_file = WelcomeAction("Open file", "files.svg", QKeySequence(QKeySequence.StandardKey.Open))
        self.open_folder = WelcomeAction("Open folder", "folder-open.svg", QKeySequence("Ctrl+K, Ctrl+O"))
        self.new_file.clicked.connect(self.new_file_requested)
        self.open_file.clicked.connect(self.open_file_requested)
        self.open_folder.clicked.connect(self.open_folder_requested)
        for action in (self.new_file, self.open_file, self.open_folder):
            content.addWidget(action)
            content.addSpacing(8)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addStretch(2)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(panel, 1)
        row.addStretch()
        layout.addLayout(row)
        layout.addStretch(3)
