from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton


class Toggle(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(44, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        track = "#A49BC7" if self.isChecked() else "#3B3B46"
        painter.setBrush(QColor(track if self.isEnabled() else "#29292F"))
        painter.drawRoundedRect(QRectF(2, 3, 40, 20), 10, 10)
        painter.setBrush(QColor("#18181B" if self.isChecked() else "#B3B3BF"))
        painter.drawEllipse(QRectF(25 if self.isChecked() else 5, 6, 14, 14))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#C9BCE7"), 1))
            painter.drawRoundedRect(QRectF(0.5, 0.5, 43, 25), 12, 12)
