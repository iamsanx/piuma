"""Decode preview assets with bounded source sizes and typed metadata."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtSvg import QSvgRenderer

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
MAX_IMAGE_BYTES = 64 * 1024 * 1024
MAX_SVG_BYTES = 4 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000


@dataclass(frozen=True)
class ImageInfo:
    path: Path
    width: int
    height: int
    format: str
    has_alpha: bool


@dataclass(frozen=True)
class LoadedImage:
    info: ImageInfo
    raster: QImage | None = None
    svg: QByteArray | None = None


class ImagePreviewError(ValueError):
    """The image cannot be displayed safely by the previewer."""


def load_image(path: Path) -> LoadedImage:
    path = path.resolve()
    limit = MAX_SVG_BYTES if path.suffix.lower() == ".svg" else MAX_IMAGE_BYTES
    with path.open("rb") as source:
        data = source.read(limit + 1)
    if len(data) > limit:
        raise ImagePreviewError(f"Image exceeds the {limit // (1024 * 1024)} MiB preview limit.")
    payload = QByteArray(data)
    if path.suffix.lower() == ".svg":
        renderer = QSvgRenderer(payload)
        size = renderer.defaultSize()
        if not renderer.isValid() or size.isEmpty():
            raise ImagePreviewError("This SVG has no valid image dimensions or cannot be rendered.")
        return LoadedImage(ImageInfo(path, size.width(), size.height(), "SVG", True), svg=payload)
    buffer = QBuffer()
    buffer.setData(payload)
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    reader.setAutoTransform(True)
    size = reader.size()
    format_name = bytes(reader.format()).decode("ascii", errors="replace").upper()
    if format_name not in {"PNG", "JPEG", "WEBP"} or size.isEmpty():
        raise ImagePreviewError("This is not a readable PNG, JPEG or WebP image.")
    if size.width() * size.height() > MAX_IMAGE_PIXELS:
        raise ImagePreviewError("Image exceeds the 40 megapixel preview limit.")
    image = reader.read()
    if image.isNull():
        raise ImagePreviewError(reader.errorString())
    return LoadedImage(ImageInfo(path, image.width(), image.height(), format_name, image.hasAlphaChannel()), raster=image)
