import codecs
import io
import tokenize
from dataclasses import dataclass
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
    data = path.read_bytes()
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
    text = text.replace("\n", newline)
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
