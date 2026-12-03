"""Bounded workspace search, including immutable snapshots of open buffers."""

import bisect
import os
import shutil
import subprocess
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from core.files import decode_text_file
from core.search import SearchError, SearchOptions, find_matches

EXCLUDED_DIRECTORIES = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".tox", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_FILES = 5000
MAX_RESULTS = 1000


@dataclass(frozen=True)
class WorkspaceDocument:
    path: Path
    text: str


@dataclass(frozen=True)
class WorkspaceSearchRequest:
    root: Path
    query: str
    options: SearchOptions = field(default_factory=SearchOptions)
    documents: tuple[WorkspaceDocument, ...] = ()


@dataclass(frozen=True)
class WorkspaceHit:
    path: Path
    start: int
    end: int
    line: int
    column: int
    preview: str
    source_text: str


@dataclass(frozen=True)
class WorkspaceSearchResult:
    hits: tuple[WorkspaceHit, ...] = ()
    files_searched: int = 0
    skipped_files: int = 0
    truncated: bool = False
    cancelled: bool = False
    error: str = ""


def _project_paths(root: Path) -> Iterator[Path]:
    git = shutil.which("git")
    if git:
        try:
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            result = subprocess.run([git, "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."],
                                    capture_output=True, timeout=5, creationflags=flags, check=False)
            if result.returncode == 0:
                for name in sorted(set(result.stdout.split(b"\0")) - {b""}):
                    yield root / os.fsdecode(name)
                return
        except (OSError, subprocess.TimeoutExpired):
            pass
    for folder, directories, filenames in os.walk(root, followlinks=False):
        directories[:] = sorted(name for name in directories if name not in EXCLUDED_DIRECTORIES and not (Path(folder) / name).is_symlink() and (Path(folder) / name).resolve() == (Path(folder) / name).absolute())
        for name in sorted(filenames):
            yield Path(folder) / name


def search_workspace(request: WorkspaceSearchRequest, cancel: threading.Event | None = None) -> WorkspaceSearchResult:
    root = request.root.resolve()
    if not root.is_dir():
        return WorkspaceSearchResult(error="The workspace folder is unavailable.")
    if not request.query:
        return WorkspaceSearchResult()
    if cancel is not None and cancel.is_set():
        return WorkspaceSearchResult(cancelled=True)
    try:
        find_matches("", request.query, request.options)
    except SearchError as error:
        return WorkspaceSearchResult(error=str(error))
    documents = {item.path.resolve(): item.text for item in request.documents if item.path.resolve().is_relative_to(root)}
    hits: list[WorkspaceHit] = []
    seen: set[Path] = set()
    searched = skipped = total = 0

    def result(*, truncated: bool = False, cancelled: bool = False) -> WorkspaceSearchResult:
        return WorkspaceSearchResult(tuple(hits), searched, skipped, truncated, cancelled)

    def paths() -> Iterator[Path]:
        yield from sorted(documents)
        yield from _project_paths(root)

    for candidate in paths():
        if cancel is not None and cancel.is_set():
            return result(cancelled=True)
        if candidate.is_symlink():
            continue
        path = candidate.resolve()
        if path in seen or not path.is_relative_to(root) or set(path.relative_to(root).parts[:-1]) & EXCLUDED_DIRECTORIES:
            continue
        seen.add(path)
        if len(seen) > MAX_FILES:
            return result(truncated=True)
        try:
            if path in documents:
                text = documents[path]
                size = len(text.encode("utf-8"))
            else:
                with path.open("rb") as source:
                    data = source.read(MAX_FILE_BYTES + 1)
                size = len(data)
                if size > MAX_FILE_BYTES:
                    skipped += 1
                    continue
                text = decode_text_file(path, data).text
            if size > MAX_FILE_BYTES:
                skipped += 1
                continue
        except (OSError, ValueError, LookupError):
            skipped += 1
            continue
        total += size
        if total > MAX_TOTAL_BYTES:
            return result(truncated=True)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        searched += 1
        starts = [0] + [index + 1 for index, char in enumerate(text) if char == "\n"]
        try:
            matches = find_matches(text, request.query, request.options)
        except SearchError as error:
            return WorkspaceSearchResult(tuple(hits), searched, skipped, truncated=True, error=f"{path.name}: {error}")
        for match in matches.matches:
            if cancel is not None and cancel.is_set():
                return result(cancelled=True)
            if len(hits) >= MAX_RESULTS:
                return result(truncated=True)
            line = bisect.bisect_right(starts, match.start)
            start = starts[line - 1]
            end = text.find("\n", start)
            preview = text[start:end if end >= 0 else len(text)].strip().expandtabs(4)
            hits.append(WorkspaceHit(path, match.start, match.end, line, match.start - start, preview[:200], text))
        if matches.truncated:
            return result(truncated=True)
    return result()
