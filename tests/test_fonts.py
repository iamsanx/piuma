import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtGui import QFontInfo
from PySide6.QtWidgets import QApplication

from gui.ui.settings.store import Settings
from gui.ui.styles.fonts import editor_families, editor_font, load_fonts, point_size
from gui.ui.styles.theme import apply_theme
from gui.views.settings import SettingsView


class FontTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        load_fonts()

    def test_bitmap_fonts_are_filtered_before_pitch_lookup(self):
        with patch("gui.ui.styles.fonts.QFontDatabase") as database:
            database.families.return_value = ["8514oem", "Terminal", "Consolas", "Private font"]
            database.isPrivateFamily.side_effect = lambda name: name == "Private font"
            database.isSmoothlyScalable.side_effect = lambda name: name == "Consolas"
            database.isFixedPitch.return_value = True
            self.assertEqual(editor_families(), ["Consolas", "JetBrains Mono"])
            database.isFixedPitch.assert_called_once_with("Consolas")

    def test_editor_font_uses_positive_point_size(self):
        for pixels in (10, 14, 20, 32):
            font = editor_font("JetBrains Mono", pixels, self.app.primaryScreen().logicalDotsPerInchY())
            self.assertGreater(font.pointSizeF(), 0)
            self.assertEqual(QFontInfo(font).pixelSize(), pixels)
        self.assertEqual(point_size(14, 96), 10.5)
        self.assertEqual(point_size(14, 144), 7)

    def test_saved_bitmap_font_is_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            backend = QSettings(str(Path(directory) / "settings.ini"), QSettings.Format.IniFormat)
            backend.setValue("font_family", "8514oem")
            settings = Settings(backend=backend)
            view = SettingsView(settings)
            self.assertEqual(settings.values["font_family"], "JetBrains Mono")
            self.assertEqual(backend.value("font_family"), "JetBrains Mono")
            self.assertEqual(view.controls["font_family"].currentData(), "JetBrains Mono")
            view.deleteLater()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_stylesheet_fonts_keep_positive_point_sizes(self):
        original = self.app.styleSheet()
        try:
            apply_theme(self.app)
            self.assertNotRegex(self.app.styleSheet(), r"font-size:\s*[\d.]+px")
            with tempfile.TemporaryDirectory() as directory:
                settings = Settings(backend=QSettings(str(Path(directory) / "settings.ini"), QSettings.Format.IniFormat))
                view = SettingsView(settings)
                view.show()
                self.app.processEvents()
                for key in ("font_family", "font_size", "tab_size", "auto_save_delay"):
                    self.assertGreater(view.controls[key].font().pointSizeF(), 0, key)
                view.close()
                view.deleteLater()
                self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        finally:
            self.app.setStyleSheet(original)


if __name__ == "__main__":
    unittest.main()
