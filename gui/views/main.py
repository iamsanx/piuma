from PySide6.QtWidgets import QMainWindow, QWidget, QHBoxLayout, QVBoxLayout
from PySide6.QtGui import QIcon

from core.paths import icon


class MainWindow(QMainWindow):
    def __init__(self, version: str) -> None:
        super().__init__()

        self.setWindowTitle("Piuma")
        self.setWindowIcon(QIcon(str(icon("piuma.ico"))))