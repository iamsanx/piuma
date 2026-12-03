import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtGui import QColor, QImage, QTextCursor
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import QApplication, QMessageBox

from gui.ui.images import ImagePreviewError, load_image
from gui.ui.settings.store import Settings
from gui.views.image_preview import ImagePreview
from gui.windows.main import MainWindow


class ImagePreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.backend = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        settings = Settings(backend=self.backend)
        settings.set("auto_save", False)
        settings.set("python_diagnostics", False)
        self.windows = []
        self.window = self.make_window()
        self.window.sidebar.set_folder(self.root)
        self.path = self.make_image("asset.png")

    def tearDown(self):
        for window in reversed(self.windows):
            with patch("gui.ui.components.editor.tabs.QMessageBox.warning", return_value=QMessageBox.StandardButton.Discard):
                window.close()
            window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.temporary.cleanup()

    def make_window(self):
        window = MainWindow("test", Settings(backend=self.backend))
        self.windows.append(window)
        window.show()
        self.app.processEvents()
        return window

    def make_image(self, name, width=32, height=16):
        path = self.root / name
        image = QImage(width, height, QImage.Format.Format_ARGB32)
        image.fill(QColor(160, 100, 220, 100))
        self.assertTrue(image.save(str(path)))
        return path

    def open_preview(self):
        self.window.open_file(str(self.path))
        self.app.processEvents()
        view = self.window.tabs.currentWidget()
        self.assertIsInstance(view, ImagePreview)
        return view

    def test_png_jpeg_webp_metadata_and_transparency(self):
        for suffix, format_name in (("png", "PNG"), ("jpg", "JPEG"), ("webp", "WEBP")):
            with self.subTest(format=suffix):
                path = self.make_image(f"asset.{suffix}")
                asset = load_image(path)
                self.assertEqual((asset.info.width, asset.info.height, asset.info.format), (32, 16, format_name))
                self.assertEqual(asset.info.has_alpha, suffix != "jpg")
                self.assertFalse(asset.raster.isNull())

    def test_svg_is_rendered_as_vector_with_dimensions(self):
        path = self.root / "asset.svg"
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80"><circle cx="40" cy="40" r="30" fill="purple"/></svg>')
        self.window.open_file(str(path))
        preview = self.window.tabs.currentWidget()
        self.assertIsInstance(preview.canvas.scene().items()[0], QGraphicsSvgItem)
        self.assertEqual((preview.file.width, preview.file.height, preview.file.format), (120, 80, "SVG"))
        preview.set_zoom(4)
        self.assertAlmostEqual(preview.canvas.transform().m11(), 4)

    def test_explorer_opens_one_image_tab_without_encoding_prompt(self):
        with patch("gui.windows.main.QInputDialog.getText") as prompt:
            self.window.sidebar.file_opened.emit(str(self.path))
            self.window.sidebar.file_opened.emit(str(self.path))
        prompt.assert_not_called()
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertIsInstance(self.window.tabs.currentWidget(), ImagePreview)

    def test_zoom_controls_fit_and_resize(self):
        view = self.open_preview()
        view.actual_size.click()
        self.assertFalse(view.auto_fit)
        self.assertAlmostEqual(view.canvas.transform().m11(), 1)
        view.zoom_in.click()
        self.assertAlmostEqual(view.canvas.transform().m11(), 1.25)
        view.zoom_out.click()
        self.assertAlmostEqual(view.canvas.transform().m11(), 1)
        view.set_zoom(100)
        self.assertEqual(view.canvas.transform().m11(), 32)
        view.fit_button.click()
        self.assertTrue(view.auto_fit)
        previous = view.canvas.transform().m11()
        self.window.resize(850, 500)
        self.app.processEvents()
        self.assertNotEqual(view.canvas.transform().m11(), previous)
        self.assertIn("32 × 16 px", view.metadata.text())
        self.assertIn("Transparency", view.metadata.text())

    def test_save_run_close_and_preferences_handle_image_tabs(self):
        self.open_preview()
        with patch("gui.windows.main.QFileDialog.getSaveFileName") as save, patch.object(self.window.run_panel, "run_file") as run:
            self.window.save_file()
            self.window.save_file_as()
            self.window.run_file()
        save.assert_not_called()
        run.assert_not_called()
        self.window.settings.set("font_size", 18)
        self.assertFalse(self.window.isWindowModified())
        self.assertFalse(self.window.problems_button.isVisible())
        self.assertFalse(self.window.run_panel.run_button.isEnabled())
        self.assertEqual(tuple(self.window.recovery._snapshot().documents), ())
        self.window.external_files.poll(force=True)
        with patch("gui.ui.components.editor.tabs.QMessageBox.warning") as prompt:
            self.window.close_file()
        prompt.assert_not_called()
        self.assertEqual(self.window.tabs.count(), 0)

    def test_image_tab_does_not_interfere_with_dirty_text_recovery(self):
        self.window.new_file()
        editor = self.window.tabs.current_editor()
        editor.insertPlainText("work in progress")
        self.open_preview()
        self.assertTrue(self.window.recovery.checkpoint())
        snapshot = self.window.recovery._snapshot()
        self.assertEqual(len(snapshot.documents), 1)
        self.assertEqual(snapshot.documents[0].text, "work in progress")
        self.window.tabs.setCurrentWidget(editor)
        self.assertIs(self.window.tabs.current_editor(), editor)

    def test_reload_updates_image_and_failure_keeps_previous_preview(self):
        view = self.open_preview()
        self.make_image("asset.png", 80, 40)
        view.reload_button.click()
        self.assertEqual((view.file.width, view.file.height), (80, 40))
        self.path.write_bytes(b"corrupt image")
        with patch("gui.windows.main.QMessageBox.warning") as error:
            view.reload_button.click()
        error.assert_called_once()
        self.assertEqual((view.file.width, view.file.height), (80, 40))
        self.assertFalse(view.canvas.scene().items()[0].pixmap().isNull())

    def test_session_restores_mixed_tab_order_active_image_and_text_selection(self):
        source = self.root / "file.py"
        source.write_text("value = 1\n")
        self.window.open_file(str(source))
        editor = self.window.tabs.current_editor()
        cursor = editor.textCursor()
        cursor.setPosition(2)
        cursor.setPosition(5, QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        self.open_preview()
        self.window.tabs.tabBar().moveTab(1, 0)
        self.window.close()
        reopened = self.make_window()
        self.assertEqual([reopened.tabs.widget(i).name for i in range(reopened.tabs.count())], ["asset.png", "file.py"])
        self.assertIsInstance(reopened.tabs.currentWidget(), ImagePreview)
        self.assertEqual(reopened.tabs.widget(1).textCursor().position(), 5)
        self.assertEqual(reopened.tabs.widget(1).textCursor().anchor(), 2)

    def test_corrupted_open_preserves_existing_tabs(self):
        view = self.open_preview()
        invalid = self.root / "invalid.png"
        invalid.write_bytes(b"not an image")
        with patch("gui.windows.main.QMessageBox.warning") as error:
            self.window.open_file(str(invalid))
        error.assert_called_once()
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertIs(self.window.tabs.currentWidget(), view)

    def test_decode_limits_reject_oversized_sources_and_pixel_counts(self):
        with patch("gui.ui.images.MAX_IMAGE_BYTES", 4), self.assertRaises(ImagePreviewError):
            load_image(self.path)
        with patch("gui.ui.images.MAX_IMAGE_PIXELS", 1), self.assertRaises(ImagePreviewError):
            load_image(self.path)
        path = self.root / "invalid.svg"
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>')
        with self.assertRaises(ImagePreviewError):
            load_image(path)
