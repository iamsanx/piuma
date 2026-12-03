import io
import tokenize
from dataclasses import dataclass
from math import gcd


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


@dataclass(frozen=True)
class Indentation:
    """Detected values; None means the editor should use its user preference."""

    insert_spaces: bool | None = None
    tab_size: int | None = None

    def as_options(self) -> dict[str, bool | int]:
        options: dict[str, bool | int] = {}
        if self.insert_spaces is not None:
            options["insert_spaces"] = self.insert_spaces
        if self.tab_size is not None:
            options["tab_size"] = self.tab_size
        return options


def detect_indentation(text: str) -> Indentation:
    """Infer consistent indentation, leaving ambiguous files on user defaults."""
    prefixes: list[str] = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        prefix = line[:len(line) - len(line.lstrip(" \t"))]
        if prefix:
            prefixes.append(prefix)
    if not prefixes:
        return Indentation()
    tabs = sum(prefix.strip("\t") == "" for prefix in prefixes)
    spaces = sum(prefix.strip(" ") == "" for prefix in prefixes)
    if tabs == len(prefixes):
        return Indentation(insert_spaces=False)
    if spaces != len(prefixes):
        return Indentation()
    width = 0
    for prefix in prefixes:
        width = gcd(width, len(prefix))
    if width in (2, 4, 8):
        return Indentation(insert_spaces=True, tab_size=width)
    return Indentation()
