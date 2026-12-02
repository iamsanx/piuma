from PySide6.QtWidgets import QApplication

from core.paths import theme


def apply_theme(app: QApplication, name: str = "dark") -> None:
    app.setStyleSheet(theme(f"{name}.qss").read_text(encoding="utf-8"))
