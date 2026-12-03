"""Asynchronous definition navigation that ignores stale source/target buffers."""

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QInputDialog

from core.definitions import (
    PYTHON_SUFFIXES,
    DefinitionLocation,
    DefinitionRequest,
    DefinitionResult,
    SourceBuffer,
    initialize_definition_engine,
    resolve_definition,
)
from core.files import read_text_file
from gui.ui.components.editor.tabs import FileEditor

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from gui.windows.main import MainWindow


@dataclass(frozen=True)
class PendingDefinition:
    editor: FileEditor
    request: DefinitionRequest
    original_path: Path | None


class DefinitionSignals(QObject):
    finished = Signal(int, object)


class DefinitionJob(QRunnable):
    def __init__(self, generation: int, request: DefinitionRequest) -> None:
        super().__init__()
        self.generation = generation
        self.request = request
        self.cancelled = threading.Event()
        self.signals = DefinitionSignals()

    def run(self) -> None:
        try:
            result = DefinitionResult(message="Definition request cancelled.") if self.cancelled.is_set() else resolve_definition(self.request)
        except Exception as error:
            # Keep third-party analysis failures out of Qt's GUI event loop.
            logger.exception("Definition analysis failed")
            result = DefinitionResult(message=f"Definition navigation failed: {error}")
        self.signals.finished.emit(self.generation, result)


class DefinitionController(QObject):
    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self.window = window
        initialize_definition_engine()
        self.generation = 0
        self.active = True
        self.pending: PendingDefinition | None = None
        self.job: DefinitionJob | None = None
        window.tabs.definition_requested.connect(self.request)

    def request(self, editor: FileEditor, line: int, column: int) -> None:
        if not self.active or editor is not self.window.tabs.current_editor():
            return
        root = Path(self.window.sidebar.model.rootPath()).resolve()
        original = editor.file.path if editor.file else None
        if original is not None and original.suffix.lower() not in PYTHON_SUFFIXES:
            self.window.statusBar().showMessage("Definition navigation supports Python documents.", 5000)
            return
        source = SourceBuffer(original or root / f"_piuma_unsaved_{id(editor):x}.py", editor.text())
        buffers = tuple(SourceBuffer(item.file.path, item.text()) for item in self.window.tabs.text_editors() if item.file and item.file.path.suffix.lower() in PYTHON_SUFFIXES)
        request = DefinitionRequest(root, source, line, column, buffers)
        self.pending = PendingDefinition(editor, request, original)
        self.generation += 1
        self.window.statusBar().showMessage("Finding project definition…", 5000)
        if self.job is None:
            self._launch()
        else:
            # Keep only the newest queued request instead of flooding the pool.
            self.job.cancelled.set()

    def _launch(self) -> None:
        if self.pending is None or not self.active:
            return
        self.job = DefinitionJob(self.generation, self.pending.request)
        self.job.signals.finished.connect(self._finished)
        QThreadPool.globalInstance().start(self.job)

    @Slot(int, object)
    def _finished(self, generation: int, result: DefinitionResult) -> None:
        self.job = None
        if not self.active:
            return
        if generation != self.generation:
            self._launch()
            return
        pending, self.pending = self.pending, None
        if pending is None:
            return
        editor = pending.editor
        if not any(item is editor for item in self.window.tabs.text_editors()) or self.window.tabs.current_editor() is not editor:
            return
        current_path = editor.file.path if editor.file else None
        if (editor.text() != pending.request.source.text or current_path != pending.original_path
                or Path(self.window.sidebar.model.rootPath()).resolve() != pending.request.workspace):
            self.window.statusBar().showMessage("The document or workspace changed. Try definition navigation again.", 6000)
            return
        if not result.locations:
            self.window.statusBar().showMessage(result.message, 7000)
            return
        target = result.locations[0]
        if len(result.locations) > 1:
            labels = [f"{pending.editor.name if item.path == pending.request.source.path and pending.original_path is None else item.path.relative_to(pending.request.workspace)}:{item.line}:{item.column + 1} — {item.name}" for item in result.locations]
            selected, accepted = QInputDialog.getItem(self.window, "Choose a definition", "Multiple project definitions were found:", labels, 0, False)
            if not accepted:
                return
            target = result.locations[labels.index(selected)]
        self._navigate(pending, target)

    def _navigate(self, pending: PendingDefinition, target: DefinitionLocation) -> None:
        if not target.path.is_relative_to(pending.request.workspace):
            return
        tabs = self.window.tabs
        index = tabs.find_file(target.path)
        editor = tabs.widget(index) if index >= 0 else None
        if target.path == pending.request.source.path and pending.original_path is None:
            editor = pending.editor
        if editor is not None:
            if not isinstance(editor, FileEditor) or editor.text() != target.source_text:
                self.window.statusBar().showMessage("The target buffer changed. Try definition navigation again.", 6000)
                return
        else:
            try:
                file = read_text_file(target.path)
            except (OSError, ValueError, LookupError) as error:
                self.window.statusBar().showMessage(f"Unable to open the definition: {error}", 7000)
                return
            if file.text.replace("\r\n", "\n").replace("\r", "\n") != target.source_text:
                self.window.statusBar().showMessage("The target file changed. Try definition navigation again.", 6000)
                return
            editor = tabs.add_file(file)
        block = editor.document().findBlockByNumber(target.line - 1)
        if not block.isValid():
            return
        column = len(block.text()[:target.column].encode("utf-16-le")) // 2
        cursor = QTextCursor(block)
        cursor.setPosition(block.position() + column)
        self.window.close_settings()
        tabs.setCurrentWidget(editor)
        editor.setTextCursor(cursor)
        editor.centerCursor()
        editor.setFocus()
        self.window.statusBar().showMessage(f"Definition: {editor.name}:{target.line}", 6000)

    def stop(self) -> None:
        self.active = False
        self.pending = None
        self.generation += 1
        if self.job is not None:
            self.job.cancelled.set()
