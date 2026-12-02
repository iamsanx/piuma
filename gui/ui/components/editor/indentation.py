import io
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
