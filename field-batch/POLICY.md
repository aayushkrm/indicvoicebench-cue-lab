# Typed-field batch adapter / version 1

A small offline Python in-memory dispatcher for the unchanged public numeric-INR, INR-word and machine-tagged Hindi schedule-field comparators. Its purpose is to process explicitly typed collections, not to infer the field type, benchmark models, adjudicate natural language, or certify payment/scheduling decisions.

## Closed input schema

`compare_batch(batch)` accepts exactly a built-in dict with keys `schema` and `rows`. Schema is the exact built-in string `cue-lab-typed-batch-input/1`. Rows is a built-in list of 1–128 built-in dicts. All dict keys are exact built-in strings. Every row has exactly `id`, `route`, `reference`, `candidate`; it has one additional `stipulated_minute` key only for the Hindi tagged clock route.

| Exact, case-sensitive route | Exact existing comparator call |
|---|---|
| `inr_numeric` | numeric INR `compare(reference, candidate)` |
| `inr_words` | INR word `compare(reference, candidate, mode="words")` |
| `inr_numeric_to_words` | INR word `compare(reference, candidate, mode="numeric_reference_to_words")` |
| `hindi_tagged_clock` | Hindi tagged clock `compare(reference, candidate, stipulated_minute=stipulated_minute)` |

The route is required, not derived from either string. Only the two word routes use the precise existing word mode. The clock stipulation is required, exact built-in int 0–1439 inclusive; bools, floats, strings, null and out-of-range values are malformed *batch metadata*, not independently scored fields. It is forbidden on currency routes. No implicit mode switch, partial comparison, cross-currency/time conversion, guessing, or retry. Tags h23/h12 remain invented machine metadata in an exact written record, not official Hindi notation or expected speech.

IDs are distinct within a batch, exact built-in strings, 1–64 ASCII characters matching `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`. Case is significant. Use independently assigned opaque IDs, not names, keys or personal information. Reference and candidate are exact built-in strings, each at most 2,048 Unicode code points (empty allowed), with a 65,536-code-point limit over all reference/candidate strings in a batch. The dispatcher never strips, normalizes, parses, repairs, copies a partial string or truncates. Values inside these transport bounds but beyond the comparator's own 160-codepoint policy limit yield the unchanged parser's original length-cap Abstain trace. Unsupported text, including ambiguous values or changed contexts, yields the underlying comparator's exact result; it is not malformed batch metadata. No expected labels or scores are accepted.

Any wrong schema, types, subclass/container, unknown or missing keys, duplicate ID, invalid route/stipulation, string or aggregate length violation refuses the entire batch before any module load or comparison. Validate and capture the ordered rows into immutable tuples of the original strings/primitives first. Caller must not mutate the input concurrently; this is not a defense against arbitrary in-process Python code. A caller that parses JSON is responsible for duplicate-key handling before creating dicts; the adapter reads no serialized data or files supplied by the caller.

## Result and failure semantics

A successful result is a fresh dict with `schema: "cue-lab-typed-batch-result/1"`, `rows` (input order, each exactly `id`, `route`, `comparison`) and `route_counts`. The latter always contains all four route names, each mapping `ACCEPT`, `REJECT`, `ABSTAIN` to nonnegative integer counts of that route's actual decisions. Absent routes have three zeros. Each comparison is the full unchanged returned nested dict of the selected public comparator. Do not add data, change trace metadata or interpret unsupported as wrong; output contains no full source/candidate text echo or label correctness/accuracy aggregation. Typed traces intentionally preserve parsed field values; callers should treat them and IDs as data.

Malformed input raises a fixed-code `BatchError` (ValueError subclass), with no row ID, text, filesystem path or underlying exception in its message. The fixed codes are invalid_batch, invalid_schema, invalid_row_fields, invalid_id, duplicate_id, invalid_route, invalid_stipulation, invalid_text, text_budget, module_integrity, comparison_failed, unexpected_comparison. If fixed-source integrity or execution/comparison fails, raise instead of returning partial rows/results. No network, credentials, API, file-output writer, command-line parser, caller-supplied import or path, broad inference or actual data.

## Trust and fixed source loading

Only the needed original source files are loaded from fixed paths relative to the adapter's own trusted checkout (not caller-supplied paths or ambient module names). The exact existing comparator digests are pinned. For a numeric-to-word batch, also precheck the exact bundled numeric bridge copy before any row comparisons; the unchanged word comparator retains its own lazy pinned-reference read/validation. Use POSIX descriptor-relative no-follow/nonblocking opens of fixed regular single-link files, bounded read of at most 32,768 bytes per source, exact SHA-256, pre/open/post file identity, verify source bytes before compiling only those bytes into a fresh local module. No sys.path/sys.modules mutation. Load every required source before exercising any comparator. The only runtime reads by this adapter are fixed trusted source modules and the existing bridge's own verified reference. The caller must trust this adapter, reviewed checkout/ancestors, interpreters/std library and OS; this is not arbitrary-code isolation or concurrent malicious filesystem defense. Preserve the old module logic and runtime Unicode behavior. Node or a browser is not used by this interface.

## Verification scope

Compare ordered direct full traces on the eligible already-visible constructed controls plus explicit route refusal/boundary cases, not new corpus/accuracy claims. A control with non-string source/candidate or invalid clock metadata is outside this narrower batch transport contract and is deliberately refused, not retuned. Test exact schema/malformed whole-batch fail-before-load, duplicate IDs, caps, unsupported text forwarded unchanged, exact routes/counts/order, no caller mutation, no raw text in errors, trusted fixed-source identity/tamper/symlink/FIFO/hardlink refusal, bridge copy integrity and no ambient import dispatch. No new provider/audio/human observation, no modified prior comparators, fixtures or public browser.
