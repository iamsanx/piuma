import sys

from PySide6.QtWidgets import QApplication

from core.version import APP_VERSION
from gui.ui.styles.fonts import load_fonts
from gui.ui.styles.theme import apply_theme
from gui.windows.main import MainWindow


class Piuma:
    def __init__(self) -> None:
        self.version = APP_VERSION.display
        self.app = QApplication()
        self.app.setApplicationVersion(APP_VERSION.number)
        load_fonts()
        apply_theme(self.app)

    def run(self) -> None:
        self.window = MainWindow(version=self.version)
        self.window.showMaximized()

        sys.exit(self.app.exec())

if __name__ == "__main__":
    app = Piuma().run()