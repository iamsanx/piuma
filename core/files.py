import codecs
import io
import re
import tokenize
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path


@dataclass(frozen=True)
class TextFile:
    path: Path
    text: str
    encoding: str
    newline: str
    disk_data: bytes | None = None


def read_text_file(path: str | Path, encoding: str | None = None) -> TextFile:
    path = Path(path)
    return decode_text_file(path, path.read_bytes(), encoding)


def decode_text_file(path: str | Path, data: bytes, encoding: str | None = None) -> TextFile:
    """Decode an already bounded read using the same rules as editor opening."""
    path = Path(path)
    if encoding is None:
        for marker, candidate in (
            (codecs.BOM_UTF32_LE, "utf-32"),
            (codecs.BOM_UTF32_BE, "utf-32"),
            (codecs.BOM_UTF8, "utf-8-sig"),
            (codecs.BOM_UTF16_LE, "utf-16"),
            (codecs.BOM_UTF16_BE, "utf-16"),
        ):
            if data.startswith(marker):
                encoding = candidate
                break
        else:
            if path.suffix.lower() in {".py", ".pyw"}:
                try:
                    encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
                except SyntaxError as error:
                    raise UnicodeError(str(error)) from error
            else:
                encoding = "utf-8"

    text = data.decode(encoding)
    if any(ord(char) < 32 and char not in "\t\n\r\f" for char in text):
        raise ValueError("This file contains binary data.")

    first_break = next((i for i, char in enumerate(text) if char in "\r\n"), None)
    newline = "\n"
    if first_break is not None:
        newline = "\r\n" if text.startswith("\r\n", first_break) else text[first_break]
    return TextFile(path.resolve(), text, encoding, newline, data)


def encode_text(text: str, encoding: str, newline: str, original: bytes | None = None) -> bytes:
    # Qt stores paragraph separators as LF. Keep the original terminators on
    # unchanged lines; edited and inserted lines use the first detected style.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    endings = [newline] * (len(lines) - 1)
    if original:
        previous = original.decode(encoding)
        old_endings = re.findall(r"\r\n|\r|\n", previous)
        old_lines = re.split(r"\r\n|\r|\n", previous)
        if len(set(old_endings)) > 1:
            matcher = SequenceMatcher(None, old_lines, lines, autojunk=False)
            for old_start, new_start, count in matcher.get_matching_blocks():
                for offset in range(count):
                    old_index, new_index = old_start + offset, new_start + offset
                    if old_index < len(old_endings) and new_index < len(endings):
                        endings[new_index] = old_endings[old_index]
    text = "".join(line + ending for line, ending in zip(lines, endings)) + lines[-1]
    if original:
        for name, marker, codec in (
            ("utf-32", codecs.BOM_UTF32_BE, "utf-32-be"),
            ("utf-32", codecs.BOM_UTF32_LE, "utf-32-le"),
            ("utf-16", codecs.BOM_UTF16_BE, "utf-16-be"),
            ("utf-16", codecs.BOM_UTF16_LE, "utf-16-le"),
        ):
            if encoding == name and original.startswith(marker):
                return marker + text.encode(codec)
    return text.encode(encoding)
