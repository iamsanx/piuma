"""Capture modified buffers and recover snapshots from interrupted instances."""

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QLockFile, QObject, QSettings, QStandardPaths, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QMessageBox

from core.files import TextFile
from core.recovery import (
    RecoveryDocument,
    RecoverySnapshot,
    RecoveryStore,
    load_snapshot,
)

if TYPE_CHECKING:
    from gui.ui.components.editor.tabs import FileEditor
    from gui.windows.main import MainWindow


class RecoveryManager(QObject):
    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self.window = window
        backend = window.settings.backend
        if backend.format() == QSettings.Format.IniFormat:
            directory = Path(backend.fileName()).parent / "recovery"
        else:
            directory = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "Piuma" / "recovery"
        self.store = RecoveryStore(directory)
        self.lock: QLockFile | None = None
        self._busy = True
        self._last_snapshot: RecoverySnapshot | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(1500)
        self.timer.timeout.connect(self.checkpoint)
        self.startup_timer = QTimer(self)
        self.startup_timer.setSingleShot(True)
        self.startup_timer.timeout.connect(self.restore_pending)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            self.lock = self._lock(self.store.path)
            if self.lock is None:
                raise OSError("Could not lock this instance's recovery file.")
        except OSError as error:
            self._report(error)
            return
        window.tabs.document_changed.connect(self.checkpoint)
        self.startup_timer.start(0)

    @staticmethod
    def _lock(path: Path) -> QLockFile | None:
        lock = QLockFile(str(path.with_suffix(".lock")))
        # Never expire a lock just because an editor has been open a long time.
        # Qt can still reclaim a stale lock left by a process that has exited.
        lock.setStaleLockTime(0)
        return lock if lock.tryLock(0) else None

    def _report(self, error: Exception) -> None:
        self.window.statusBar().showMessage(f"Recovery unavailable: {error}", 10000)

    def _snapshot(self) -> RecoverySnapshot:
        documents: list[RecoveryDocument] = []
        active = 0
        tabs = self.window.tabs
        for index in range(tabs.count()):
            editor = tabs.widget(index)
            if not editor.document().isModified():
                continue
            if editor is tabs.currentWidget():
                active = len(documents)
            file = editor.file
            cursor = editor.textCursor()
            documents.append(RecoveryDocument(
                name=editor.name, text=editor.text(),
                path=str(file.path) if file else None,
                encoding=file.encoding if file else "utf-8",
                newline=file.newline if file else self.window.settings.values["default_newline"],
                disk_data=file.disk_data if file else None,
                cursor=cursor.position(), anchor=cursor.anchor(),
            ))
        return RecoverySnapshot(self.window.sidebar.model.rootPath(), tuple(documents), active)

    def checkpoint(self) -> bool:
        if self._busy or self.lock is None:
            return False
        snapshot = self._snapshot()
        if snapshot == self._last_snapshot:
            return True
        try:
            if snapshot.documents:
                self.store.save(snapshot)
            else:
                self.store.clear()
        except (OSError, ValueError) as error:
            self._report(error)
            return False
        self._last_snapshot = snapshot
        return True

    def restore_pending(self) -> None:
        try:
            for path in sorted(self.store.directory.glob("*.json")):
                if path == self.store.path:
                    continue
                lock = self._lock(path)
                if lock is None:
                    continue
                try:
                    self._offer(path)
                finally:
                    lock.unlock()
        except OSError as error:
            self._report(error)
        finally:
            self._busy = False
            self.checkpoint()
            self.timer.start()

    def _offer(self, path: Path) -> None:
        try:
            snapshot = load_snapshot(path)
        except (OSError, ValueError) as error:
            self._report(error)
            return
        if not snapshot.documents:
            path.unlink(missing_ok=True)
            return
        answer = QMessageBox.question(
            self.window, "Recover unsaved documents",
            f"Found {len(snapshot.documents)} unsaved document(s) from an interrupted Piuma session.\n"
            "Restore them?\n\nYes: restore buffers. No: discard this recovery copy. Cancel: keep it for a later launch.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes,
        )
        if answer == QMessageBox.StandardButton.No:
            path.unlink(missing_ok=True)
        elif answer == QMessageBox.StandardButton.Yes:
            self._restore(snapshot)
            # Transfer ownership only after the new instance has a durable copy.
            self._busy = False
            try:
                if self.checkpoint():
                    path.unlink(missing_ok=True)
            finally:
                self._busy = True

    def _restore(self, snapshot: RecoverySnapshot) -> None:
        window = self.window
        try:
            if snapshot.workspace and Path(snapshot.workspace).is_dir():
                window.sidebar.set_folder(Path(snapshot.workspace))
        except (OSError, ValueError):
            pass
        restored: list[FileEditor] = []
        for document in snapshot.documents:
            index = window.tabs.find_file(document.path) if document.path else -1
            editor = window.tabs.widget(index) if index >= 0 else None
            if editor is not None and editor.document().isModified():
                # Preserve both versions if two interrupted sessions edited one file.
                editor = window.tabs.add_file()
            elif document.path:
                file = TextFile(Path(document.path), document.text, document.encoding,
                                document.newline, document.disk_data)
                if editor is None:
                    editor = window.tabs.add_file(file)
                else:
                    editor.file = file
            else:
                editor = window.tabs.add_file()
            editor.recovery_pending = True
            if editor.file is None:
                editor.name = f"Recovered {document.name}"
                window.tabs.setTabText(window.tabs.indexOf(editor), editor.name)
            editor.set_text(document.text)
            editor.document().setModified(True)
            cursor = editor.textCursor()
            end = editor.document().characterCount() - 1
            cursor.setPosition(min(document.anchor, end))
            cursor.setPosition(min(document.cursor, end), QTextCursor.MoveMode.KeepAnchor)
            editor.setTextCursor(cursor)
            editor.auto_save.timer.stop()
            restored.append(editor)
        window.tabs.setCurrentWidget(restored[snapshot.active])
        window.close_settings()
        window.statusBar().showMessage("Recovered documents remain unsaved. Save manually to review disk conflicts and resume autosave.", 15000)

    def finish(self) -> bool:
        try:
            self.store.clear()
        except OSError as error:
            self._report(error)
            return False
        self.timer.stop()
        self.startup_timer.stop()
        if self.lock is not None:
            self.lock.unlock()
            self.lock = None
        return True
