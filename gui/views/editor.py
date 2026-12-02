from PySide6.QtGui import QFont
from PySide6.QtWidgets import QPlainTextEdit, QWidget


class PiumaEditor(QPlainTextEdit):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._setup_editor()

    def _setup_editor(self) -> None:
        font = QFont("JetBrains Mono")
        font.setPixelSize(14)
        font.setWeight(QFont.Weight.Medium)

        self.setFont(font)
        self.setTabStopDistance(
            self.fontMetrics().horizontalAdvance(" ") * 4
        )

        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setCenterOnScroll(False)
        self.document().setDocumentMargin(12)

        self.setStyleSheet("""
            QPlainTextEdit {
                background-color: #18181B;
                color: #E4E4E7;
                selection-background-color: #51425E;
                selection-color: #FFFFFF;
                border: none;
            }
        """)

    def text(self) -> str:
        return self.toPlainText()

    def set_text(self, content: str) -> None:
        self.setPlainText(content)