"""Typed, versioned crash snapshots, stored separately from project files."""

import base64
import codecs
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024


class RecoveryFormatError(ValueError):
    """The serialized snapshot does not match the supported recovery schema."""


@dataclass(frozen=True)
class RecoveryDocument:
    name: str
    text: str
    path: str | None = None
    encoding: str = "utf-8"
    newline: str = "\n"
    disk_data: bytes | None = None
    cursor: int = 0
    anchor: int = 0


@dataclass(frozen=True)
class RecoverySnapshot:
    workspace: str
    documents: tuple[RecoveryDocument, ...]
    active: int = 0


def _position(value: object) -> int:
    if type(value) is not int or value < 0:
        raise RecoveryFormatError("Invalid recovery cursor position.")
    return min(value, 2**31 - 1)


def _document(record: object) -> RecoveryDocument:
    if not isinstance(record, dict):
        raise RecoveryFormatError("Invalid recovery document.")
    name, text, path = record.get("name"), record.get("text"), record.get("path")
    if not isinstance(name, str) or not name or not isinstance(text, str):
        raise RecoveryFormatError("Invalid recovery document content.")
    if path is not None and (not isinstance(path, str) or "\0" in path or not Path(path).is_absolute()):
        raise RecoveryFormatError("Invalid recovery document path.")
    encoding, newline = record.get("encoding"), record.get("newline")
    if not isinstance(encoding, str) or newline not in ("\n", "\r", "\r\n"):
        raise RecoveryFormatError("Invalid recovery text format.")
    try:
        codecs.lookup(encoding)
        raw = record.get("disk_data")
        if raw is not None and not isinstance(raw, str):
            raise RecoveryFormatError("Invalid recovery disk baseline.")
        disk_data = base64.b64decode(raw, validate=True) if raw is not None else None
    except (LookupError, ValueError) as error:
        raise RecoveryFormatError("Invalid recovery encoding or disk baseline.") from error
    return RecoveryDocument(name, text, path, encoding, newline, disk_data,
                            _position(record.get("cursor")), _position(record.get("anchor")))


def load_snapshot(path: Path) -> RecoverySnapshot:
    with path.open("rb") as source:
        data = source.read(MAX_SNAPSHOT_BYTES + 1)
    if len(data) > MAX_SNAPSHOT_BYTES:
        raise RecoveryFormatError("Recovery snapshot is too large.")
    try:
        record = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise RecoveryFormatError("Unreadable recovery snapshot.") from error
    if not isinstance(record, dict) or type(record.get("version")) is not int or record["version"] != 1:
        raise RecoveryFormatError("Unsupported recovery snapshot version.")
    workspace, documents = record.get("workspace"), record.get("documents")
    if not isinstance(workspace, str) or "\0" in workspace or not isinstance(documents, list):
        raise RecoveryFormatError("Invalid recovery workspace or documents.")
    if len(documents) > 1000:
        raise RecoveryFormatError("Too many recovery documents.")
    active = _position(record.get("active"))
    if active >= max(1, len(documents)):
        raise RecoveryFormatError("Invalid active recovery document.")
    return RecoverySnapshot(workspace, tuple(_document(item) for item in documents), active)


class RecoveryStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.path = directory / f"{uuid4().hex}.json"

    def save(self, snapshot: RecoverySnapshot) -> None:
        if len(snapshot.documents) > 1000:
            raise RecoveryFormatError("Too many recovery documents.")
        records = []
        for document in snapshot.documents:
            records.append({
                "name": document.name, "text": document.text, "path": document.path,
                "encoding": document.encoding, "newline": document.newline,
                "disk_data": base64.b64encode(document.disk_data).decode("ascii") if document.disk_data is not None else None,
                "cursor": document.cursor, "anchor": document.anchor,
            })
        data = json.dumps({"version": 1, "workspace": snapshot.workspace,
                           "documents": records, "active": snapshot.active}, ensure_ascii=True).encode("utf-8")
        if len(data) > MAX_SNAPSHOT_BYTES:
            raise RecoveryFormatError("Recovery snapshot exceeds the 64 MiB limit.")
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.directory, suffix=".tmp", delete=False) as output:
                temporary = Path(output.name)
                output.write(data)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
