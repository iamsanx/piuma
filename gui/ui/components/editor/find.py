from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from core.search import (
    SearchError,
    SearchOptions,
    SearchResult,
    find_matches,
    replacement_edits,
    utf16_offsets,
)

if TYPE_CHECKING:
    from gui.ui.components.editor.tabs import EditorTabs, FileEditor


class FindReplacePanel(QFrame):
    def __init__(self, tabs: "EditorTabs") -> None:
        super().__init__()
        self.tabs = tabs
        self.editor: FileEditor | None = None
        self.requested = False
        self.context_visible = True
        self.result = SearchResult()
        self.ranges: tuple[tuple[int, int], ...] = ()
        self.offsets: tuple[int, ...] = (0,)
        self.current_index = -1
        self.setObjectName("FindPanel")
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.refresh)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Find in this file")
        self.query.setAccessibleName("Search text or regular expression")
        self.query.textChanged.connect(self._query_changed)
        self.query.returnPressed.connect(self.next_match)
        self.previous = QPushButton("Previous")
        self.previous.clicked.connect(lambda: self.next_match(True))
        self.next = QPushButton("Next")
        self.next.clicked.connect(self.next_match)
        close = QPushButton("Close")
        close.clicked.connect(self.close_search)
        first = QHBoxLayout()
        first.addWidget(QLabel("Find"))
        first.addWidget(self.query, 1)
        first.addWidget(self.previous)
        first.addWidget(self.next)
        first.addWidget(close)
        self.case = QCheckBox("Match case")
        self.words = QCheckBox("Whole word")
        self.regex = QCheckBox("Regex")
        self.regex.setToolTip(r"Python regular expressions; replacement groups: \1 or \\g<name>")
        flags = QHBoxLayout()
        for checkbox in (self.case, self.words, self.regex):
            flags.addWidget(checkbox)
            checkbox.toggled.connect(self._query_changed)
        self.status = QLabel()
        self.status.setObjectName("FindStatus")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setAccessibleName("Search results or error")
        flags.addStretch()
        flags.addWidget(self.status)
        self.replacement = QLineEdit()
        self.replacement.setPlaceholderText("Replace with")
        self.replacement.setAccessibleName("Replacement text")
        self.replace_one = QPushButton("Replace")
        self.replace_one.clicked.connect(self.replace_current)
        self.replace_all_button = QPushButton("Replace all")
        self.replace_all_button.clicked.connect(self.replace_all)
        self.replace_row = QFrame()
        third = QHBoxLayout(self.replace_row)
        third.setContentsMargins(0, 0, 0, 0)
        third.addWidget(QLabel("Replace"))
        third.addWidget(self.replacement, 1)
        third.addWidget(self.replace_one)
        third.addWidget(self.replace_all_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.addLayout(first)
        layout.addLayout(flags)
        layout.addWidget(self.replace_row)
        self.replace_row.hide()
        escape = QShortcut(QKeySequence("Escape"), self)
        escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        escape.activated.connect(self.close_search)
        tabs.currentChanged.connect(self._editor_changed)
        self.hide()

    def options(self) -> SearchOptions:
        return SearchOptions(self.case.isChecked(), self.words.isChecked(), self.regex.isChecked())

    def _query_changed(self, *_args: object) -> None:
        self.current_index = -1
        self._schedule()

    def _schedule(self, *_args: object) -> None:
        if self.requested:
            self.timer.start()

    def _editor_changed(self, _index: int) -> None:
        if self.editor is not None:
            self.editor.set_search_ranges(())
            self.editor.document().contentsChanged.disconnect(self._schedule)
        self.editor = self.tabs.current_editor()
        if self.editor is not None:
            self.editor.document().contentsChanged.connect(self._schedule)
        self.current_index = -1
        self._sync_visibility()
        self.refresh()

    def set_context_visible(self, visible: bool) -> None:
        if self.context_visible != visible:
            self.context_visible = visible
            self._sync_visibility()
            self.refresh()

    def _sync_visibility(self) -> None:
        self.setVisible(self.requested and self.context_visible and self.editor is not None)

    def open_find(self, replace: bool = False) -> None:
        if self.tabs.current_editor() is None:
            return
        self.requested = True
        self.replace_row.setVisible(replace)
        selected = self.tabs.current_editor().textCursor().selectedText()
        if selected and "\u2029" not in selected and len(selected) <= 200:
            self.query.setText(selected)
        self._sync_visibility()
        self.query.setFocus()
        self.query.selectAll()
        self.refresh()

    def open_replace(self) -> None:
        self.open_find(True)

    def close_search(self) -> None:
        self.requested = False
        self.timer.stop()
        self.hide()
        if self.editor is not None:
            self.editor.set_search_ranges(())
            self.editor.setFocus()

    def _message(self, text: str, error: bool = False) -> None:
        self.status.setText(text)
        self.status.setProperty("error", error)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def refresh(self) -> None:
        self.timer.stop()
        self.result = SearchResult()
        self.ranges = ()
        self.current_index = -1
        error = ""
        if self.editor is not None:
            self.editor.set_search_ranges(())
            if self.requested and self.context_visible:
                text = self.editor.text()
                try:
                    self.result = find_matches(text, self.query.text(), self.options())
                    self.offsets = utf16_offsets(text)
                    self.ranges = tuple((self.offsets[item.start], self.offsets[item.end]) for item in self.result.matches)
                    self.editor.set_search_ranges(self.ranges)
                except SearchError as problem:
                    error = str(problem)
        enabled = bool(self.ranges) and not error
        for control in (self.previous, self.next, self.replace_one):
            control.setEnabled(enabled)
        self.replace_all_button.setEnabled(enabled and not self.result.truncated)
        count = f"{len(self.ranges)}{'+' if self.result.truncated else ''} matches" if self.query.text() else ""
        self._message(error or count, bool(error))

    def next_match(self, backwards: bool = False) -> None:
        if not self.requested:
            self.open_find()
        if self.timer.isActive():
            self.refresh()
        if not self.ranges or self.editor is None:
            return
        cursor = self.editor.textCursor()
        selected = (cursor.selectionStart(), cursor.selectionEnd())
        if 0 <= self.current_index < len(self.ranges) and selected == self.ranges[self.current_index]:
            index = (self.current_index + (-1 if backwards else 1)) % len(self.ranges)
        elif backwards:
            index = next((i for i in range(len(self.ranges) - 1, -1, -1) if self.ranges[i][1] <= cursor.selectionStart()), len(self.ranges) - 1)
        else:
            index = next((i for i, span in enumerate(self.ranges) if span[0] >= cursor.selectionEnd()), 0)
        start, end = self.ranges[index]
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        self.editor.ensureCursorVisible()
        self.current_index = index
        self._message(f"{index + 1} of {len(self.ranges)}{'+' if self.result.truncated else ''}")

    def replace_current(self) -> None:
        if self.editor is None:
            return
        if self.timer.isActive():
            self.refresh()
        cursor = self.editor.textCursor()
        selected = (cursor.selectionStart(), cursor.selectionEnd())
        index = self.current_index
        if not (0 <= index < len(self.ranges) and self.ranges[index] == selected):
            index = next((i for i, span in enumerate(self.ranges) if span == selected), -1)
            if index < 0:
                self.next_match()
                return
        try:
            edits = replacement_edits(self.editor.text(), self.query.text(), self.replacement.text(), self.options())
        except SearchError as error:
            self._message(str(error), True)
            return
        edit = edits[index]
        cursor.beginEditBlock()
        cursor.insertText(edit.text)
        cursor.endEditBlock()
        self.editor.setTextCursor(cursor)
        self.refresh()
        self.next_match()

    def replace_all(self) -> None:
        if self.editor is None:
            return
        self.refresh()
        try:
            edits = replacement_edits(self.editor.text(), self.query.text(), self.replacement.text(), self.options())
        except SearchError as error:
            self._message(str(error), True)
            return
        if not edits:
            return
        cursor = QTextCursor(self.editor.document())
        cursor.beginEditBlock()
        for edit in reversed(edits):
            cursor.setPosition(self.offsets[edit.start])
            cursor.setPosition(self.offsets[edit.end], QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(edit.text)
        cursor.endEditBlock()
        self.refresh()
        self._message(f"Replaced {len(edits)} occurrence(s)")
