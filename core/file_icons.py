"""Application-owned file icons, independent of platform shell themes."""
from PySide6.QtCore import QFileInfo
from PySide6.QtWidgets import QFileIconProvider

from core.icons import load_icon


class PiumaFileIconProvider(QFileIconProvider):
    def __init__(self) -> None:
        super().__init__()
        self.setOptions(QFileIconProvider.Option.DontUseCustomDirectoryIcons)
        self._icons = {
            "folder": load_icon("folder.svg", "#B2A5D3"),
            "file": load_icon("file.svg", "#92929E"),
            "code": load_icon("file-code.svg", "#8EB5CE"),
            "config": load_icon("file-config.svg", "#ABA0C3"),
        }

    def icon(self, target):
        if isinstance(target, QFileInfo):
            if target.isDir():
                return self._icons["folder"]
            name = target.fileName().lower()
            suffix = target.suffix().lower()
            if name.startswith(".") or suffix in {"json", "toml", "ini", "yaml", "yml", "cfg"}:
                return self._icons["config"]
            if suffix in {"py", "js", "jsx", "ts", "tsx", "html", "css", "qss", "sh", "c", "cpp", "h", "rs", "go"}:
                return self._icons["code"]
            return self._icons["file"]
        if target in {QFileIconProvider.IconType.Folder, QFileIconProvider.IconType.Drive}:
            return self._icons["folder"]
        return self._icons["file"]
