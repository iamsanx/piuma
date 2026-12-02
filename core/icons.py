from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

from core.paths import icon

class Color:
    inactive = "#A1A1AA"
    hovered = "#E4E4E7"
    active = "#B2A5D3"

def load_icon(name: str, color: str = Color.inactive, size: int = 48) -> QIcon:
    svg = icon(name).read_text(encoding="utf-8")
    svg = svg.replace("currentColor", color)

    renderer = QSvgRenderer(
        QByteArray(svg.encode("utf-8"))
    )

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()

    return QIcon(pixmap)