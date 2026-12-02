from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QTextCursor, QTextDocument

from .indentation import next_indent
from .pairs import PAIRS, handle_pair, in_literal


class EditorCommands(QObject):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        editor.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if self.editor.isReadOnly():
            return False
        if event.type() == QEvent.Type.ShortcutOverride:
            if self.is_comment_shortcut(event):
                event.accept()
                return True
            return False
        if event.type() != QEvent.Type.KeyPress:
            return False
        key = event.key()
        modifiers = event.modifiers()
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        alt = bool(modifiers & Qt.KeyboardModifier.AltModifier)
        if modifiers & Qt.KeyboardModifier.MetaModifier:
            return False

        if alt and not ctrl and key in {Qt.Key.Key_Up, Qt.Key.Key_Down}:
            self.move_lines(-1 if key == Qt.Key.Key_Up else 1, duplicate=shift)
        elif ctrl and not alt and key in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
            self.new_line(above=shift, below=not shift)
        elif ctrl and shift and not alt and key == Qt.Key.Key_K:
            self.delete_lines()
        elif self.is_comment_shortcut(event):
            self.toggle_comment()
        elif not ctrl and not alt and key in {Qt.Key.Key_Tab, Qt.Key.Key_Backtab}:
            self.indent_lines(backwards=shift or key == Qt.Key.Key_Backtab)
        elif not ctrl and not alt and key in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
            self.new_line()
        elif not ctrl and not alt and key == Qt.Key.Key_Home:
            self.smart_home(shift)
        elif ((not ctrl and not alt) or (ctrl and alt and event.text())) and self.editor.options["auto_pairs"] and handle_pair(self.editor, event):
            pass
        elif not ctrl and not alt and key == Qt.Key.Key_Backspace and self.unindent_backspace():
            pass
        else:
            return False
        event.accept()
        self.editor.ensureCursorVisible()
        return True

    @staticmethod
    def is_comment_shortcut(event) -> bool:
        modifiers = event.modifiers()
        return (
            bool(modifiers & Qt.KeyboardModifier.ControlModifier)
            and not modifiers & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)
            and (event.key() in {Qt.Key.Key_Slash, Qt.Key.Key_Colon} or event.text() == "/")
        )

    def selected_blocks(self):
        cursor = self.editor.textCursor()
        document = self.editor.document()
        first = document.findBlock(cursor.selectionStart())
        end = cursor.selectionEnd() - (1 if cursor.hasSelection() else 0)
        last = document.findBlock(end)
        blocks = []
        block = first
        while block.isValid() and block.blockNumber() <= last.blockNumber():
            blocks.append(block)
            block = block.next()
        return blocks

    def new_line(self, above=False, below=False) -> None:
        cursor = self.editor.textCursor()
        if above:
            indent = cursor.block().text()
            indent = indent[:len(indent) - len(indent.lstrip(" \t"))]
            cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            position = cursor.position()
            cursor.beginEditBlock()
            cursor.insertText(indent + "\n")
            cursor.setPosition(position + len(indent))
            cursor.endEditBlock()
        else:
            if below:
                cursor.clearSelection()
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            prefix = QTextCursor(cursor)
            prefix.setPosition(cursor.selectionStart())
            prefix.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
            text = prefix.selectedText()
            indent = next_indent(text, self.editor.options["tab_size"], self.editor.options["insert_spaces"])
            if not self.editor.options["auto_indent"]:
                indent = ""
            suffix = QTextCursor(cursor)
            suffix.setPosition(cursor.selectionEnd())
            suffix.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
            paired = (
                text[-1:] in "([{"
                and bool(text)
                and PAIRS[text[-1]] == suffix.selectedText()
                and self.editor.options["auto_indent"]
                and not in_literal(self.editor, prefix)
            )
            base = text[:len(text) - len(text.lstrip(" \t"))]
            cursor.beginEditBlock()
            cursor.insertText("\n" + indent)
            position = cursor.position()
            if paired:
                cursor.insertText("\n" + base)
                cursor.setPosition(position)
            cursor.endEditBlock()
        self.editor.setTextCursor(cursor)

    def indent_lines(self, backwards=False) -> None:
        saved = self.editor.textCursor()
        if not saved.hasSelection() and not backwards:
            line = saved.block().text()
            prefix = line[:len(line) - len(line.lstrip(" \t"))]
            column = saved.positionInBlock()
            size = self.editor.options["tab_size"]
            use_tabs = "\t" in prefix or not self.editor.options["insert_spaces"]
            saved.insertText("\t" if use_tabs else " " * (size - column % size))
            self.editor.setTextCursor(saved)
            return
        blocks = self.selected_blocks()
        cursor = QTextCursor(saved)
        cursor.beginEditBlock()
        for block in blocks:
            cursor.setPosition(block.position())
            text = block.text()
            if backwards:
                count = 1 if text.startswith("\t") else min(self.editor.options["tab_size"], len(text) - len(text.lstrip(" ")))
                cursor.setPosition(block.position() + count, QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
            else:
                indent = text[:len(text) - len(text.lstrip(" \t"))]
                cursor.insertText("\t" if "\t" in indent or not self.editor.options["insert_spaces"] else " " * self.editor.options["tab_size"])
        cursor.endEditBlock()
        if saved.hasSelection():
            self.select_blocks(blocks[0].blockNumber(), len(blocks))
        else:
            self.editor.setTextCursor(saved)

    def unindent_backspace(self) -> bool:
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            return False
        prefix = QTextCursor(cursor)
        prefix.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
        text = prefix.selectedText()
        if not text or text.strip(" "):
            return False
        count = (len(text) - 1) % self.editor.options["tab_size"] + 1
        cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter, QTextCursor.MoveMode.KeepAnchor, count)
        cursor.removeSelectedText()
        self.editor.setTextCursor(cursor)
        return True

    def smart_home(self, select=False) -> None:
        cursor = self.editor.textCursor()
        text = cursor.block().text()
        indent = len(text) - len(text.lstrip(" \t"))
        column = 0 if cursor.positionInBlock() == indent else indent
        mode = QTextCursor.MoveMode.KeepAnchor if select else QTextCursor.MoveMode.MoveAnchor
        cursor.setPosition(cursor.block().position() + column, mode)
        self.editor.setTextCursor(cursor)

    def select_blocks(self, first: int, count: int, column=None) -> None:
        document = self.editor.document()
        block = document.findBlockByNumber(first)
        cursor = QTextCursor(block)
        if column is not None:
            cursor.setPosition(block.position() + min(column, block.length() - 1))
        else:
            last = document.findBlockByNumber(first + count - 1)
            cursor.setPosition(last.position() + last.length() - 1, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)

    def move_lines(self, direction: int, duplicate=False) -> None:
        blocks = self.selected_blocks()
        first, last = blocks[0], blocks[-1]
        original = self.editor.textCursor()
        column = None if original.hasSelection() else original.positionInBlock()
        current_line = original.blockNumber() - first.blockNumber()
        target = first.blockNumber()
        cursor = QTextCursor(self.editor.document())
        cursor.setPosition(first.position())
        cursor.setPosition(last.position() + last.length() - 1, QTextCursor.MoveMode.KeepAnchor)
        text = cursor.selectedText().replace("\u2029", "\n")
        if duplicate:
            replacement = text + "\n" + text
            if direction > 0:
                target += len(blocks)
        elif direction < 0 and first.previous().isValid():
            previous = first.previous()
            replacement = text + "\n" + previous.text()
            cursor.setPosition(previous.position())
            cursor.setPosition(last.position() + last.length() - 1, QTextCursor.MoveMode.KeepAnchor)
            target -= 1
        elif direction > 0 and last.next().isValid():
            following = last.next()
            replacement = following.text() + "\n" + text
            cursor.setPosition(first.position())
            cursor.setPosition(following.position() + following.length() - 1, QTextCursor.MoveMode.KeepAnchor)
            target += 1
        else:
            return
        cursor.beginEditBlock()
        cursor.insertText(replacement)
        cursor.endEditBlock()
        self.select_blocks(target + (current_line if column is not None else 0), len(blocks), column)

    def delete_lines(self) -> None:
        blocks = self.selected_blocks()
        first, last = blocks[0], blocks[-1]
        cursor = QTextCursor(self.editor.document())
        start = first.position()
        if last.next().isValid():
            end = last.next().position()
        else:
            end = last.position() + last.length() - 1
            if first.previous().isValid():
                start -= 1
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cursor.removeSelectedText()
        self.editor.setTextCursor(cursor)

    def toggle_comment(self) -> None:
        path = self.editor.document().metaInformation(QTextDocument.MetaInformation.DocumentUrl)
        suffix = Path(path).suffix.lower()
        if suffix in {".js", ".jsx", ".ts", ".tsx", ".c", ".cpp", ".h", ".cs", ".java", ".rs", ".go"}:
            marker = "//"
        elif suffix in {".py", ".pyw", ".sh", ".bash", ".yaml", ".yml", ".toml", ".rb", ".pl", ""}:
            marker = "#"
        else:
            return
        saved = self.editor.textCursor()
        blocks = [block for block in self.selected_blocks() if block.text().strip()]
        if not blocks:
            return
        uncomment = all(block.text().lstrip().startswith(marker) for block in blocks)
        column = min(len(block.text()) - len(block.text().lstrip(" \t")) for block in blocks)
        cursor = QTextCursor(saved)
        cursor.beginEditBlock()
        for block in blocks:
            text = block.text()
            offset = len(text) - len(text.lstrip(" \t")) if uncomment else column
            cursor.setPosition(block.position() + offset)
            if uncomment:
                count = len(marker) + (1 if text[offset + len(marker):].startswith(" ") else 0)
                cursor.setPosition(cursor.position() + count, QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
            else:
                cursor.insertText(marker + " ")
        cursor.endEditBlock()
        self.editor.setTextCursor(saved)
