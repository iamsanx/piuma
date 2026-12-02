from PySide6.QtWidgets import QMainWindow, QSplitter
from PySide6.QtGui import QIcon

from PySide6.QtCore import Qt

from core.paths import logos
from ..views.editor import PiumaEditor
from ..views.sidebar import PiumaSidebar


class MainWindow(QMainWindow):
    def __init__(self, version: str) -> None:
        super().__init__()

        self.setWindowTitle("Piuma")
        self.setWindowIcon(QIcon(str(logos("piuma.ico"))))
        self.resize(1280, 720)

        self.sidebar = PiumaSidebar()
        self.editor = PiumaEditor()

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.sidebar)
        splitter.addWidget(self.editor)

        splitter.setSizes([240, 1040])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setHandleWidth(1)

        self.setCentralWidget(splitter)
