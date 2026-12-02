from PySide6.QtWidgets import QApplication

from gui.windows.main import MainWindow
from core.fonts import load_fonts
from core.paths import theme

import sys


class Piuma:
    def __init__(self) -> None:
        self.version = "0.0.1 Alpha"
        self.app = QApplication()
        stylesheet = theme("dark.qss").read_text(encoding="utf-8")
        self.app.setStyleSheet(stylesheet)

        load_fonts()

    def run(self) -> None:
        self.window = MainWindow(version=self.version)
        self.window.showMaximized()

        sys.exit(self.app.exec())

if __name__ == "__main__":
    app = Piuma().run()