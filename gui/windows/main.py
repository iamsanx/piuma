from PySide6.QtWidgets import QInputDialog, QMainWindow, QMessageBox, QSplitter
from PySide6.QtGui import QIcon

from PySide6.QtCore import Qt

from core.files import read_text_file
from core.paths import logos
from gui.ui.components.editor.tabs import EditorTabs
from ..views.sidebar import PiumaSidebar


class MainWindow(QMainWindow):
    def __init__(self, version: str) -> None:
        super().__init__()

        self.setWindowTitle("Piuma")
        self.setWindowIcon(QIcon(str(logos("piuma.ico"))))
        self.resize(1280, 720)

        self.sidebar = PiumaSidebar()
        self.tabs = EditorTabs()
        self.sidebar.file_opened.connect(self.open_file)
        self.tabs.document_changed.connect(self._update_title)
        self.setWindowTitle("Piuma[*]")

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.sidebar)
        splitter.addWidget(self.tabs)

        splitter.setSizes([240, 1040])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setHandleWidth(1)

        self.setCentralWidget(splitter)

    def open_file(self, path: str) -> None:
        index = self.tabs.find_file(path)
        if index >= 0:
            self.tabs.setCurrentIndex(index)
            self.tabs.currentWidget().setFocus()
            return

        encoding = None
        while True:
            try:
                file = read_text_file(path, encoding)
                break
            except (UnicodeError, LookupError):
                encoding, accepted = QInputDialog.getText(
                    self,
                    "Encodage du fichier",
                    "Impossible de décoder le fichier. Encodage à utiliser :",
                    text=encoding or "windows-1252",
                )
                if not accepted or not encoding.strip():
                    return
                encoding = encoding.strip()
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Ouverture impossible", str(error))
                return

        self.tabs.add_file(file)

    def _update_title(self) -> None:
        editor = self.tabs.currentWidget()
        if editor is None:
            self.setWindowTitle("Piuma[*]")
            self.setWindowModified(False)
            return
        self.setWindowTitle(f"{editor.file.path.name}[*] | Piuma")
        self.setWindowModified(editor.document().isModified())

    def closeEvent(self, event) -> None:
        for index in range(self.tabs.count()):
            if not self.tabs.confirm_close(self.tabs.widget(index)):
                event.ignore()
                return
        event.accept()
