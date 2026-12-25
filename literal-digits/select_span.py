"""Select one literal decimal run in a very narrow written-line grammar; review required."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import types

# Frozen Unicode 17.0 Decimal_Number and narrow context letter/mark sets.
# Associated Unicode data license and exact generation scope: README-SPAN.md.
# No dependency on Python's runtime Unicode properties or normalization.
DECIMAL_RANGES = (
    (0x30, 0x39), (0x660, 0x669), (0x6F0, 0x6F9), (0x7C0, 0x7C9),
    (0x966, 0x96F), (0x9E6, 0x9EF), (0xA66, 0xA6F), (0xAE6, 0xAEF),
    (0xB66, 0xB6F), (0xBE6, 0xBEF), (0xC66, 0xC6F), (0xCE6, 0xCEF),
    (0xD66, 0xD6F), (0xDE6, 0xDEF), (0xE50, 0xE59), (0xED0, 0xED9),
    (0xF20, 0xF29), (0x1040, 0x1049), (0x1090, 0x1099), (0x17E0, 0x17E9),
    (0x1810, 0x1819), (0x1946, 0x194F), (0x19D0, 0x19D9), (0x1A80, 0x1A89),
    (0x1A90, 0x1A99), (0x1B50, 0x1B59), (0x1BB0, 0x1BB9), (0x1C40, 0x1C49),
    (0x1C50, 0x1C59), (0xA620, 0xA629), (0xA8D0, 0xA8D9), (0xA900, 0xA909),
    (0xA9D0, 0xA9D9), (0xA9F0, 0xA9F9), (0xAA50, 0xAA59), (0xABF0, 0xABF9),
    (0xFF10, 0xFF19), (0x104A0, 0x104A9), (0x10D30, 0x10D39), (0x10D40, 0x10D49),
    (0x11066, 0x1106F), (0x110F0, 0x110F9), (0x11136, 0x1113F), (0x111D0, 0x111D9),
    (0x112F0, 0x112F9), (0x11450, 0x11459), (0x114D0, 0x114D9), (0x11650, 0x11659),
    (0x116C0, 0x116C9), (0x116D0, 0x116E3), (0x11730, 0x11739), (0x118E0, 0x118E9),
    (0x11950, 0x11959), (0x11BF0, 0x11BF9), (0x11C50, 0x11C59), (0x11D50, 0x11D59),
    (0x11DA0, 0x11DA9), (0x11DE0, 0x11DE9), (0x11F50, 0x11F59), (0x16130, 0x16139),
    (0x16A60, 0x16A69), (0x16AC0, 0x16AC9), (0x16B50, 0x16B59), (0x16D70, 0x16D79),
    (0x1CCF0, 0x1CCF9), (0x1D7CE, 0x1D7FF), (0x1E140, 0x1E149), (0x1E2F0, 0x1E2F9),
    (0x1E4F0, 0x1E4F9), (0x1E5F1, 0x1E5FA), (0x1E950, 0x1E959), (0x1FBF0, 0x1FBF9),
)
LETTER_RANGES = (
    (0x41, 0x5A), (0x61, 0x7A), (0x904, 0x939), (0x93D, 0x93D),
    (0x950, 0x950), (0x958, 0x961), (0x971, 0x980), (0x985, 0x98C),
    (0x98F, 0x990), (0x993, 0x9A8), (0x9AA, 0x9B0), (0x9B2, 0x9B2),
    (0x9B6, 0x9B9), (0x9BD, 0x9BD), (0x9CE, 0x9CE), (0x9DC, 0x9DD),
    (0x9DF, 0x9E1), (0x9F0, 0x9F1), (0x9FC, 0x9FC), (0xA05, 0xA0A),
    (0xA0F, 0xA10), (0xA13, 0xA28), (0xA2A, 0xA30), (0xA32, 0xA33),
    (0xA35, 0xA36), (0xA38, 0xA39), (0xA59, 0xA5C), (0xA5E, 0xA5E),
    (0xA72, 0xA74), (0xA85, 0xA8D), (0xA8F, 0xA91), (0xA93, 0xAA8),
    (0xAAA, 0xAB0), (0xAB2, 0xAB3), (0xAB5, 0xAB9), (0xABD, 0xABD),
    (0xAD0, 0xAD0), (0xAE0, 0xAE1), (0xAF9, 0xAF9), (0xB05, 0xB0C),
    (0xB0F, 0xB10), (0xB13, 0xB28), (0xB2A, 0xB30), (0xB32, 0xB33),
    (0xB35, 0xB39), (0xB3D, 0xB3D), (0xB5C, 0xB5D), (0xB5F, 0xB61),
    (0xB71, 0xB71), (0xB83, 0xB83), (0xB85, 0xB8A), (0xB8E, 0xB90),
    (0xB92, 0xB95), (0xB99, 0xB9A), (0xB9C, 0xB9C), (0xB9E, 0xB9F),
    (0xBA3, 0xBA4), (0xBA8, 0xBAA), (0xBAE, 0xBB9), (0xBD0, 0xBD0),
    (0xC05, 0xC0C), (0xC0E, 0xC10), (0xC12, 0xC28), (0xC2A, 0xC39),
    (0xC3D, 0xC3D), (0xC58, 0xC5A), (0xC5C, 0xC5D), (0xC60, 0xC61),
    (0xC80, 0xC80), (0xC85, 0xC8C), (0xC8E, 0xC90), (0xC92, 0xCA8),
    (0xCAA, 0xCB3), (0xCB5, 0xCB9), (0xCBD, 0xCBD), (0xCDC, 0xCDE),
    (0xCE0, 0xCE1), (0xCF1, 0xCF2), (0xD04, 0xD0C), (0xD0E, 0xD10),
    (0xD12, 0xD3A), (0xD3D, 0xD3D), (0xD4E, 0xD4E), (0xD54, 0xD56),
    (0xD5F, 0xD61), (0xD7A, 0xD7F),
)
MARK_RANGES = (
    (0x900, 0x903), (0x93A, 0x93C), (0x93E, 0x94F), (0x951, 0x957),
    (0x962, 0x963), (0x981, 0x983), (0x9BC, 0x9BC), (0x9BE, 0x9C4),
    (0x9C7, 0x9C8), (0x9CB, 0x9CD), (0x9D7, 0x9D7), (0x9E2, 0x9E3),
    (0x9FE, 0x9FE), (0xA01, 0xA03), (0xA3C, 0xA3C), (0xA3E, 0xA42),
    (0xA47, 0xA48), (0xA4B, 0xA4D), (0xA51, 0xA51), (0xA70, 0xA71),
    (0xA75, 0xA75), (0xA81, 0xA83), (0xABC, 0xABC), (0xABE, 0xAC5),
    (0xAC7, 0xAC9), (0xACB, 0xACD), (0xAE2, 0xAE3), (0xAFA, 0xAFF),
    (0xB01, 0xB03), (0xB3C, 0xB3C), (0xB3E, 0xB44), (0xB47, 0xB48),
    (0xB4B, 0xB4D), (0xB55, 0xB57), (0xB62, 0xB63), (0xB82, 0xB82),
    (0xBBE, 0xBC2), (0xBC6, 0xBC8), (0xBCA, 0xBCD), (0xBD7, 0xBD7),
    (0xC00, 0xC04), (0xC3C, 0xC3C), (0xC3E, 0xC44), (0xC46, 0xC48),
    (0xC4A, 0xC4D), (0xC55, 0xC56), (0xC62, 0xC63), (0xC81, 0xC83),
    (0xCBC, 0xCBC), (0xCBE, 0xCC4), (0xCC6, 0xCC8), (0xCCA, 0xCCD),
    (0xCD5, 0xCD6), (0xCE2, 0xCE3), (0xCF3, 0xCF3), (0xD00, 0xD03),
    (0xD3B, 0xD3C), (0xD3E, 0xD44), (0xD46, 0xD48), (0xD4A, 0xD4D),
    (0xD57, 0xD57), (0xD62, 0xD63),
)


def _members(ranges):
    return frozenset(i for lo, hi in ranges for i in range(lo, hi + 1))


DECIMALS = _members(DECIMAL_RANGES)
LETTERS = _members(LETTER_RANGES)
MARKS = _members(MARK_RANGES)
WORD_BODY = LETTERS | MARKS
# Independent declared alphabets, matching the pinned v2 comparator, not inferred.
STARTS = {'ascii':0x30, 'devanagari':0x966, 'bengali':0x9E6,
          'gurmukhi':0xA66, 'gujarati':0xAE6, 'odia':0xB66, 'tamil':0xBE6,
          'telugu':0xC66, 'kannada':0xCE6, 'malayalam':0xD66}
MAX_INPUT_BYTES = 16384
SOURCE_BYTES = 6348
SOURCE_SHA256 = '3140e0948f144f10e669dc9c7324f3461a5e43c66b4cc5cc537f2b3899de5798'
DECLARATION = re.compile(r'[a-z][a-z0-9-]{0,31}', re.ASCII)
USAGE = (b'Usage: python -I -S -B literal-digits/select_span.py '
         b'--reference-digits ascii --candidate-digits devanagari\n'
         b'Supply reference token and complete candidate text on two UTF-8 LF-terminated lines.\n'
         b'All valid reports require review (exit 11); nested token comparison is not a sentence verdict.\n')


class SourceIntegrity(RuntimeError):
    """Fixed local source error, never a sentence verdict."""


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _identity(st):
    return (st.st_dev, st.st_ino, st.st_mode, st.st_nlink, st.st_size,
            st.st_mtime_ns, st.st_ctime_ns)


def _load_comparator():
    """Read exact reviewed sibling bytes once; ordinary trusted checkout/runtime."""
    try:
        fd = os.open(Path(__file__).with_name('compare_tokens.py'),
                     os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size != SOURCE_BYTES:
                raise SourceIntegrity('source_integrity')
            raw = bytearray()
            while len(raw) <= SOURCE_BYTES:
                chunk = os.read(fd, SOURCE_BYTES + 1 - len(raw))
                if not chunk:
                    break
                raw.extend(chunk)
            after = os.fstat(fd)
        finally:
            os.close(fd)
        source = bytes(raw)
        if _identity(before) != _identity(after) or len(source) != SOURCE_BYTES or _sha(source) != SOURCE_SHA256:
            raise SourceIntegrity('source_integrity')
        module = types.ModuleType('_pinned_literal_digit_review')
        exec(compile(source, '<pinned-literal-digit-review>', 'exec'), module.__dict__)
        return module.compare_indic_decimal_v2
    except (OSError, AttributeError, SyntaxError) as exc:
        raise SourceIntegrity('source_integrity') from None


def _capture(reference, candidate, reference_digits, candidate_digits):
    if any(type(x) is not str for x in (reference, candidate, reference_digits, candidate_digits)):
        raise TypeError('Expected four ordinary string arguments.')
    if not DECLARATION.fullmatch(reference_digits) or not DECLARATION.fullmatch(candidate_digits):
        raise ValueError('invalid_arguments')
    if len(reference) + len(candidate) + 2 > MAX_INPUT_BYTES:
        raise ValueError('input_limit')
    if any(c in value for value in (reference, candidate) for c in ('\r', '\n')):
        raise ValueError('expected_two_lf_lines')
    try:
        reference_bytes, candidate_bytes = reference.encode('utf-8'), candidate.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('invalid_utf8') from None
    if len(reference_bytes) + len(candidate_bytes) + 2 > MAX_INPUT_BYTES:
        raise ValueError('input_limit')
    return candidate_bytes


def _runs(text):
    start = None
    spans = []
    for i, char in enumerate(text):
        if ord(char) in DECIMALS:
            if start is None:
                start = i
        elif start is not None:
            spans.append((start, i))
            start = None
    if start is not None:
        spans.append((start, len(text)))
    return spans


def _shape(text, start, end):
    # The only terminal delimiters are explicitly permitted sentence stops.
    # Bare token + stop is ambiguous, not a way to accept a trailing point.
    has_stop = text.endswith(('.', '।'))
    body = text[:-1] if has_stop else text
    if not body or body.startswith(' ') or body.endswith(' '):
        return False
    words = list(re.finditer(r'[^ ]+', body))
    if has_stop and len(words) < 2:
        return False
    selected = 0
    for word in words:
        if word.span() == (start, end):
            selected += 1
            continue
        value = word.group()
        if ord(value[0]) not in LETTERS or any(ord(char) not in WORD_BODY for char in value):
            return False
    return selected == 1


def select_span(reference, candidate, reference_digits, candidate_digits):
    """Select a structural candidate and return token-only v2 evidence; always review."""
    raw = _capture(reference, candidate, reference_digits, candidate_digits)
    zero = STARTS.get(candidate_digits)
    report = dict(schema='cue-lab-literal-span-review/1', scope='selected-literal-token-only',
                  selection_status='abstain', reason='unsupported-candidate-declaration',
                  context_not_evaluated=True, review_required=True,
                  declared_candidate_digits=candidate_digits if zero is not None else None,
                  candidate_text_sha256=_sha(raw), selected_span=None, token_comparison=None)
    if zero is None:
        return report
    spans = _runs(candidate)
    if len(spans) != 1:
        report['reason'] = 'no-decimal-run' if not spans else 'multiple-decimal-runs'
        return report
    start, end = spans[0]
    token = candidate[start:end]
    if end - start > 32:
        report['reason'] = 'over-width'
        return report
    if any(not zero <= ord(char) < zero + 10 for char in token):
        report['reason'] = 'outside-declared-alphabet'
        return report
    if not _shape(candidate, start, end):
        report['reason'] = 'unsupported-context-shape'
        return report
    token_bytes = token.encode('utf-8')
    utf8_start = len(candidate[:start].encode('utf-8'))
    original = _load_comparator()(reference, token, reference_digits, candidate_digits)
    # Only the exact pinned original v2 result governs the nested token comparison.
    report.update(selection_status='selected', reason='single-decimal-span',
                  selected_span=dict(codepoint_start=start, codepoint_end=end,
                                     utf8_start=utf8_start, utf8_end=utf8_start + len(token_bytes),
                                     token=token, token_sha256=_sha(token_bytes)),
                  token_comparison=original)
    return report


def _emit(fd, data):
    try:
        return os.write(fd, data) == len(data)
    except OSError:
        return False


def _error(code, status):
    _emit(2, code.encode('ascii') + b'\n')
    return status


def main(args):
    if args == ['--help']:
        return 0 if _emit(1, USAGE) else _error('output_io', 3)
    if len(args) != 4:
        return _error('invalid_arguments', 2)
    a, x, b, y = args
    if {a, b} != {'--reference-digits', '--candidate-digits'} or not all(DECLARATION.fullmatch(s) for s in (x, y)):
        return _error('invalid_arguments', 2)
    left, right = (x, y) if a == '--reference-digits' else (y, x)
    if os.isatty(0):
        return _error('stdin_tty', 2)
    raw = bytearray()
    try:
        while len(raw) <= MAX_INPUT_BYTES:
            part = os.read(0, MAX_INPUT_BYTES + 1 - len(raw))
            if not part:
                break
            raw.extend(part)
    except OSError:
        return _error('input_io', 3)
    if len(raw) > MAX_INPUT_BYTES:
        return _error('input_limit', 2)
    if raw.count(b'\n') != 2 or not raw.endswith(b'\n') or b'\r' in raw:
        return _error('expected_two_lf_lines', 2)
    try:
        reference, candidate, _ = raw.decode('utf-8', errors='strict').split('\n')
    except UnicodeDecodeError:
        return _error('invalid_utf8', 2)
    try:
        report = select_span(reference, candidate, left, right)
    except SourceIntegrity:
        return _error('source_integrity', 3)
    output = (json.dumps(report, separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')
    if not _emit(1, output):
        return _error('output_io', 3)
    # Every structurally valid outcome requires context review, equality included.
    return 11


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
