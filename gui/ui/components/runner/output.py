import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit

from gui.ui.styles.fonts import editor_font


class RunOutput(QPlainTextEdit):
    file_requested = Signal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cwd = Path.cwd()
        self.setObjectName("RunOutput")
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setMaximumBlockCount(5000)
        self.setMouseTracking(True)
        self.document().setDocumentMargin(14)
        self.setFont(editor_font("JetBrains Mono", 13, self.logicalDpiY()))
        self.setPlaceholderText("Program output will appear here.")

    def append_output(self, text: str, channel="stdout") -> None:
        text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        scrollbar = self.verticalScrollBar()
        follow = scrollbar.value() >= scrollbar.maximum() - 2
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        char_format = QTextCharFormat()
        color = {"stderr": "#E58F9B", "input": "#B2A5D3", "meta": "#777783"}.get(channel, "#CED4DF")
        char_format.setForeground(QColor(color))
        cursor.insertText(text, char_format)
        if follow:
            scrollbar.setValue(scrollbar.maximum())

    def resizeEvent(self, event):
        scrollbar = self.verticalScrollBar()
        follow = scrollbar.value() >= scrollbar.maximum() - 2
        super().resizeEvent(event)
        if follow:
            scrollbar.setValue(scrollbar.maximum())

    def _location(self, point):
        line = self.cursorForPosition(point).block().text()
        match = re.search(r'File "(.+)", line (\d+)', line)
        if match:
            path = Path(match[1])
            if not path.is_absolute():
                path = self.cwd / path
            if path.is_file():
                return str(path.resolve()), int(match[2])
        return None

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        location = self._location(event.position().toPoint())
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if location else Qt.CursorShape.IBeamCursor)
        self.setToolTip("Ctrl+click to open this location" if location else "")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            location = self._location(event.position().toPoint())
            if location:
                self.file_requested.emit(*location)
                event.accept()
                return
        super().mousePressEvent(event)
