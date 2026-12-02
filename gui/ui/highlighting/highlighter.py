from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QSyntaxHighlighter, QTextDocument

from .languages import lexer_for_file
from .theme import token_format
from .tokens import block_spans


class SyntaxHighlighter(QSyntaxHighlighter):
    def __init__(self, document: QTextDocument, path: str | Path):
        self._path = path
        self._blocks = []
        self._refreshing = False
        self._enabled = True
        super().__init__(document)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._refresh)
        document.contentsChange.connect(self._contents_changed)
        self._refresh()

    def set_enabled(self, enabled: bool) -> None:
        if self._enabled == enabled:
            return
        self._enabled = enabled
        if enabled:
            self._refresh()
        else:
            self._timer.stop()
            self._blocks = []
            self._refreshing = True
            try:
                self.rehighlight()
            finally:
                self._refreshing = False

    def set_path(self, path: str | Path) -> None:
        self._path = path
        self._refresh()

    def _contents_changed(self, position: int, removed: int, added: int) -> None:
        if not self._enabled or self._refreshing or not (removed or added):
            return
        self._blocks = []
        self._timer.start()

    def _refresh(self) -> None:
        self._timer.stop()
        if not self._enabled:
            return
        text = self.document().toPlainText()
        lexer = lexer_for_file(self._path, text)
        self._blocks = block_spans(text, lexer)
        self._refreshing = True
        try:
            self.rehighlight()
        finally:
            self._refreshing = False

    def highlightBlock(self, text: str) -> None:
        block = self.currentBlock().blockNumber()
        if block < len(self._blocks):
            for start, length, token in self._blocks[block]:
                self.setFormat(start, length, token_format(token))
