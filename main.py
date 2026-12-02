from PySide6.QtWidgets import QApplication

from gui.views.main import MainWindow

import sys


class Piuma:
    def __init__(self) -> None:
        self.version = "0.0.1 Alpha"
        self.app = QApplication()

    def run(self) -> None:
        self.window = MainWindow(version=self.version)
        self.window.showMaximized()

        sys.exit(self.app.exec())

if __name__ == "__main__":
    app = Piuma().run()