import sys
from pathlib import Path


BASE_DIR = Path(
    getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])
)

ASSETS_DIR = BASE_DIR / "assets"

ICONS_DIR = ASSETS_DIR / "icons"
FONTS_DIR = ASSETS_DIR / "fonts"
LOGOS_DIR = ASSETS_DIR / "logos"
THEMES_DIR = ASSETS_DIR / "themes"


def asset(name: str) -> Path:
    return ASSETS_DIR / name


def icon(name: str) -> Path:
    return ICONS_DIR / name


def font(name: str) -> Path:
    return FONTS_DIR / name


def logos(name: str) -> Path:
    return LOGOS_DIR / name


def theme(name: str) -> Path:
    return THEMES_DIR / name