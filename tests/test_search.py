import unittest
from unittest.mock import patch

from core.search import (
    SearchError,
    SearchMatch,
    SearchOptions,
    find_matches,
    replacement_edits,
    utf16_offsets,
)


class SearchEngineTests(unittest.TestCase):
    def test_literal_case_whole_words_and_unicode(self):
        source = "Cat cat scatter cat_ écat cat"
        result = find_matches(source, "cat", SearchOptions(whole_word=True))
        self.assertEqual([source[item.start:item.end] for item in result.matches], ["Cat", "cat", "cat"])
        result = find_matches(source, "Cat", SearchOptions(case_sensitive=True))
        self.assertEqual(result.matches, (SearchMatch(0, 3),))
        self.assertEqual(len(find_matches("a.b aXb", "a.b", SearchOptions()).matches), 1)

    def test_regex_groups_multiline_anchors_and_replacements(self):
        edits = replacement_edits("a=12\nb=34", r"^(\w)=(\d+)$", r"\2: \1", SearchOptions(regex=True))
        self.assertEqual([item.text for item in edits], ["12: a", "34: b"])
        self.assertEqual(replacement_edits("abc", "abc", r"\1", SearchOptions())[0].text, r"\1")

    def test_zero_width_and_lookaround_matches_are_preserved(self):
        result = find_matches("one\ntwo", "^", SearchOptions(regex=True))
        self.assertEqual(result.matches, (SearchMatch(0, 0), SearchMatch(4, 4)))
        edits = replacement_edits("abc", r"b(?=c)", "B", SearchOptions(regex=True))
        self.assertEqual((edits[0].start, edits[0].end, edits[0].text), (1, 2, "B"))

    def test_invalid_regex_and_group_reference_reject_entire_plan(self):
        for pattern in ("[", "(" * 2000, "(?r)abc", "(?V1)abc"):
            with self.subTest(pattern=pattern[:20]), self.assertRaises(SearchError):
                find_matches("abc", pattern, SearchOptions(regex=True))
        for replacement in (r"\9", r"\g<missing>"):
            with self.subTest(replacement=replacement), self.assertRaises(SearchError):
                replacement_edits("abc abc", "abc", replacement, SearchOptions(regex=True))

    def test_empty_query_and_bounded_result_sets(self):
        self.assertEqual(find_matches("abc", "", SearchOptions()).matches, ())
        self.assertEqual(replacement_edits("abc", "", "x", SearchOptions()), ())
        with patch("core.search.MAX_MATCHES", 2):
            result = find_matches("aaa", "a", SearchOptions())
            self.assertTrue(result.truncated)
            self.assertEqual(len(result.matches), 2)
            with self.assertRaises(SearchError):
                replacement_edits("aaa", "a", "b", SearchOptions())

    def test_emoji_offsets_match_qt_utf16_boundaries(self):
        self.assertEqual(utf16_offsets("é😀a"), (0, 1, 3, 4))


    def test_expensive_regex_and_replacement_plans_have_a_deadline(self):
        source = "a" * 20000 + "!"
        with patch("core.search.SEARCH_TIMEOUT", 0.001):
            with self.assertRaisesRegex(SearchError, "timed out"):
                find_matches(source, "(a+)+$", SearchOptions(regex=True))
            with self.assertRaisesRegex(SearchError, "timed out"):
                replacement_edits(source, "(a+)+$", "x", SearchOptions(regex=True))
