from PySide6.QtWidgets import QApplication

from gui.windows.main import MainWindow
from gui.ui.styles.fonts import load_fonts
from gui.ui.styles.theme import apply_theme

import sys


class Piuma:
    def __init__(self) -> None:
        self.version = "0.0.1 Alpha"
        self.app = QApplication()
        apply_theme(self.app)

        load_fonts()

    def run(self) -> None:
        self.window = MainWindow(version=self.version)
        self.window.showMaximized()

        sys.exit(self.app.exec())

if __name__ == "__main__":
    app = Piuma().run()