from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor, QTextDocument
from pygments.token import Comment, String

from gui.ui.highlighting.languages import lexer_for_file


PAIRS = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'", "`": "`"}


def in_literal(editor, cursor) -> bool:
    prefix = QTextCursor(cursor)
    prefix.movePosition(QTextCursor.MoveOperation.Start, QTextCursor.MoveMode.KeepAnchor)
    position = len(prefix.selectedText())
    text = editor.toPlainText()
    path = editor.document().metaInformation(QTextDocument.MetaInformation.DocumentUrl)
    lexer = lexer_for_file(path or "scratch.py", text)
    for start, token, value in lexer.get_tokens_unprocessed(text):
        end = start + len(value)
        if token in Comment and start <= position <= end:
            return True
        if token in String and start <= position < end:
            return True
        if start > position:
            break
    return False


def handle_pair(editor, event) -> bool:
    cursor = editor.textCursor()
    key = event.text()
    before = QTextCursor(cursor)
    before.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
    prefix = before.selectedText()
    after = QTextCursor(cursor)
    after.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
    following = after.selectedText()
    previous = prefix[-1:]
    escaped = (len(prefix) - len(prefix.rstrip("\\"))) % 2 == 1

    if event.key() == Qt.Key.Key_Backspace and not cursor.hasSelection():
        if previous in PAIRS and PAIRS[previous] == following and not escaped:
            cursor.beginEditBlock()
            cursor.deletePreviousChar()
            cursor.deleteChar()
            cursor.endEditBlock()
            editor.setTextCursor(cursor)
            return True
        return False

    if key in PAIRS and cursor.hasSelection():
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        reversed_selection = cursor.position() < cursor.anchor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        cursor.beginEditBlock()
        cursor.insertText(key + selected + PAIRS[key])
        cursor.endEditBlock()
        cursor.setPosition(end + 1 if reversed_selection else start + 1)
        cursor.setPosition(start + 1 if reversed_selection else end + 1, QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        return True

    if not cursor.hasSelection() and key in PAIRS.values() and key == following:
        if not (key in {'"', "'", "`"} and escaped):
            cursor.movePosition(QTextCursor.MoveOperation.NextCharacter)
            editor.setTextCursor(cursor)
            return True

    if key not in PAIRS or escaped:
        return False
    if key in {'"', "'", "`"} and (previous.isalnum() or previous == "_"):
        return False
    if following and not (following.isspace() or following in ")]},:;\"'`"):
        return False
    if in_literal(editor, cursor):
        return False

    cursor.beginEditBlock()
    cursor.insertText(key + PAIRS[key])
    cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
    cursor.endEditBlock()
    editor.setTextCursor(cursor)
    return True
