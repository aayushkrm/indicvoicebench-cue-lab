# Source-bound literal review (written-only v2)

A detached code token may still match even when the complete displayed line has changed. This separate in-process adapter verifies the caller's independently retained full written line, source SHA-256 and exact UTF-8 byte span **before** the unchanged original literal v2 comparison. It is not a new token grammar, automatic extraction, context validator or provider integration. The [existing checkpoint recording](https://github.com/aayushkrm/indicvoicebench-cue-lab/tree/ce672417b26e7986fca6695793f55876dd4e2842/checkpoint-2) shows the original v1 local check of a prior manual UI response, not this new v2 adapter or a live REST call.

## Try it locally

From a trusted POSIX checkout with Python, standard library only. The independently invented old line, source pin and byte offsets below are frozen in [the controls](source-bound-literal-controls.json) before implementation. They are not re-derived from the later selected text.

~~~python
import sys
sys.path.insert(0, "literal-digits")
from source_bound_literal import review_source_bound_literal

request = {
    "reference": "00329",
    "reference_digits": "ascii",
    "source_utf8": b"Old label is 00329.",
    "expected_source_sha256": "6cee8cf0d66fb59589ffb1d487bc4e70aa570db84e22084be12fe04af3593b70",
    "span_start_byte": 13,
    "span_end_byte": 18,
    "candidate_digits": "ascii",
}
original = review_source_bound_literal(request)
changed = review_source_bound_literal(dict(request, source_utf8=b"New label is 00329."))

assert original["status"] == "review_required"
assert original["token_comparison"]["state"] == "accept"
assert changed["status"] == "hold"
assert changed["reason"] == "source_digest_mismatch"
assert changed["token_comparison"] is None
~~~

Both lines contain the same invented code at the same byte offsets; comparing the detached token alone accepts either. The source-bound check holds the changed full line against the original independent source pin, without invoking the comparator. A legitimately independently pinned new line still needs its own exact full field selection; reusing an old offset that no longer covers the complete run holds rather than silently moving it.

## Closed input and review

The one ordinary built-in dict has exactly seven keys, shown above. The reference is an independently stipulated complete identifier (ordinary str); source_utf8 is the exact complete captured written line as ordinary bytes, strict UTF-8 with no CR/LF, excluding framing LF. Offsets are ordinary ints (not bool), zero-based, half-open byte boundaries, not codepoint, grapheme or UTF-16 indices. expected_source_sha256 must be 64 lowercase ASCII hexadecimal characters and independently retained before review. No caller path, file, arbitrary module, JSON transport, CLI, default alphabet or inferred script is accepted. Reference and complete source bytes plus two conceptual LF bytes are bounded at 16,384, with bounded pre-encoding lengths; never truncated or normalized.

Declare each alphabet explicitly using the [existing ten-alphabet v2 profile](README-PROFILE-V2.md). A syntactically valid unknown candidate declaration holds; unknown or unresolved reference remains original nested ABSTAIN after verified selection. The adapter verifies the exact whole-source digest and both scalar boundaries, loads the exact pinned original [span selector](README-SPAN.md) source and checks that the supplied interval equals its one complete maximal Unicode 17 decimal run, at most 32 digits in the declared alphabet with the original narrow source-line shape. It never uses the original automatic span proposal, searches for an expected match, changes endpoints or interprets negation or omitted context. Only then it invokes the exact original pinned v2 comparator once on the caller's supplied slice.

Every result is a fixed ordinary dict: schema, scope, status, reason, context_not_evaluated, review_required, token_comparison. Both booleans are **true in every outcome**. A fully verified selection returns review_required/source_span_verified with the unmodified original nested token ACCEPT/REJECT/ABSTAIN report. A stale/partial/ambiguous/unsupported span returns hold, malformed input returns refused_input, and fixed dependency or unexpected comparison faults return local_failure. All such outcomes have null token_comparison. No raw reference, token, source bytes, hash, byte offset, path, arbitrary unknown declaration or exception is returned. Known nested alphabet declarations remain as in original v2.

| Independently authored written case | Result |
|---|---|
| Same complete leading-zero code, exact source pin and span | Review required; nested Accept |
| Different length/order with valid source binding | Review required; nested Reject |
| Empty or unsupported declared reference | Review required; nested Abstain |
| Changed line, same code and byte offset, prior source pin | Hold; no token comparison |
| Selected matching suffix of one longer digit run | Hold; no token comparison |
| Repeated digit run, mixed glyphs, unknown candidate, unsupported shape | Hold; no token comparison |
| Invalid UTF-8, range or scalar boundary | Refused input; no token comparison |
| Exact code in unrelated/negated line | Review required; nested Accept only |

Source digest equality is byte consistency, not a signature, correct source identity, provider-authenticated receipt, actual speech provenance or approval. Keep the independent exact source bytes, digest and declared offsets in a private evidence record; low-entropy source/identifier hashes do not provide confidentiality. The caller, local checkout and interpreter are trusted, not an adversarial in-process or filesystem sandbox. Nothing is sent, booked, paid or changed outside this pure local result.

## Verify the original and new boundaries

~~~sh
python -S -B -E -m unittest discover -s literal-digits -p test_source_bound_literal.py -v
~~~

Eleven grouped methods include the original 29 prospectively frozen invented cases: 12 source/span-verified reviews (8 nested Accept, 2 Reject, 2 Abstain), 12 holds and 5 malformed refusals. Original selector and direct v2 reports are compared with the predeclared labels/offsets and full nested reports. Additional exact-type, precedence, no-echo, pinned-source and fault checks verify that the comparer is absent on holds/refusals and invoked once only for a valid bound selection. These are constructed software controls, not measured provider/model accuracy, speech recognition, language coverage or human-context judgments. Actual earlier UI response content is not included in this module or its test fixtures. One additional grouped matrix crosses all 100 ordered pairs of the ten declared digit alphabets through eight fixed constructed families: 800 cases, with 400 source/span-verified, review-required results (200 nested Accept and 200 Reject), 300 holds and 100 malformed refusals. Each review-required case checks the full original v2 result, and every case checks the exact safe outer envelope. These are positional glyph and source/span software properties, including deliberately repeated reference-independent refusals, not 800 independent linguistic samples, ten tested languages or provider observations.

