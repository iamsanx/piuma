from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QMouseEvent,
    QPainter,
    QTextCursor,
    QTextFormat,
    QTextOption,
)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from gui.ui.components.editor.commands import EditorCommands
from gui.ui.components.editor.line_numbers import LineNumbers
from gui.ui.diagnostics.annotations import paint_annotations
from gui.ui.settings.store import DEFAULTS
from gui.ui.styles.fonts import editor_font


class PiumaEditor(QPlainTextEdit):
    definition_requested = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._definition_context_menu = False
        self.options = dict(DEFAULTS)
        self._diagnostic_selections = []
        self._search_selections = []
        self.diagnostic_lines = {}
        self.diagnostic_messages = {}
        self.diagnostic_regions = []
        self._setup_editor()
        self.line_numbers = LineNumbers(self)
        self.commands = EditorCommands(self)
        self.cursorPositionChanged.connect(self._highlight_current_line)
        self.apply_settings(self.options)

    def _setup_editor(self) -> None:
        self.setFont(editor_font(DEFAULTS["font_family"], DEFAULTS["font_size"], self.logicalDpiY()))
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

    def apply_settings(self, values) -> None:
        self.options.update(values)
        self.setFont(editor_font(values["font_family"], values["font_size"], self.logicalDpiY()))
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * values["tab_size"])
        self.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth if values["word_wrap"]
            else QPlainTextEdit.LineWrapMode.NoWrap
        )
        self.setCursorWidth(values["cursor_width"])
        self.line_numbers.setVisible(values["line_numbers"])
        self.line_numbers.update_width()
        option = self.document().defaultTextOption()
        flags = option.flags()
        if values["show_whitespace"]:
            flags |= QTextOption.Flag.ShowTabsAndSpaces
        else:
            flags &= ~QTextOption.Flag.ShowTabsAndSpaces
        option.setFlags(flags)
        self.document().setDefaultTextOption(option)
        self._highlight_current_line()

    def _highlight_current_line(self) -> None:
        selections = []
        if self.options["highlight_current_line"]:
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor("#202027"))
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            selections.append(selection)
        for row, severity in self.diagnostic_lines.items():
            block = self.document().findBlockByNumber(row - 1)
            if not block.isValid():
                continue
            selection = QTextEdit.ExtraSelection()
            selection.cursor = QTextCursor(block)
            selection.format.setBackground(QColor("#261E25" if severity == "error" else "#26231D"))
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selections.append(selection)
        self.setExtraSelections(selections + self._diagnostic_selections + self._search_selections)

    def set_search_ranges(self, ranges: tuple[tuple[int, int], ...]) -> None:
        selections = []
        for start, end in ranges:
            selection = QTextEdit.ExtraSelection()
            selection.cursor = QTextCursor(self.document())
            selection.cursor.setPosition(start)
            selection.cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            selection.format.setBackground(QColor("#51452C"))
            selections.append(selection)
        self._search_selections = selections
        self._highlight_current_line()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        modifiers = event.modifiers()
        if (event.button() == Qt.MouseButton.RightButton
                and modifiers & Qt.KeyboardModifier.ControlModifier
                and not modifiers & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)):
            cursor = self.cursorForPosition(event.position().toPoint())
            prefix = cursor.block().text().encode("utf-16-le")[:cursor.positionInBlock() * 2]
            column = len(prefix.decode("utf-16-le", errors="ignore"))
            self._definition_context_menu = True
            self.definition_requested.emit(cursor.blockNumber() + 1, column)
            event.accept()
            return
        self._definition_context_menu = False
        super().mousePressEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        if self._definition_context_menu and event.reason() == QContextMenuEvent.Reason.Mouse:
            self._definition_context_menu = False
            event.accept()
            return
        super().contextMenuEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        painter.setClipRect(event.rect())
        regions = paint_annotations(self, painter, self.viewport().rect())
        self.diagnostic_regions = regions

    def set_diagnostics(self, selections, lines, messages) -> None:
        self._diagnostic_selections = selections
        self.diagnostic_lines = lines
        self.diagnostic_messages = messages
        self.diagnostic_regions = []
        self._highlight_current_line()
        self.line_numbers.update()
        self.viewport().update()

    def text(self) -> str:
        return self.toPlainText()

    def set_text(self, content: str) -> None:
        self.setPlainText(content)
