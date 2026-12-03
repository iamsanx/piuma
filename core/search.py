"""Pure search and replacement planning; offsets use Python Unicode indices."""

import re
from dataclasses import dataclass

import regex

MAX_MATCHES = 10_000
SEARCH_TIMEOUT = 0.25


@dataclass(frozen=True)
class SearchOptions:
    case_sensitive: bool = False
    whole_word: bool = False
    regex: bool = False


@dataclass(frozen=True)
class SearchMatch:
    start: int
    end: int


@dataclass(frozen=True)
class SearchResult:
    matches: tuple[SearchMatch, ...] = ()
    truncated: bool = False


@dataclass(frozen=True)
class ReplacementEdit:
    start: int
    end: int
    text: str


class SearchError(ValueError):
    """Invalid search expression, replacement template or oversized result set."""


def _pattern(query: str, options: SearchOptions) -> regex.Pattern[str]:
    source = query if options.regex else re.escape(query)
    if options.whole_word:
        source = rf"(?<!\w)(?:{source})(?!\w)"
    try:
        # Keep the documented Python syntax: extensions such as reverse search
        # would violate the ascending-offset contract of replacement plans.
        if options.regex:
            re.compile(source, re.MULTILINE | (0 if options.case_sensitive else re.IGNORECASE))
        return regex.compile(source, regex.VERSION0 | regex.MULTILINE | (0 if options.case_sensitive else regex.IGNORECASE))
    except (re.error, regex.error, RecursionError, OverflowError) as error:
        raise SearchError(str(error)) from error


def find_matches(text: str, query: str, options: SearchOptions) -> SearchResult:
    if not query:
        return SearchResult()
    matches: list[SearchMatch] = []
    try:
        for match in _pattern(query, options).finditer(text, timeout=SEARCH_TIMEOUT, concurrent=True):
            if len(matches) == MAX_MATCHES:
                return SearchResult(tuple(matches), truncated=True)
            matches.append(SearchMatch(match.start(), match.end()))
    except TimeoutError as error:
        raise SearchError("Search timed out. Narrow the expression or use plain text.") from error
    return SearchResult(tuple(matches))


def replacement_edits(text: str, query: str, replacement: str, options: SearchOptions) -> tuple[ReplacementEdit, ...]:
    if not query:
        return ()
    edits: list[ReplacementEdit] = []
    try:
        for match in _pattern(query, options).finditer(text, timeout=SEARCH_TIMEOUT, concurrent=True):
            if len(edits) == MAX_MATCHES:
                raise SearchError("More than 10,000 matches. Narrow the search before replacing.")
            value = match.expand(replacement) if options.regex else replacement
            edits.append(ReplacementEdit(match.start(), match.end(), value))
    except TimeoutError as error:
        raise SearchError("Replacement search timed out. Narrow the expression or use plain text.") from error
    except (regex.error, IndexError) as error:
        raise SearchError(str(error)) from error
    return tuple(edits)


def utf16_offsets(text: str) -> tuple[int, ...]:
    """Map code-point boundaries to the UTF-16 offsets used by QTextCursor."""
    offsets = [0]
    for char in text:
        offsets.append(offsets[-1] + (2 if ord(char) > 0xFFFF else 1))
    return tuple(offsets)
