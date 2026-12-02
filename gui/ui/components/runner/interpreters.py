import threading

from PySide6.QtCore import QObject, QRunnable, Signal

from core.interpreter import detect_interpreters


class InterpreterSignals(QObject):
    finished = Signal(int, object)


class InterpreterScan(QRunnable):
    def __init__(self, workspace, generation):
        super().__init__()
        self.workspace = workspace
        self.generation = generation
        self.signals = InterpreterSignals()
        self.cancelled = threading.Event()

    def cancel(self):
        self.cancelled.set()

    def run(self):
        if self.cancelled.is_set():
            return
        interpreters = detect_interpreters(self.workspace)
        if not self.cancelled.is_set():
            self.signals.finished.emit(self.generation, interpreters)
