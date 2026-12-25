# Typed-field batch adapter /2 — explicit opt-in policy

Explicit opt-in integration of the already reviewed standalone civil-date comparator with the existing four typed routes. This is an in-memory written-field dispatcher, not field inference, a speech benchmark, general-language/calendar reasoning, medical/payment/scheduling advice or a model-quality score. Existing browser, public API helpers, comparators and v1 are unchanged. No new live/human/actual data.

## Version boundary

Preserve `field-batch/typed_batch.py` byte-for-byte (source SHA256 4ef9b882ee75055491ce966fcae9f6e79ceadaf40b87dcb930e6021fe339b168) and its existing /1 function, routes, exact schemas, exception class/behavior, output ordering, policy and tests. New standalone sibling `field-batch/typed_batch_v2.py` exports `compare_batch_v2(batch)` and its own `BatchError` subclass of ValueError. Opt into this version by explicit import/function and exact input schema; no dispatch by detecting version, field or text. v1 cannot receive a v2 input, v2 cannot receive v1 input. No alias for the other function or silent fifth /1 route/count. The old v1 byte-identical file and old documented Python example remain usable.

The separate sister module deliberately retains the existing reviewed fixed-source loading semantics, with a closed extended source map, rather than modify v1 or import comparator code through an ambient module name. Keep common source-loading paths and route semantics aligned in review; future security updates may require coordinated review of both versions. Trusted local Python/standard library, reviewed checkout and ancestors, and POSIX OS prerequisites apply. No programmatic caller-supplied import names, arbitrary path, external file data, credential, HTTP, network or subprocess. No claim of arbitrary in-process isolation or concurrent malicious filesystem defense.

## Closed input and capture

Exactly a built-in dict of length 2 with keys `schema`, `rows`; all keys exact built-in str. Schema must be exact built-in str value `cue-lab-typed-batch-input/2`. Rows exact built-in list length 1–128. Each row exactly built-in dict, all keys exact built-in str. All five routes share exact four base keys: `id`, `route`, `reference`, `candidate`. Only the one additional stipulated key appropriate to a route is present; no unknown/missing keys or both stipulated keys.

| Exact route | Exact field set | Underlying unchanged comparator |
|---|---|---|
| inr_numeric | four base keys only | numeric INR compare(reference, candidate) |
| inr_words | four base keys only | INR word compare(reference, candidate, mode="words") |
| inr_numeric_to_words | four base keys only | INR word compare(reference, candidate, mode="numeric_reference_to_words") |
| hindi_tagged_clock | base + stipulated_minute | Hindi tagged clock compare(reference, candidate, stipulated_minute=stipulated_minute) |
| civil_date | base + stipulated_date | Civil date compare(reference, candidate, stipulated_date=fresh_list_from_captured_triple) |

All route strings exact built-in str, case-sensitive, no aliases or fallback. `id` exact built-in str, 1–64 ASCII characters matching `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`, unique within batch, case significant. Opaque independent IDs, never personal information/keys. Reference and candidate exact built-in str, each 0–2048 Unicode codepoints inclusive, including empty, with 65,536 total codepoints inclusive over all reference and candidate strings. No truncation, normalization, stripping, partial matching/repair or cross-type mode guessing. Strings within transport caps pass through unchanged even if unsupported by the comparator (including 161+ codepoints within transport caps, control/unlisted characters, ambiguous text, different context); underlying exact Abstain trace remains observable. No expected labels/scores.

Clock metadata: exact built-in int in inclusive 0..1439, no bool, float, string, int subclass or missing/null. Forbidden on all other routes.

Civil-date metadata: `stipulated_date` exact built-in list, exactly 3 elements in year/month/day order, each exact built-in int (no bool, float, numeric string, int subclass, dict, tuple, list subclass, null, missing or extra items). Snapshot to immutable tuple before any source read. Validate that tuple by pure integer arithmetic using the same Gregorian domain as frozen civil-date comparator: year 1..9999, month 1..12, day 1..month maximum; 31 days in 1/3/5/7/8/10/12, 30 in 4/6/9/11, February 28 or 29 iff leap year (divisible by 4 and not by 100 unless divisible by 400). Applies proleptically with no historical adoption gaps; never convert, roll or repair. The pure metadata guard runs before any module source read; it must not load or execute the civil-date comparator to validate metadata. Invalid date metadata is malformed *batch metadata*, not an evaluated Abstain row. Valid stipulation that disagrees with supported reference gives unchanged underlying reference-stipulation-mismatch Abstain; unsupported reference/candidate text with valid stipulated metadata yields unchanged comparator trace. Typed tags YMD/DMY/MDY and h23/h12 are explicit machine metadata, not speech or natural-language inference.

Validate the whole ordered payload before *any* fixed comparator module file opens, compilation or comparison. Capture each row into immutable tuple of original string fields and None/clock-int/date-tuple, and outer ordered tuple. Caller must not mutate concurrently; adapter never mutates inputs. Date dispatch constructs a fresh built-in list from the captured tuple for each call, so changing an originally supplied nested list after validation cannot change a later dispatch. No list alias leaks back to caller. No caller-supplied paths or serialized data accepted; caller responsible for JSON duplicate keys before creation of dict.

## Deterministic malformed-input refusal precedence

Same fixed v1 codes and check ordering, extended only for the v2 field set/stipulation:

1. Top level exact built-in dict length 2, all exact built-in str keys, exact required keys → `invalid_batch` if any fail.
2. Exact built-in str schema matching /2 → `invalid_schema` otherwise.
3. Exact built-in list rows, 1..128 → `invalid_batch` otherwise.
4. For each row in input order: built-in dict length 4 or 5, all exact str keys; check base keys subset of row and row subset of union of base and the two stipulated keys → `invalid_row_fields` otherwise.
5. Exact route string present in five-route set → `invalid_route` otherwise.
6. Exact fields for that route (one correct stipulated key only on clock/date) → `invalid_row_fields` otherwise.
7. Exact ID type/ASCII pattern/size → `invalid_id`; existing captured duplicate → `duplicate_id`.
8. Validate appropriate metadata shape/types/domain, capture immutable date tuple or integer minute → `invalid_stipulation` on any failure.
9. Exact text types and per-side codepoint cap → `invalid_text`.
10. Add both side lengths to total; if cumulative total above cap → `text_budget`.
11. Capture row and continue. No source checks or comparisons until all rows passed.

Error string is one fixed code only, no ID/raw text/path/underlying exception. No arbitrary object/coercion methods on input subclasses. Unknown route with invalid field union is a row-fields error first; unknown route with a permitted base/extra field shape is route error before route-specific exact field check. Duplicate ID precedes stipulation/text failures for that row; earliest invalid row in ordered batch stops the call.

## Fixed source integrity and result

Only needed comparator source keys mapped to fixed module-relative paths from the trusted checkout root (unchanged public comparator bytes):

| Source role | Relative path | Exact SHA-256 |
|---|---|---|
| numeric | currency-lab/inr_comparator.py | 270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733 |
| words | currency-words/inr_words.py | 6466f7608b2d525183c965fbf6db21d764e09932a19919ceaa3a3dc49fceab5b |
| clock | hindi-clock/hindi_clock.py | 6a9929b113dd454665782cb62dcbf7a60e878f572aeec04c991c1752fbe2fd10 |
| bridge (precheck) | currency-words/reference/inr_comparator.py | 270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733 |
| date | civil-date/civil_date.py | 27a8ba42eb58053b72b23d553f8bf9b6da72757d60a655a8ea4a24ea25a90336 |

Exact needed sets: numeric route numeric; either INR word route words; numeric-to-word route additionally bridge; Hindi clock clock; civil date date. Union across valid batch. No unrelated comparator read or execution. Required bytes all verified before compiling any; bridge additionally prechecked for numeric-to-word, retaining original word comparator's separate lazy pinned reference read/compilation. Source opens fixed root and nested dirs with descriptor-relative no-follow, root/child directory identity checks, fixed regular single-link files via nonblocking/no-follow, pre/open/post and terminal name identity checks, bounded max 32768 bytes per file, SHA-256 exact before compiling verified bytes into fresh local modules. No sys.path/sys.modules mutation. Existing comparator source and runtime Unicode behavior unchanged. Source failure maps `module_integrity`; no row comparison occurs if any needed source fails. If underlying comparator call fails, `comparison_failed`; returned trace must be built-in dict and decision an exact built-in str in ACCEPT, REJECT, ABSTAIN, otherwise `unexpected_comparison`. Even if an earlier pure comparison occurred, no partial results returned on any failure. No retry or fallback.

Successful result exact built-in dict keys `schema` fixed literal `cue-lab-typed-batch-result/2`, `rows` built-in list preserving order, and `route_counts` dict. Each result row has exactly `id`, `route`, `comparison` (complete unchanged returned trace), no additional labels or full reference/candidate text. Counts are built-in integer counts of decisions, nonnegative, all five routes in these insertion order: inr_numeric, inr_words, inr_numeric_to_words, hindi_tagged_clock, civil_date; each exactly ACCEPT, REJECT, ABSTAIN in this order; absent route maps all three to zero. No pooled count or accuracy score, no estimated eligibility. Parsed field values and opaque IDs are data. Output schema distinguishes v2 from v1 even if only old routes occur.

## Local reproducibility scope

The v1 implementation, policy, test file and documented example remain unchanged. The v2 test suite verifies exact direct traces for transport-eligible already-visible constructed controls, plus v1 replay for old routes. Invalid types or invalid stipulated metadata are transport refusals, not changed comparator decisions. Independent policy review controls were authored before v2 source freeze. The included local constructed tests verify the exact version boundary, mixed five-route order/counts, absent zeros, immutable capture of date stipulation and input strings, independent Gregorian arithmetic, refusal precedence, text/ID/row bounds, fixed-source closure and date/bridge integrity, no ambient comparator lookup and no partial results. See README-V2.md for the locally reproducible suites and example. No separate speech, model quality, human results or real-use coverage claim; the browser and optional API clients remain unchanged.
