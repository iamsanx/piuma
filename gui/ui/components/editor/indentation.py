import io
from math import gcd
import tokenize


def next_indent(line: str, tab_size: int = 4, insert_spaces: bool = True) -> str:
    indent = line[:len(line) - len(line.lstrip(" \t"))]
    last = None
    try:
        for token in tokenize.generate_tokens(io.StringIO(line).readline):
            if token.type not in {
                tokenize.INDENT, tokenize.DEDENT, tokenize.NEWLINE,
                tokenize.NL, tokenize.COMMENT, tokenize.ENDMARKER,
            }:
                last = token
    except (tokenize.TokenError, IndentationError):
        pass

    if last and last.type == tokenize.OP and last.string in {":", "(", "[", "{"}:
        indent += "\t" if "\t" in indent or not insert_spaces else " " * tab_size
    return indent


def detect_indentation(text: str) -> dict:
    """Infer consistent indentation, leaving ambiguous files on user defaults."""
    prefixes = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        prefix = line[:len(line) - len(line.lstrip(" \t"))]
        if prefix:
            prefixes.append(prefix)
    if not prefixes:
        return {}
    tabs = sum(prefix.strip("\t") == "" for prefix in prefixes)
    spaces = sum(prefix.strip(" ") == "" for prefix in prefixes)
    if tabs == len(prefixes):
        return {"insert_spaces": False}
    if spaces != len(prefixes):
        return {}
    width = 0
    for prefix in prefixes:
        width = gcd(width, len(prefix))
    if width in (2, 4, 8):
        return {"insert_spaces": True, "tab_size": width}
    return {}
