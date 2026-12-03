import unittest
from pathlib import Path

from core.workspace_search import WorkspaceHit
from gui.ui.components.search.results import preview_for_hit


class SearchPreviewTests(unittest.TestCase):
    def test_long_line_keeps_the_match_visible_and_highlighted(self):
        source = "    " + "prefix " * 70 + "needle" + " trailing text"
        start = source.index("needle")
        hit = WorkspaceHit(Path("file.py"), start, start + 6, 1, start, "", source)
        preview = preview_for_hit(hit)
        self.assertEqual(preview.text[preview.start:preview.end], "needle")
        self.assertLess(preview.start, 20)
        self.assertTrue(preview.text.startswith("…"))

    def test_emoji_tabs_and_multiline_match_keep_correct_highlight(self):
        source = "\t😀 before needle\nnext"
        start = source.index("needle")
        hit = WorkspaceHit(Path("file.py"), start, len(source), 1, start, "", source)
        preview = preview_for_hit(hit)
        self.assertEqual(preview.text[preview.start:preview.end], "needle")
        self.assertNotIn("\n", preview.text)
        self.assertIn("😀", preview.text)
