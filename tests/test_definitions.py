import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.definitions import DefinitionRequest, SourceBuffer, resolve_definition


class DefinitionResolverTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.path = self.root / "main.py"

    def resolve(self, text, line, column, buffers=()):
        return resolve_definition(DefinitionRequest(self.root, SourceBuffer(self.path, text), line, column, buffers))

    def test_function_class_parameter_and_lexical_shadowing(self):
        text = "value = 1\ndef outer(value):\n    return value\nclass Item:\n    pass\nouter(value)\nItem()\n"
        for line, column, expected in ((3, 13, 2), (6, 2, 2), (6, 8, 1), (7, 2, 4)):
            with self.subTest(line=line, column=column):
                previous_limit = sys.getrecursionlimit()
                result = self.resolve(text, line, column)
                self.assertEqual(sys.getrecursionlimit(), previous_limit)
                self.assertEqual(len(result.locations), 1, result.message)
                self.assertEqual(result.locations[0].line, expected)
                self.assertEqual(result.locations[0].path, self.path)

    def test_import_alias_and_unsaved_imported_buffer(self):
        helper = self.root / "helper.py"
        helper.write_bytes(b"# coding: unknown-codec\ndef old():\n    pass\n")
        buffer = SourceBuffer(helper, "# unsaved changes\n\ndef greet():\n    return 42\n")
        result = self.resolve("from helper import greet as hello\nhello()", 2, 3, (buffer,))
        self.assertEqual([(item.path, item.line) for item in result.locations], [(helper, 3)])
        self.assertEqual(helper.read_bytes(), b"# coding: unknown-codec\ndef old():\n    pass\n")

    def test_relative_package_and_src_layout_imports(self):
        package = self.root / "src" / "demo"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("")
        (package / "helpers.py").write_text("def greet():\n    return 1\n")
        self.path = package / "main.py"
        result = self.resolve("from .helpers import greet\ngreet()", 2, 2)
        self.assertEqual([(item.path, item.line) for item in result.locations], [(package / "helpers.py", 1)])

    def test_builtins_comments_keywords_and_unknown_names_do_not_resolve(self):
        for text, line, column in (("len([])", 1, 1), ("# hello", 1, 4), ("if True:\n    pass", 1, 1), ("unknown()", 1, 3), ("from math import sqrt\nsqrt(1)", 2, 2), ("from absent import greet\ngreet()", 2, 2)):
            with self.subTest(text=text):
                self.assertEqual(self.resolve(text, line, column).locations, ())
        result = self.resolve("def len(items):\n    return 1\nlen([])", 3, 1)
        self.assertEqual(result.locations[0].line, 1)

    def test_source_code_is_not_executed_during_resolution(self):
        marker = self.root / "executed.txt"
        helper = self.root / "helper.py"
        helper.write_text(f"from pathlib import Path\nPath({str(marker)!r}).write_text('executed')\ndef greet():\n    return 1\n")
        result = self.resolve("from helper import greet\ngreet()", 2, 2)
        self.assertEqual(result.locations[0].path, helper)
        self.assertFalse(marker.exists())

    def test_snapshot_limits_and_outside_workspace_are_reported(self):
        with patch("core.definitions.MAX_SOURCE_BYTES", 4):
            result = self.resolve("value = 123456\nvalue", 2, 2)
        self.assertFalse(result.locations)
        self.assertIn("limited", result.message)
        request = DefinitionRequest(self.root, SourceBuffer(self.root.parent / "outside.py", "x=1\nx"), 2, 1)
        self.assertIn("workspace", resolve_definition(request).message)

    def test_encoding_cookie_and_emoji_preserve_target_location(self):
        helper = self.root / "helper.py"
        helper.write_bytes("# coding: cp1252\ndef café():\n    return 1\n".encode("cp1252"))
        text = "# coding: cp1252\n# 😀 unsaved\ndef café():\n    return 1\n"
        result = self.resolve("from helper import café\ncafé()", 2, 2, (SourceBuffer(helper, text),))
        self.assertEqual([(item.path, item.line) for item in result.locations], [(helper, 3)])

    def test_virtualenv_sources_are_not_included(self):
        excluded = self.root / ".venv"
        excluded.mkdir()
        (excluded / "huge.py").write_bytes(b"x" * 100)
        with patch("core.definitions.MAX_SOURCE_BYTES", 40):
            result = self.resolve("x=1\nx", 2, 1)
        self.assertEqual(result.locations[0].line, 1)
