from pathlib import Path

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QKeySequence,
    QPainter,
    QPixmap,
    QResizeEvent,
    QShortcut,
    QTransform,
    QWheelEvent,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gui.ui.images import ImageInfo, ImagePreviewError, LoadedImage, load_image


class ImageCanvas(QGraphicsView):
    resized = Signal()
    zoom_requested = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setAccessibleName("Image preview canvas")
        self.checker = QPixmap(24, 24)
        self.checker.fill(QColor("#2C2933"))
        painter = QPainter(self.checker)
        painter.fillRect(0, 0, 12, 12, QColor("#3B3744"))
        painter.fillRect(12, 12, 12, 12, QColor("#3B3744"))
        painter.end()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.save()
        painter.fillRect(rect, QColor("#18181B"))
        brush = QBrush(self.checker)
        scale = max(self.transform().m11(), 0.000001)
        brush.setTransform(QTransform().scale(1 / scale, 1 / scale))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.fillRect(self.sceneRect(), brush)
        painter.restore()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.resized.emit()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_requested.emit(1.25 if event.angleDelta().y() > 0 else 0.8)
            event.accept()
        else:
            super().wheelEvent(event)


class ImagePreview(QWidget):
    reload_requested = Signal()

    def __init__(self, path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.file: ImageInfo
        self.name = path.name
        self.auto_fit = True
        self.renderer: QSvgRenderer | None = None
        self.setObjectName("ImagePreview")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.canvas = ImageCanvas(self)
        self.canvas.resized.connect(self._fit_if_needed)
        self.canvas.zoom_requested.connect(self.zoom_by)
        self.metadata = QLabel()
        self.metadata.setTextFormat(Qt.TextFormat.PlainText)
        self.metadata.setAccessibleName("Image dimensions and format")
        self.zoom_label = QLabel()
        self.zoom_label.setAccessibleName("Image zoom level")
        toolbar = QFrame()
        toolbar.setObjectName("ImageToolbar")
        row = QHBoxLayout(toolbar)
        row.setContentsMargins(12, 8, 12, 8)
        row.addWidget(self.metadata)
        row.addStretch()
        self.zoom_out = QPushButton("−")
        self.zoom_out.setAccessibleName("Zoom out")
        self.zoom_out.clicked.connect(lambda: self.zoom_by(0.8))
        self.zoom_in = QPushButton("+")
        self.zoom_in.setAccessibleName("Zoom in")
        self.zoom_in.clicked.connect(lambda: self.zoom_by(1.25))
        self.actual_size = QPushButton("100%")
        self.actual_size.clicked.connect(lambda: self.set_zoom(1.0))
        self.fit_button = QPushButton("Fit")
        self.fit_button.setAccessibleName("Fit image to window")
        self.fit_button.clicked.connect(self.fit_to_window)
        self.reload_button = QPushButton("Reload")
        self.reload_button.clicked.connect(self.reload_requested.emit)
        for control in (self.zoom_out, self.zoom_label, self.zoom_in, self.actual_size, self.fit_button, self.reload_button):
            row.addWidget(control)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(toolbar)
        layout.addWidget(self.canvas)
        for keys, callback in (("Ctrl++", lambda: self.zoom_by(1.25)), ("Ctrl+-", lambda: self.zoom_by(0.8)),
                               ("Ctrl+0", self.fit_to_window), ("Ctrl+1", lambda: self.set_zoom(1.0))):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
        self._display(load_image(path))

    def _display(self, asset: LoadedImage) -> None:
        renderer = QSvgRenderer(asset.svg, self) if asset.svg is not None else None
        item: QGraphicsItem
        if renderer is not None:
            item = QGraphicsSvgItem()
            item.setSharedRenderer(renderer)
        elif asset.raster is not None:
            item = QGraphicsPixmapItem(QPixmap.fromImage(asset.raster))
        else:
            raise ImagePreviewError("Image has no renderable content.")
        self.canvas.scene().clear()
        if self.renderer is not None:
            self.renderer.deleteLater()
        self.renderer = renderer
        self.canvas.scene().addItem(item)
        self.canvas.setSceneRect(item.boundingRect())
        self.file = asset.info
        self.metadata.setText(f"{self.file.format} · {self.file.width} × {self.file.height} px" + (" · Transparency" if self.file.has_alpha else ""))
        self.fit_to_window()

    def reload(self) -> None:
        # Decode first so failures leave the previous preview intact.
        self._display(load_image(self.file.path))

    def zoom_by(self, factor: float) -> None:
        self.set_zoom(self.canvas.transform().m11() * factor)

    def set_zoom(self, scale: float) -> None:
        self.auto_fit = False
        self.canvas.resetTransform()
        self.canvas.scale(max(0.01, min(scale, 32.0)), max(0.01, min(scale, 32.0)))
        self._update_zoom_label()

    def _fit_if_needed(self) -> None:
        if self.auto_fit:
            self.fit_to_window()

    def fit_to_window(self) -> None:
        self.auto_fit = True
        if not self.canvas.sceneRect().isEmpty():
            self.canvas.fitInView(self.canvas.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._update_zoom_label()

    def _update_zoom_label(self) -> None:
        self.zoom_label.setText(f"{self.canvas.transform().m11() * 100:.0f}%")
