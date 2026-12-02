from bisect import bisect_right


def block_spans(text: str, lexer) -> list[list[tuple]]:
    starts = [0]
    utf16 = [0]
    for index, char in enumerate(text):
        utf16.append(utf16[-1] + (2 if ord(char) > 0xFFFF else 1))
        if char == "\n":
            starts.append(index + 1)

    blocks = [[] for _ in starts]
    for offset, token, value in lexer.get_tokens_unprocessed(text):
        end = offset + len(value)
        block = bisect_right(starts, offset) - 1
        while offset < end:
            boundary = starts[block + 1] if block + 1 < len(starts) else len(text)
            stop = min(end, boundary)
            content_end = stop - 1 if stop > offset and text[stop - 1] == "\n" else stop
            if content_end > offset:
                blocks[block].append((
                    utf16[offset] - utf16[starts[block]],
                    utf16[content_end] - utf16[offset],
                    token,
                ))
            offset = stop
            block += 1
    return blocks
