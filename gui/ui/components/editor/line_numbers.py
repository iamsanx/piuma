from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QPlainTextEdit, QWidget


class LineNumbers(QWidget):
    def __init__(self, editor: QPlainTextEdit):
        super().__init__(editor)
        self.editor = editor
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        editor.blockCountChanged.connect(self.update_width)
        editor.updateRequest.connect(self.update_area)
        editor.cursorPositionChanged.connect(self.update)
        editor.installEventFilter(self)
        self.update_width()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.editor:
            if event.type() == QEvent.Type.Resize:
                self.update_geometry()
            elif event.type() == QEvent.Type.FontChange:
                self.update_width()
        return super().eventFilter(watched, event)

    def sizeHint(self) -> QSize:
        digits = max(2, len(str(self.editor.blockCount())))
        width = self.editor.fontMetrics().horizontalAdvance("9") * digits + 24
        return QSize(width, 0)

    def update_width(self, _count: int = 0) -> None:
        width = self.sizeHint().width() if self.editor.options["line_numbers"] else 0
        self.editor.setViewportMargins(width, 0, 0, 0)
        self.update_geometry()
        self.update()

    def update_geometry(self) -> None:
        rect = self.editor.contentsRect()
        self.setGeometry(rect.left(), rect.top(), self.sizeHint().width(), rect.height())

    def update_area(self, rect, dy: int) -> None:
        if dy:
            self.scroll(0, dy)
        else:
            self.update(0, rect.y(), self.width(), rect.height())
        if rect.contains(self.editor.viewport().rect()):
            self.update_width()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(event.rect(), QColor("#18181B"))
        painter.setFont(self.editor.font())
        block = self.editor.firstVisibleBlock()
        active = self.editor.textCursor().blockNumber()
        top = self.editor.blockBoundingGeometry(block).translated(self.editor.contentOffset()).top()
        height = self.editor.fontMetrics().height()

        while block.isValid() and top <= event.rect().bottom():
            block_height = self.editor.blockBoundingRect(block).height()
            if block.isVisible() and top + block_height >= event.rect().top():
                severity = self.editor.diagnostic_lines.get(block.blockNumber() + 1)
                color = "#B2A5D3" if block.blockNumber() == active else "#646B79"
                if severity:
                    color = "#E58F9B" if severity == "error" else "#E5C07B"
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(color))
                    painter.drawEllipse(QRectF(2, top + height / 2 - 2, 4, 4))
                painter.setPen(QColor(color))
                painter.drawText(
                    QRectF(8, top, self.width() - 20, height),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop,
                    str(block.blockNumber() + 1),
                )
            top += block_height
            block = block.next()
