"""Recover plain text from an iMessage ``attributedBody`` typedstream blob.

Roughly 43% of rows in a real ``messages.db`` carry ``text IS NULL`` and only
the binary ``attributedBody``.  Dropping them silently loses almost half of the
corpus, so the decoder is part of the extraction contract.

The payload is a NeXT typedstream archive of an ``NSAttributedString``.  The
plain string appears as an ``NSString`` class record followed by a length-
prefixed UTF-8 payload; the length is a typedstream integer:

* ``0x00-0x7f`` — the value itself;
* ``0x81``      — the next two bytes are the value, little-endian;
* ``0x82``      — the next four bytes are the value, little-endian.

This is a deliberately small parser: it reads the first ``NSString`` payload and
stops.  Anything it cannot read returns ``None`` rather than a guess.
"""

from __future__ import annotations

_STRING_MARKER = b"NSString"
# typedstream tags 0x84 ("new") + 0x01 (type encoding follows) + "+" (a string).
_LENGTH_MARKER = b"\x01+"


def _read_length(data: bytes, offset: int) -> tuple[int, int] | None:
    if offset >= len(data):
        return None
    first = data[offset]
    if first < 0x80:
        return first, offset + 1
    if first == 0x81:
        end = offset + 3
        if end > len(data):
            return None
        return int.from_bytes(data[offset + 1 : end], "little"), end
    if first == 0x82:
        end = offset + 5
        if end > len(data):
            return None
        return int.from_bytes(data[offset + 1 : end], "little"), end
    return None


def decode_attributed_body(blob: bytes | bytearray | memoryview | None) -> str | None:
    """Return the plain string inside a typedstream blob, or ``None``.

    ``None`` means "no recoverable text"; an empty string is never returned.
    """

    if not blob:
        return None
    data = bytes(blob)
    start = data.find(_STRING_MARKER)
    if start < 0:
        return None
    marker = data.find(_LENGTH_MARKER, start)
    if marker < 0:
        return None
    length = _read_length(data, marker + len(_LENGTH_MARKER))
    if length is None:
        return None
    size, offset = length
    if size <= 0 or offset + size > len(data):
        return None
    try:
        text = data[offset : offset + size].decode("utf-8")
    except UnicodeDecodeError:
        return None
    return text if text.strip() else None
