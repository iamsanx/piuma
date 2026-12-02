import re

from PySide6.QtWidgets import QApplication

from core.paths import ICONS_DIR, theme
from .fonts import point_size


def apply_theme(app: QApplication, name: str = "dark") -> None:
    stylesheet = theme(f"{name}.qss").read_text(encoding="utf-8")
    screen = app.primaryScreen()
    dpi = screen.logicalDotsPerInchY() if screen else 96
    stylesheet = re.sub(
        r"font-size:\s*(\d+(?:\.\d+)?)px",
        lambda match: f"font-size: {point_size(float(match[1]), dpi):g}pt",
        stylesheet,
    )
    app.setStyleSheet(stylesheet.replace("__ICONS__", ICONS_DIR.as_posix()))
