"""Resolve project definitions against an isolated snapshot of Python sources."""

import io
import os
import re
import sys
import tempfile
import threading
import tokenize
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_PROJECT_BYTES = 32 * 1024 * 1024
MAX_SOURCE_FILES = 2000
EXCLUDED_DIRECTORIES = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
PYTHON_SUFFIXES = {".py", ".pyw", ".pyi"}
_ANALYSIS_LOCK = threading.Lock()


@dataclass(frozen=True)
class SourceBuffer:
    path: Path
    text: str


@dataclass(frozen=True)
class DefinitionRequest:
    workspace: Path
    source: SourceBuffer
    line: int
    column: int
    buffers: tuple[SourceBuffer, ...] = ()


@dataclass(frozen=True)
class DefinitionLocation:
    path: Path
    line: int
    column: int
    name: str
    source_text: str


@dataclass(frozen=True)
class DefinitionResult:
    locations: tuple[DefinitionLocation, ...] = ()
    message: str = "No project definition found. Python built-ins are skipped."


class DefinitionError(ValueError):
    """The request cannot be analysed within the bounded project snapshot."""


def _normalized(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _snapshot_bytes(text: str) -> bytes:
    # Buffers are Unicode. Make coding cookies agree with the snapshot encoding.
    lines = text.splitlines(keepends=True)
    for index in range(min(2, len(lines))):
        lines[index] = re.sub(r"(^[ \t\f]*#.*?coding[:=][ \t]*)([-\w.]+)", r"\1utf-8", lines[index])
    return "".join(lines).encode("utf-8")


def _sources(request: DefinitionRequest, root: Path) -> dict[Path, str]:
    sources: dict[Path, str] = {}
    for buffer in (*request.buffers, request.source):
        path = buffer.path.resolve()
        if path.is_relative_to(root) and path.suffix.lower() in PYTHON_SUFFIXES:
            relative = path.relative_to(root)
            if not set(relative.parts[:-1]) & EXCLUDED_DIRECTORIES:
                sources[relative] = _normalized(buffer.text)
    for folder, directories, filenames in os.walk(root, followlinks=False):
        directories[:] = sorted(name for name in directories if name not in EXCLUDED_DIRECTORIES and not (Path(folder) / name).is_symlink() and (Path(folder) / name).resolve() == (Path(folder) / name).absolute())
        for name in sorted(filenames):
            path = Path(folder) / name
            if path.suffix.lower() not in PYTHON_SUFFIXES or path.is_symlink() or path.relative_to(root) in sources:
                continue
            with path.open("rb") as source:
                data = source.read(MAX_SOURCE_BYTES + 1)
            if len(data) > MAX_SOURCE_BYTES:
                raise DefinitionError(f"{path.name} exceeds the 2 MiB definition-analysis limit.")
            encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
            sources[path.relative_to(root)] = _normalized(data.decode(encoding))
            if len(sources) > MAX_SOURCE_FILES:
                raise DefinitionError("Project definition analysis is limited to 2,000 Python source files.")
    if len(sources) > MAX_SOURCE_FILES:
        raise DefinitionError("Project definition analysis is limited to 2,000 Python source files.")
    return sources


def _load_jedi() -> ModuleType:
    # Jedi's import raises the process-wide recursion limit. Preserve the host
    # editor's limit: nested regex compilation can overflow the Windows stack.
    previous_limit = sys.getrecursionlimit()
    try:
        import jedi
        return jedi
    finally:
        if sys.getrecursionlimit() != previous_limit:
            sys.setrecursionlimit(previous_limit)


def initialize_definition_engine() -> bool:
    """Load optional analysis support on the GUI thread before handling input."""
    with _ANALYSIS_LOCK:
        try:
            _load_jedi()
        except ImportError:
            return False
    return True


def resolve_definition(request: DefinitionRequest) -> DefinitionResult:
    try:
        jedi = _load_jedi()
    except ImportError:
        return DefinitionResult(message="Definition navigation requires Jedi. Install requirements.txt with Piuma's Python interpreter.")
    root, source_path = request.workspace.resolve(), request.source.path.resolve()
    if not root.is_dir() or not source_path.is_relative_to(root):
        return DefinitionResult(message="Open a workspace folder containing this Python file to navigate definitions.")
    if set(source_path.relative_to(root).parts[:-1]) & EXCLUDED_DIRECTORIES:
        return DefinitionResult(message="Definition navigation excludes environment and cache directories.")
    if source_path.suffix.lower() not in PYTHON_SUFFIXES:
        return DefinitionResult(message="Definition navigation supports Python documents.")
    lines = _normalized(request.source.text).split("\n")
    if not 1 <= request.line <= len(lines) or not 0 <= request.column <= len(lines[request.line - 1]):
        return DefinitionResult(message="The definition request no longer matches this document.")
    try:
        with _ANALYSIS_LOCK:
            sources = _sources(request, root)
            with tempfile.TemporaryDirectory(prefix="piuma-definitions-") as temporary:
                snapshot = Path(temporary).resolve()
                total = 0
                for relative, text in sources.items():
                    data = _snapshot_bytes(text)
                    total += len(data)
                    if len(data) > MAX_SOURCE_BYTES or total > MAX_PROJECT_BYTES:
                        raise DefinitionError("Definition snapshots are limited to 2 MiB per file and 32 MiB per project.")
                    target = snapshot / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
                active = snapshot / source_path.relative_to(root)
                # Jedi's parser cache is mutable. Keep all Script instances and
                # their results inside this serialized analysis section.
                project = jedi.Project(snapshot, sys_path=list(dict.fromkeys(map(str, (snapshot, snapshot / "src", active.parent)))),
                                       smart_sys_path=False, load_unsafe_extensions=False)
                script = jedi.Script(code=request.source.text, path=active, project=project)
                names = script.goto(request.line, request.column, follow_imports=True, follow_builtin_imports=False)
                locations: dict[tuple[Path, int, int], DefinitionLocation] = {}
                for name in names:
                    if name.module_path is None:
                        continue
                    path = Path(name.module_path).resolve()
                    if not path.is_relative_to(snapshot):
                        continue
                    relative = path.relative_to(snapshot)
                    if relative not in sources:
                        continue
                    line, column = name.line or 1, name.column or 0
                    location = DefinitionLocation(root / relative, line, column, name.name, sources[relative])
                    locations[(location.path, line, column)] = location
                targets = tuple(sorted(locations.values(), key=lambda item: (str(item.path), item.line, item.column)))
                return DefinitionResult(targets, "" if targets else DefinitionResult().message)
    except (OSError, ValueError, LookupError, SyntaxError, RecursionError) as error:
        return DefinitionResult(message=f"Could not resolve a definition: {error}")
