from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSizePolicy


class FolderHeader(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._name = ""
        self.setObjectName("ExplorerFolder")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(28)
        self.setContentsMargins(14, 0, 10, 0)

    def set_folder(self, path: Path) -> None:
        self._name = path.name or str(path)
        self.setToolTip(str(path))
        self._update_text()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_text()

    def _update_text(self) -> None:
        self.setText(self.fontMetrics().elidedText(
            self._name, Qt.TextElideMode.ElideRight, max(0, self.contentsRect().width()),
        ))
