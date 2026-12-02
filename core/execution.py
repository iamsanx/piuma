import codecs
import os
import queue
import signal
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal


class ScriptRunner(QObject):
    output = Signal(str, str)
    running_changed = Signal(bool)
    finished = Signal(int, str, float)
    failed = Signal(str)
    stopping = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = None
        self.running = False
        self.started_at = 0.0
        self._stopping = False
        self._queue = queue.Queue(maxsize=256)
        self._closed_streams = set()
        self._decoders = {}
        self._input = queue.Queue(maxsize=64)
        self._stdin_closed = True
        self.timer = QTimer(self)
        self.timer.setInterval(25)
        self.timer.timeout.connect(self._poll)

    def start(self, interpreter: str, script: Path, cwd: Path, arguments: list[str]) -> bool:
        return self.start_command(interpreter, ["-u", str(script), *arguments], cwd)

    def start_command(self, program: str, arguments: list[str], cwd: Path) -> bool:
        if self.running:
            return False
        environment = dict(os.environ)
        environment.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", NO_COLOR="1", TERM="dumb")
        try:
            process = subprocess.Popen(
                [program, *arguments], cwd=str(cwd), env=environment,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                bufsize=0, start_new_session=os.name != "nt",
                creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0,
            )
        except (OSError, ValueError) as error:
            self.failed.emit(str(error))
            return False
        self.process = process
        self.running = True
        self.started_at = time.monotonic()
        self._stopping = False
        self._queue = queue.Queue(maxsize=256)
        self._input = queue.Queue(maxsize=64)
        self._stdin_closed = False
        threading.Thread(target=self._write_input, args=(self._input, process.stdin), daemon=True).start()
        self._closed_streams = set()
        self._decoders = {channel: codecs.getincrementaldecoder("utf-8")("replace") for channel in ("stdout", "stderr")}
        for channel, stream in (("stdout", process.stdout), ("stderr", process.stderr)):
            threading.Thread(target=self._read_stream, args=(self._queue, channel, stream), daemon=True).start()
        self.running_changed.emit(True)
        self.timer.start()
        return True

    @staticmethod
    def _read_stream(events, channel, stream):
        try:
            while data := stream.read(4096):
                events.put((channel, data))
        finally:
            stream.close()
            events.put((channel, None))

    @staticmethod
    def _write_input(events, stream):
        try:
            while (data := events.get()) is not None:
                remaining = memoryview(data)
                while remaining:
                    written = stream.write(remaining)
                    if not written:
                        return
                    remaining = remaining[written:]
        except (OSError, ValueError):
            pass
        finally:
            stream.close()

    def _poll(self) -> None:
        for _ in range(64):
            try:
                channel, data = self._queue.get_nowait()
            except queue.Empty:
                break
            if data is None:
                text = self._decoders[channel].decode(b"", final=True)
                self._closed_streams.add(channel)
            else:
                text = self._decoders[channel].decode(data)
            if text:
                self.output.emit(text, channel)
        if self.process is None:
            return
        code = self.process.poll()
        if code is not None and len(self._closed_streams) == 2:
            self.timer.stop()
            duration = time.monotonic() - self.started_at
            status = "stopped" if self._stopping else ("success" if code == 0 else "error")
            self.close_input()
            self.process = None
            self.running = False
            self.running_changed.emit(False)
            self.finished.emit(code, status, duration)

    def send_input(self, text: str) -> bool:
        if not self.running or self.process is None or self._stdin_closed or self.process.poll() is not None:
            return False
        try:
            self._input.put_nowait((text + "\n").encode("utf-8"))
            return True
        except queue.Full:
            return False

    def close_input(self) -> None:
        if not self._stdin_closed:
            try:
                self._input.put_nowait(None)
                self._stdin_closed = True
            except queue.Full:
                pass

    def stop(self) -> None:
        if not self.running or self.process is None:
            return
        self._stopping = True
        self.stopping.emit()
        process = self.process
        self._terminate_tree(process, force=False)
        QTimer.singleShot(1000, lambda: self._force_stop(process))

    def _force_stop(self, process) -> None:
        if self.running and self.process is process:
            self._terminate_tree(process, force=True)

    @staticmethod
    def _terminate_tree(process, force: bool) -> None:
        try:
            if os.name == "nt":
                subprocess.Popen(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            else:
                os.killpg(process.pid, signal.SIGKILL if force else signal.SIGTERM)
        except ProcessLookupError:
            pass
        except OSError:
            process.kill()

    def shutdown(self) -> None:
        self.timer.stop()
        if self.process is not None:
            self._terminate_tree(self.process, force=True)
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.close_input()
        self.process = None
        self.running = False
