from PySide6.QtCore import QObject, QSettings, Signal


DEFAULTS = {
    "auto_save": True,
    "auto_save_delay": 1000,
    "font_family": "JetBrains Mono",
    "font_size": 14,
    "tab_size": 4,
    "insert_spaces": True,
    "auto_indent": True,
    "auto_pairs": True,
    "word_wrap": False,
    "line_numbers": True,
    "highlight_current_line": True,
    "show_whitespace": False,
    "cursor_width": 2,
    "syntax_highlighting": True,
    "python_diagnostics": True,
    "show_hidden_files": False,
    "compact_tabs": False,
    "tab_close_buttons": True,
    "default_newline": "\n",
    "clear_output_on_run": True,
    "run_working_directory": "workspace",
    "restore_session": True,
}

RANGES = {"auto_save_delay": (300, 10000), "font_size": (10, 32), "cursor_width": (1, 4)}


class Settings(QObject):
    changed = Signal(str, object)

    def __init__(self, parent=None, backend=None):
        super().__init__(parent)
        self.backend = backend if backend is not None else QSettings("Piuma", "Piuma")
        self.values = {}
        for key, default in DEFAULTS.items():
            try:
                value = self.backend.value(key, default, type=type(default))
                self.values[key] = self._validate(key, value)
            except (TypeError, ValueError):
                self.values[key] = default

    def _validate(self, key, value):
        if key in RANGES:
            low, high = RANGES[key]
            return max(low, min(high, int(value)))
        if key == "tab_size" and value not in (2, 4, 8):
            return DEFAULTS[key]
        if key == "default_newline" and value not in ("\n", "\r\n"):
            return DEFAULTS[key]
        if key == "run_working_directory" and value not in ("workspace", "script"):
            return DEFAULTS[key]
        if key == "font_family" and not str(value).strip():
            return DEFAULTS[key]
        return value

    def set(self, key: str, value) -> None:
        value = self._validate(key, value)
        if self.values[key] == value:
            return
        self.values[key] = value
        self.backend.setValue(key, value)
        self.backend.sync()
        self.changed.emit(key, value)

    def reset(self) -> None:
        for key, value in DEFAULTS.items():
            self.set(key, value)
