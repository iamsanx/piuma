"""Compact result snippets with source-aware highlighting."""

from dataclasses import dataclass

from PySide6.QtCore import QModelIndex, QPointF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QTextCharFormat,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import (
    QApplication,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

from core.workspace_search import WorkspaceHit

COUNT_ROLE = int(Qt.ItemDataRole.UserRole) + 1


@dataclass(frozen=True)
class MatchPreview:
    text: str
    start: int
    end: int


def preview_for_hit(hit: WorkspaceHit) -> MatchPreview:
    line_start = hit.source_text.rfind("\n", 0, hit.start) + 1
    line_end = hit.source_text.find("\n", hit.start)
    if line_end < 0:
        line_end = len(hit.source_text)
    line = hit.source_text[line_start:line_end]
    column = hit.start - line_start
    indent = min(len(line) - len(line.lstrip()), column)
    cut = max(indent, column - 16)
    prefix = "…" if cut > indent else ""
    before = line[cut:column].expandtabs(4)
    matched = line[column:min(hit.end - line_start, len(line))].expandtabs(4)[:100]
    after = line[column + min(hit.end - hit.start, len(line) - column):].expandtabs(4)[:100]
    text = prefix + before + matched + after
    start = len(prefix + before)
    return MatchPreview(text, start, start + len(matched))


class SearchResultDelegate(QStyledItemDelegate):
    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        size = super().sizeHint(option, index)
        return QSize(size.width(), max(24, option.fontMetrics.height() + 8))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        state = QStyleOptionViewItem(option)
        self.initStyleOption(state, index)
        text, icon = state.text, state.icon
        state.text = ""
        state.icon = QIcon()
        style = state.widget.style() if state.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, state, painter, state.widget)
        painter.save()
        painter.setClipRect(option.rect)
        rect = option.rect.adjusted(3, 0, -6, 0)
        selected = bool(state.state & QStyle.StateFlag.State_Selected)
        painter.setFont(state.font)
        painter.setPen(QColor("#F0EBF6" if selected else "#C9C4D0"))
        hit = index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(hit, WorkspaceHit):
            if not icon.isNull():
                icon.paint(painter, rect.x(), rect.center().y() - 8, 16, 16)
                rect.adjust(22, 0, 0, 0)
            count = str(index.data(COUNT_ROLE) or "")
            badge_width = state.fontMetrics.horizontalAdvance(count) + 12
            badge = rect.adjusted(max(0, rect.width() - badge_width), 4, 0, -4)
            painter.setBrush(QColor("#4C405E" if selected else "#34303D"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(badge, 7, 7)
            painter.setPen(QColor("#E3DCEC"))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, count)
            rect.setRight(badge.left() - 7)
            label = state.fontMetrics.elidedText(text, Qt.TextElideMode.ElideRight, max(0, rect.width()))
            painter.drawText(rect, Qt.AlignmentFlag.AlignVCenter, label)
        else:
            preview = preview_for_hit(hit)
            number = f"{hit.line}  "
            painter.setPen(QColor("#A49BAC"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignVCenter, number)
            rect.adjust(state.fontMetrics.horizontalAdvance(number), 0, 0, 0)
            if not preview.text:
                painter.restore()
                return
            layout = QTextLayout(preview.text, state.font)
            text_options = QTextOption()
            text_options.setWrapMode(QTextOption.WrapMode.NoWrap)
            layout.setTextOption(text_options)
            highlight = QTextLayout.FormatRange()
            highlight.start = len(preview.text[:preview.start].encode("utf-16-le")) // 2
            highlight.length = len(preview.text[preview.start:preview.end].encode("utf-16-le")) // 2
            highlight.format = QTextCharFormat()
            highlight.format.setBackground(QColor("#69522B"))
            highlight.format.setForeground(QColor("#FFE1A8"))
            layout.setFormats([highlight])
            layout.beginLayout()
            line = layout.createLine()
            line.setLineWidth(max(1, rect.width()))
            layout.endLayout()
            painter.setPen(QColor("#F0EBF6" if selected else "#C9C4D0"))
            painter.setClipRect(rect)
            layout.draw(painter, QPointF(rect.left(), rect.center().y() - line.height() / 2))
        painter.restore()
