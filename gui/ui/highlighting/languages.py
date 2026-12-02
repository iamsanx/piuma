from pathlib import Path

from pygments.lexers import get_lexer_by_name, get_lexer_for_filename, guess_lexer
from pygments.lexers.special import TextLexer
from pygments.util import ClassNotFound


def lexer_for_file(path: str | Path, text: str):
    path = Path(path)
    if path.suffix.lower() == ".qss":
        return get_lexer_by_name("css")
    try:
        return get_lexer_for_filename(path.name, text)
    except ClassNotFound:
        if text.startswith("#!"):
            try:
                return guess_lexer(text)
            except ClassNotFound:
                pass
        return TextLexer()
