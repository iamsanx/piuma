"""Observe text documents without replacing their buffers automatically."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from core.files import TextFile

if TYPE_CHECKING:
    from gui.ui.components.editor.tabs import EditorTabs


@dataclass(frozen=True)
class ExternalChange:
    kind: Literal["changed", "missing", "unreadable"]
    message: str


@dataclass(frozen=True)
class FileStamp:
    modified: int
    created: int
    size: int
    inode: int

    @classmethod
    def read(cls, path: Path) -> "FileStamp":
        info = path.stat()
        return cls(info.st_mtime_ns, info.st_ctime_ns, info.st_size, info.st_ino)


@dataclass(frozen=True)
class Observation:
    file: TextFile
    stamp: FileStamp
    change: ExternalChange | None


class ExternalFileMonitor(QObject):
    changed = Signal()

    def __init__(self, tabs: "EditorTabs") -> None:
        super().__init__(tabs)
        self.tabs = tabs
        self.observations: dict[Path, Observation] = {}
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(lambda _path: self.poll(force=True))
        self.timer = QTimer(self)
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.poll)
        tabs.document_changed.connect(self.poll)
        self.timer.start()
        self.poll()

    def poll(self, force: bool = False) -> None:
        paths: set[Path] = set()
        changed = False
        for editor in self.tabs.text_editors():
            index = self.tabs.indexOf(editor)
            if editor.file is None:
                continue
            file = editor.file
            paths.add(file.path)
            try:
                stamp = FileStamp.read(file.path)
                previous = self.observations.get(file.path)
                if not force and previous is not None and previous.file is file and previous.stamp == stamp:
                    change = previous.change
                else:
                    data = file.path.read_bytes()
                    change = ExternalChange("changed", "Changed on disk. Reload to view the external version.") if file.disk_data is not None and data != file.disk_data else None
                    self.observations[file.path] = Observation(file, stamp, change)
            except FileNotFoundError:
                change = ExternalChange("missing", "Deleted or moved on disk. Your open buffer is preserved.")
                self.observations.pop(file.path, None)
            except OSError as error:
                change = ExternalChange("unreadable", f"Cannot read the disk file: {error}")
                self.observations.pop(file.path, None)
            if editor.external_change != change:
                editor.external_change = change
                self.tabs.setTabToolTip(index, str(file.path) + ("\n" + change.message if change else ""))
                changed = True
        self.observations = {path: state for path, state in self.observations.items() if path in paths}
        desired = {str(path.parent) for path in paths if path.parent.is_dir()}
        # Watch directories so the monitor never holds an open file handle that
        # can interfere with atomic replacement on Windows. Stat polling covers
        # content changes on platforms that do not signal directory updates.
        watched = set(self.watcher.files()) | set(self.watcher.directories())
        if watched - desired:
            self.watcher.removePaths(sorted(watched - desired))
        if desired - watched:
            self.watcher.addPaths(sorted(desired - watched))
        if changed:
            self.changed.emit()

    def stop(self) -> None:
        self.timer.stop()
        watched = self.watcher.files() + self.watcher.directories()
        if watched:
            self.watcher.removePaths(watched)
