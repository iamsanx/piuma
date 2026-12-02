from PySide6.QtCore import QObject, QTimer, Signal


class AutoSave(QObject):
    save_requested = Signal(object)

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.enabled = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.save)
        editor.document().contentsChange.connect(self._changed)
        editor.document().modificationChanged.connect(self._modified)

    def configure(self, values) -> None:
        self.enabled = values["auto_save"]
        self.timer.stop()
        self.timer.setInterval(values["auto_save_delay"])
        if self.enabled and self.editor.file and self.editor.document().isModified():
            self.timer.start()

    def _changed(self, position, removed, added) -> None:
        if self.enabled and self.editor.file and (removed or added):
            self.timer.start()

    def _modified(self, modified) -> None:
        if not modified:
            self.timer.stop()

    def save(self) -> None:
        if self.enabled and self.editor.file and self.editor.document().isModified():
            self.save_requested.emit(self.editor)
