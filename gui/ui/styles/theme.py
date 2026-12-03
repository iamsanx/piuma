import re

from PySide6.QtGui import QColor, QPalette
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
    if name == "dark":
        palette = QPalette()
        for role, color in (
            (QPalette.ColorRole.Window, "#1C1C1F"),
            (QPalette.ColorRole.WindowText, "#E4E4E7"),
            (QPalette.ColorRole.Base, "#18181B"),
            (QPalette.ColorRole.AlternateBase, "#202027"),
            (QPalette.ColorRole.Text, "#E4E4E7"),
            (QPalette.ColorRole.Button, "#282430"),
            (QPalette.ColorRole.ButtonText, "#E4E4E7"),
            (QPalette.ColorRole.ToolTipBase, "#24212B"),
            (QPalette.ColorRole.ToolTipText, "#E4E4E7"),
            (QPalette.ColorRole.Highlight, "#51425E"),
            (QPalette.ColorRole.HighlightedText, "#FFFFFF"),
            (QPalette.ColorRole.Link, "#B2A5D3"),
        ):
            palette.setColor(role, QColor(color))
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
            palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#777782"))
        app.setPalette(palette)
    app.setStyleSheet(stylesheet.replace("__ICONS__", ICONS_DIR.as_posix()))
