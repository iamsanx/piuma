"""Pure search and replacement planning; offsets use Python Unicode indices."""

import re
from dataclasses import dataclass

MAX_MATCHES = 10_000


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


def _pattern(query: str, options: SearchOptions) -> re.Pattern[str]:
    source = query if options.regex else re.escape(query)
    if options.whole_word:
        source = rf"(?<!\w)(?:{source})(?!\w)"
    try:
        return re.compile(source, re.MULTILINE | (0 if options.case_sensitive else re.IGNORECASE))
    except (re.error, RecursionError, OverflowError) as error:
        raise SearchError(str(error)) from error


def find_matches(text: str, query: str, options: SearchOptions) -> SearchResult:
    if not query:
        return SearchResult()
    matches: list[SearchMatch] = []
    for match in _pattern(query, options).finditer(text):
        if len(matches) == MAX_MATCHES:
            return SearchResult(tuple(matches), truncated=True)
        matches.append(SearchMatch(match.start(), match.end()))
    return SearchResult(tuple(matches))


def replacement_edits(text: str, query: str, replacement: str, options: SearchOptions) -> tuple[ReplacementEdit, ...]:
    if not query:
        return ()
    edits: list[ReplacementEdit] = []
    try:
        for match in _pattern(query, options).finditer(text):
            if len(edits) == MAX_MATCHES:
                raise SearchError("More than 10,000 matches. Narrow the search before replacing.")
            value = match.expand(replacement) if options.regex else replacement
            edits.append(ReplacementEdit(match.start(), match.end(), value))
    except (re.error, IndexError) as error:
        raise SearchError(str(error)) from error
    return tuple(edits)


def utf16_offsets(text: str) -> tuple[int, ...]:
    """Map code-point boundaries to the UTF-16 offsets used by QTextCursor."""
    offsets = [0]
    for char in text:
        offsets.append(offsets[-1] + (2 if ord(char) > 0xFFFF else 1))
    return tuple(offsets)
