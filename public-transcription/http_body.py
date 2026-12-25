"""Bounded local HTTP JSON framing subset, not a general HTTP parser.

Read only the already-open response body. No requests, URLs or credentials.
The identical helper is bundled independently with each local API client.
"""
from __future__ import annotations
import re

# Allow ordinary JSON and the conventional (optional) explicit UTF-8 charset.
# Deliberately do not implement arbitrary media-type parameters.
_JSON_TYPE = re.compile(r'[ \t]*application/json(?:[ \t]*;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|"utf-8"))?[ \t]*', re.ASCII | re.IGNORECASE)
_HEX_LINE = re.compile(rb'[0-9a-fA-F]{1,16}\r\n')
MAX_CHUNK_LINE = 32
MAX_CHUNKS = 8192
MAX_FRAMING_BYTES = 64 * 1024
_FIELDS = frozenset(('content-type','content-length','transfer-encoding','content-encoding'))


class ResponseFramingError(Exception):
    """Fixed local errors, no service text or credential echoed."""


def _require(flag, message):
    if not flag:
        raise ResponseFramingError(message)


def _headers(response):
    # HTTPResponse.begin() uses the stdlib HTTPMessage parser, which can
    # record malformed header lines as defects while omitting later fields.
    # Refuse observed parser defects (or unavailable defect metadata) before
    # interpreting the remaining fields or reading a body. This is not a
    # claim that the stdlib detects every malformed raw-wire header.
    message = getattr(response, 'headers', None)
    defects = getattr(message, 'defects', None)
    _require(isinstance(defects, (list, tuple)) and not defects,
             'Response headers have parser defects or cannot be checked.')
    # Read actual field instances, not getheader()'s comma-joined value.
    # A duplicate JSON Content-Type after a charset parameter must not hide
    # behind a naive split at the first semicolon.
    getheaders = getattr(response, 'getheaders', None)
    _require(callable(getheaders), 'Response headers cannot be checked.')
    result = {}
    for name, value in getheaders():
        if not isinstance(name, str) or name.lower() not in _FIELDS:
            continue
        name = name.lower()
        _require(name not in result, 'Duplicate response framing or media field.')
        _require(isinstance(value, str) and value.isascii() and '\r' not in value and '\n' not in value and ',' not in value,
                 'Unsupported response framing or media field.')
        result[name] = value.strip(' \t')
    # Also refuse a defect exposed while retrieving parsed field instances.
    defects = getattr(message, 'defects', None)
    _require(isinstance(defects, (list, tuple)) and not defects,
             'Response headers have parser defects or cannot be checked.')
    _require(isinstance(result.get('content-type'), str) and bool(_JSON_TYPE.fullmatch(result['content-type'])),
             'Unsupported JSON response media type or parameter.')
    return result


def _read_chunked(response, cap):
    # http.client.HTTPResponse.begin() already consumed the HTTP headers.
    # Its buffered body stream is available as fp before any body read. The
    # standard dechunker can tolerate malformed CRLF/terminal delimiters; use
    # this explicit bounded ordinary-chunk subset instead. No new socket.
    stream = getattr(response, 'fp', None)
    _require(stream is not None and callable(getattr(stream, 'read', None)) and callable(getattr(stream, 'readline', None)),
             'Chunked response body stream cannot be checked.')
    result = bytearray()
    framing = 0
    chunks = 0
    while True:
        line = stream.readline(MAX_CHUNK_LINE + 1)
        _require(isinstance(line, bytes) and 0 < len(line) <= MAX_CHUNK_LINE and bool(_HEX_LINE.fullmatch(line)),
                 'Malformed or unsupported chunk size line.')
        framing += len(line)
        _require(framing <= MAX_FRAMING_BYTES, 'Chunk framing exceeds the local limit.')
        size = int(line[:-2], 16)
        if size == 0:
            # This local subset does not accept extensions or nonempty trailers.
            terminal = stream.readline(3)
            _require(terminal == b'\r\n', 'Incomplete or unsupported chunk terminator.')
            _require(framing + 2 <= MAX_FRAMING_BYTES, 'Chunk framing exceeds the local limit.')
            return bytes(result)
        chunks += 1
        _require(chunks <= MAX_CHUNKS and framing + 2 <= MAX_FRAMING_BYTES,
                 'Chunk framing exceeds the local limit.')
        # Refuse oversized declarations BEFORE allocating or reading the chunk.
        _require(size <= cap - len(result), 'Response exceeds the local size limit.')
        body = stream.read(size)
        _require(isinstance(body, bytes) and len(body) == size, 'Incomplete response chunk.')
        _require(stream.read(2) == b'\r\n', 'Malformed response chunk delimiter.')
        framing += 2
        result.extend(body)


def read_json_body(response, cap):
    """Return bounded JSON bytes using the client's narrow framing rules."""
    h = _headers(response)
    transfer = h.get('transfer-encoding')
    declared = h.get('content-length')
    encoding = h.get('content-encoding')
    _require(transfer is None or transfer.lower() == 'chunked', 'Unsupported response transfer framing.')
    _require(not (transfer is not None and declared is not None), 'Conflicting response framing.')
    _require(encoding is None or encoding.lower() == 'identity', 'Unsupported response encoding.')
    if transfer is not None:
        raw = _read_chunked(response, cap)
    else:
        if declared is not None:
            _require(declared.isdecimal() and len(declared) <= 10, 'Invalid response length.')
            n = int(declared)
            _require(0 < n <= cap, 'Response exceeds the local size limit.')
        # Close-delimited JSON is compatible with the former client. EOF alone
        # does not independently establish complete delivery for that framing.
        raw = response.read(cap + 1)
        _require(isinstance(raw, bytes), 'Invalid response body.')
        if declared is not None:
            _require(len(raw) == n, 'Incomplete public service response.')
    _require(isinstance(raw, bytes) and 0 < len(raw) <= cap, 'Response is missing or exceeds the local size limit.')
    return raw
