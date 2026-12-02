import html
import json
import re
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QProcess, QTimer, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QTextEdit, QToolTip

from core.diagnostics import parse_diagnostics, ruff_arguments


class PythonDiagnostics(QObject):
    changed = Signal()

    def __init__(self, editor, path):
        super().__init__(editor)
        self.editor = editor
        self.path = Path(path)
        self.enabled = True
        self.diagnostics = []
        self.state = "idle"
        self.error = ""
        self._spans = []
        self._version = 0
        self._process = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(450)
        self.timer.timeout.connect(self._analyze)
        editor.document().contentsChange.connect(self._contents_changed)
        editor.viewport().installEventFilter(self)
        self.schedule(0)

    def supports_file(self) -> bool:
        return self.path.suffix.lower() in {".py", ".pyw", ".pyi"} or bool(
            re.match(r"^#![^\n]*\bpython[\d.]*\b", self.editor.toPlainText())
        )

    def set_enabled(self, enabled: bool) -> None:
        if enabled != self.enabled:
            self.enabled = enabled
            self.schedule(0)

    def set_path(self, path) -> None:
        self.path = Path(path)
        self.schedule(0)

    def _contents_changed(self, position, removed, added) -> None:
        if removed or added:
            self.schedule()

    def _cancel_process(self) -> None:
        process = self._process
        self._process = None
        if process is not None:
            process.kill()

    def schedule(self, delay=450) -> None:
        self._version += 1
        self.timer.stop()
        self._cancel_process()
        self.diagnostics = []
        self._spans = []
        self.error = ""
        self._render()
        if self.enabled and self.supports_file():
            self.state = "checking"
            self.timer.start(delay)
        else:
            self.state = "idle"
        self.changed.emit()

    def _analyze(self) -> None:
        if not self.enabled or not self.supports_file():
            return
        source = self.editor.toPlainText().encode("utf-8")
        version = self._version
        process = QProcess(self)
        self._process = process
        process.setProgram(sys.executable)
        process.setArguments(ruff_arguments(self.path))
        process.started.connect(lambda: self._write_source(process, source))
        process.finished.connect(lambda code, status: self._finished(process, version, code, status))
        process.errorOccurred.connect(lambda error: self._process_error(process, error))
        process.start()

    @staticmethod
    def _write_source(process, source) -> None:
        process.write(source)
        process.closeWriteChannel()

    def _process_error(self, process, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            if process is self._process:
                self._process = None
                self.state = "failed"
                self.error = "Unable to start Python diagnostics."
                self.changed.emit()
            process.deleteLater()

    def _finished(self, process, version, exit_code, exit_status) -> None:
        if process is not self._process or version != self._version:
            process.deleteLater()
            return
        self._process = None
        try:
            if exit_status != QProcess.ExitStatus.NormalExit or exit_code not in (0, 1):
                self.state = "failed"
                self.error = "Python diagnostics unavailable. Install the project requirements."
            else:
                self.diagnostics = parse_diagnostics(bytes(process.readAllStandardOutput()))
                self.state = "ready"
                self.error = ""
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            self.state = "failed"
            self.error = "Unable to read Python diagnostics."
        process.deleteLater()
        self._render()
        self.changed.emit()

    def _position(self, row, column) -> int:
        document = self.editor.document()
        block = document.findBlockByNumber(max(0, row - 1))
        if not block.isValid():
            return document.characterCount() - 1
        text = block.text()[:max(0, column - 1)]
        return block.position() + len(text.encode("utf-16-le")) // 2

    def _render(self) -> None:
        selections = []
        self._spans = []
        lines = {}
        messages = {}
        end_of_document = self.editor.document().characterCount() - 1
        for diagnostic in self.diagnostics:
            start = self._position(diagnostic.row, diagnostic.column)
            end = self._position(diagnostic.end_row, diagnostic.end_column)
            if end <= start:
                start = max(0, start - 1)
                end = min(end_of_document, start + 1)
            selection = QTextEdit.ExtraSelection()
            selection.cursor = QTextCursor(self.editor.document())
            selection.cursor.setPosition(start)
            selection.cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            selection.format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
            color = "#E58F9B" if diagnostic.severity == "error" else "#E5C07B"
            selection.format.setUnderlineColor(QColor(color))
            selections.append(selection)
            self._spans.append((start, end, diagnostic))
            if lines.get(diagnostic.row) != "error":
                lines[diagnostic.row] = diagnostic.severity
            messages.setdefault(diagnostic.row, []).append(diagnostic)
        self.editor.set_diagnostics(selections, lines, messages)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            position = self.editor.cursorForPosition(event.pos()).position()
            matches = [item for start, end, item in self._spans if start <= position <= end]
            for rect, diagnostics in self.editor.diagnostic_regions:
                if rect.contains(event.pos()):
                    matches = diagnostics
                    break
            if matches:
                text = "<br><br>".join(
                    f"{html.escape(item.message)}<br><small>{html.escape(item.code)} · Python</small>"
                    for item in matches
                )
                QToolTip.showText(event.globalPos(), text, self.editor)
                return True
            QToolTip.hideText()
        return super().eventFilter(watched, event)

    def next_problem(self, backwards=False) -> None:
        if not self._spans:
            return
        position = self.editor.textCursor().position()
        starts = sorted({start for start, _, _ in self._spans})
        if backwards:
            target = next((start for start in reversed(starts) if start < position), starts[-1])
        else:
            target = next((start for start in starts if start > position), starts[0])
        cursor = self.editor.textCursor()
        cursor.setPosition(target)
        self.editor.setTextCursor(cursor)
        self.editor.ensureCursorVisible()
        self.editor.setFocus()

    def stop(self) -> None:
        self.timer.stop()
        self._version += 1
        self.enabled = False
        process = self._process
        self._cancel_process()
        if process is not None:
            process.waitForFinished(100)
