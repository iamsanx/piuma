from PySide6.QtGui import QFont, QFontDatabase

from core.paths import font


def load_fonts() -> None:
    QFontDatabase.addApplicationFont(str(font("JetBrainsMono-Medium.ttf")))
    QFontDatabase.addApplicationFont(str(font("Manrope-ExtraBold.ttf")))