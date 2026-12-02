from PySide6.QtGui import QFont, QFontDatabase

from core.paths import font


DEFAULT_EDITOR_FONT = "JetBrains Mono"
BUNDLED_EDITOR_FONTS = {DEFAULT_EDITOR_FONT, "JetBrains Mono Medium"}


def load_fonts() -> None:
    QFontDatabase.addApplicationFont(str(font("JetBrainsMono-Medium.ttf")))
    QFontDatabase.addApplicationFont(str(font("Manrope-ExtraBold.ttf")))


def is_editor_family(family: str) -> bool:
    if QFontDatabase.isPrivateFamily(family) or not QFontDatabase.isSmoothlyScalable(family):
        return False
    return family in BUNDLED_EDITOR_FONTS or QFontDatabase.isFixedPitch(family)


def editor_families() -> list[str]:
    families = {family for family in QFontDatabase.families() if is_editor_family(family)}
    families.add(DEFAULT_EDITOR_FONT)
    return sorted(families)


def safe_editor_family(family: str) -> str:
    if family in BUNDLED_EDITOR_FONTS or is_editor_family(family):
        return family
    return DEFAULT_EDITOR_FONT


def point_size(pixels: float, dpi: float) -> float:
    return max(1, pixels) * 72 / (dpi if dpi > 0 else 96)


def editor_font(family: str, pixels: int, dpi: float) -> QFont:
    result = QFont(safe_editor_family(family))
    result.setPointSizeF(point_size(pixels, dpi))
    result.setStyleHint(QFont.StyleHint.Monospace)
    result.setWeight(QFont.Weight.Medium)
    return result
