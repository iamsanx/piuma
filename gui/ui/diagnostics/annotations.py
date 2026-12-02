import re

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF


COLORS = {"error": ("#EF9AA7", "#30212B"), "warning": ("#E5C07B", "#302A20")}


def inline_message(diagnostic) -> str:
    if diagnostic.code == "F821":
        match = re.fullmatch(r"Undefined name [`'\"](.+)[`'\"]", diagnostic.message)
        if match:
            return f'"{match[1]}" is not defined'
    return diagnostic.message


def paint_annotations(editor, painter, clip) -> list:
    regions = []
    font = QFont(editor.font())
    font.setPointSizeF(max(1, font.pointSizeF() * 0.95))
    painter.setFont(font)
    metrics = QFontMetricsF(font)
    painter.setPen(Qt.PenStyle.NoPen)
    for row, diagnostics in editor.diagnostic_messages.items():
        block = editor.document().findBlockByNumber(row - 1)
        if not block.isValid() or not block.isVisible():
            continue
        layout = block.layout()
        if not layout.lineCount():
            continue
        line = layout.lineAt(layout.lineCount() - 1)
        block_rect = editor.blockBoundingGeometry(block).translated(editor.contentOffset())
        top = block_rect.top() + line.y()
        if top + line.height() < clip.top() or top > clip.bottom():
            continue
        left = block_rect.left() + line.naturalTextRect().right() + 24
        width = editor.viewport().width() - left - 12
        if width < metrics.horizontalAdvance("…") + 12:
            continue
        ordered = sorted(diagnostics, key=lambda item: item.severity != "error")
        message = inline_message(ordered[0])
        if len(ordered) > 1:
            message += f" (+{len(ordered) - 1})"
        visible = metrics.elidedText(message, Qt.TextElideMode.ElideRight, int(width - 12))
        rect = QRectF(left, top, min(width, metrics.horizontalAdvance(visible) + 12), line.height())
        foreground, background = COLORS[ordered[0].severity]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(rect, 3, 3)
        painter.setPen(QColor(foreground))
        painter.drawText(rect.adjusted(6, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter, visible)
        regions.append((rect, ordered))
    return regions
