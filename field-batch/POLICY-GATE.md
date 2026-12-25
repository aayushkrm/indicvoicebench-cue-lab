# Cue Lab · typed script-change gate /1

Developer-facing pre-synthesis change review or post-recognition **written** comparison: same explicit intended field, exact typed route and independently stipulated metadata, two representations. Exposes newly changed/unresolved written checks and all other unsafe proposed checks; no automatic rewriting, field extraction, mode inference, speech claim, provider request or production deployment guarantee. Separate opt-in Python interface, not a replacement for the stable v1/v2 batch or prospective listener concordance. The browser time/code examples are not included; only five v2 Python routes.

## 1. Version and trusted boundary

`field-batch/script_change_gate.py` exports `compare_script_change_gate(change_set)` and `GateError(ValueError)`. Input schema `cue-lab-script-change-gate-input/1`; output schema `cue-lab-script-change-gate-result/1`. No aliases to v1 or v2 and no automatic schema selection. Existing `field-batch/typed_batch.py` (SHA-256 `4ef9b882ee75055491ce966fcae9f6e79ceadaf40b87dcb930e6021fe339b168`) and `field-batch/typed_batch_v2.py` (SHA-256 `37567bffe241f3b9b1f1b89ec98d365f138a0e695e10c19129d87331288f1872`), comparators, existing tests, UI/API helpers are unchanged. Trusted POSIX reviewed local checkout/ancestors/OS and Python standard library required; caller must not mutate inputs concurrently. No CLI, arbitrary path, JSON file read, credentials, network/subprocess, ambient module lookup, or OS sandbox/security certification. Caller parses/validates serialized duplicate keys before constructing Python dicts.

## 2. Closed input

Top-level exact built-in dict of length 2, exact built-in str keys `schema`, `rows`. Schema exact built-in str literal above. `rows` exact built-in list of **1..64** rows, order preserved. Each row exact built-in dict, all exact built-in str keys, base fields exactly `id`, `route`, `reference`, `baseline`, `proposed`, plus only the stipulated key appropriate to its exact route:

| Route | Exact additional field | Existing v2 routing |
|---|---|---|
| `inr_numeric` | none | numeric INR |
| `inr_words` | none | INR word/word |
| `inr_numeric_to_words` | none | numeric reference to word candidate |
| `hindi_tagged_clock` | `stipulated_minute` | Hindi machine-tagged HH:mm or h12 |
| `civil_date` | `stipulated_date` | tagged Gregorian date |

One shared reference/route/stipulation per row: no per-side metadata, duplicate/independently aligned record arrays, extra/missing fields, auto-normalization, mode guessing, fallback or expected labels. Baseline and proposed are separate candidate written strings, both compared to the very same intended reference. Route exact str, closed case-sensitive tokens. ID exact str, ASCII `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`, case significant, unique per set; opaque non-personal IDs. Reference/baseline/proposed exact built-in str (not subclasses), each 0..2048 Python Unicode codepoints inclusive; empty and comparator-unsupported values within cap pass unchanged (no trimming/normalization/truncation). **Doubled reference transport budget** `sum(2*len(reference)+len(baseline)+len(proposed)) <= 65536` over the full ordered change set. This matches the actual 2n v2 dispatch rows' total codepoints. It is not sum of the three surface lengths alone. No Unicode-script repair; underlying unsupported traces remain. Clock metadata exact built-in int 0..1439 (bool/float/string/subclass forbidden). Civil date exact built-in list of three exact built-in ints `[year,month,day]`, snapshot to immutable triple, year 1..9999, month 1..12, day valid for proleptic Gregorian (400-year leap rule; no roll/repair). No null/missing/extra/tuple/subclass. A valid stipulation contradicting supported reference is a comparator abstention, not malformed gate. Invalid stipulation is input refusal before any source read. Other routes forbid both metadata keys.

Validate and immutably snapshot every row before any fixed-source access. Snapshot each row as immutable original ID, route, three immutable exact strings and none/int/date tuple, outer tuple. Do not mutate the caller. Allocate two new v2 rows per captured row only after successful validation; separate freshly constructed date lists per side. Input data can contain unsupported Unicode/control/lone surrogate values within transport caps; do not encode/normalize them in transport (underlying comparators abstain as appropriate). Exact built-ins avoid implicit coercion/operator dispatch on subclasses.

## 3. Deterministic refusal precedence

Public `GateError` with one fixed string code only, from the closed codes below; never raw ID/text/metadata/path/underlying exception. Evaluate checks sequentially:

1. Top exact dict length 2, all exact str keys, exactly `schema`/`rows` → `invalid_gate`.
2. Exact str input schema → `invalid_schema`.
3. Exact list, length 1..64 → `invalid_gate`.
4. For each ordered row, exact dict length 5 or 6, exact str keys; base field set subset and row fields subset of union of base + both stipulated keys → `invalid_row_fields`.
5. Exact str route in five-route set → `invalid_route`.
6. Exact route-specific fields (only permitted extra metadata key, none for nonstipulated routes) → `invalid_row_fields`.
7. ID exact type/pattern/size → `invalid_id`; duplicate previously captured ID → `duplicate_id`.
8. Valid exact clock/date metadata per above (validate date by pure integer arithmetic, not comparator import/read) → `invalid_stipulation`.
9. All three exact str types and per-side cap → `invalid_text`.
10. Add doubled-reference total; if cumulative cap exceeded → `text_budget`.
11. Capture immutable row and continue. First failing row in input order wins. No comparator or v2 file read for any refusal in steps 1..10, even late-row errors.

## 4. One exact paired dispatch, pinned source and defensive result

After all inputs valid, the gate loads **only** the fixed sibling `typed_batch_v2.py` via fixed module-relative descriptor path; SHA-256 exactly `37567bffe241f3b9b1f1b89ec98d365f138a0e695e10c19129d87331288f1872`, regular single-link file, max 32,768 bytes, trusted root and `field-batch` directory identity, no-follow/nonblocking and pre/open/post/terminal identity checks matching v2's fixed-source loader boundary. No ambient `import typed_batch_v2`, caller-selected import/path, `sys.path` or `sys.modules` mutation. Compile exact verified bytes into a fresh local module with its real fixed `__file__` so its unchanged source pins/paths work. Source open/digest/compile/interface failure → `module_integrity`; don't execute other source or compare. V2 then performs its own unchanged needed comparator source checks and validation; do not bypass its public interface or duplicate its comparator arithmetic. No read of unrelated comparator or v1, except existing unchanged v2 needed source behavior. Existing trust limits (trusted checkout ancestors, standard library, Python/OS; no defense against hostile in-process mutation or all same-UID races) remain.

Exactly **one call** to loaded `compare_batch_v2` with `{"schema":"cue-lab-typed-batch-input/2","rows":[...]}`; 2n adjacent rows, same captured intent per pair, baseline then proposed. Row position 1-based, internal v2 IDs `g0001-b` and `g0001-p`, four-digit zero-pad, max `g0064-p`. They cannot collide because generated independently of caller IDs. The v2 `candidate` receives captured baseline/proposed respectively; same original reference, route, valid clock integer or newly created date list per row. Do not pass original IDs to v2 or echo internal dispatch IDs in the gate result. No partial output, retry, fallback or repeated comparison. V2 `BatchError('module_integrity')` → `module_integrity`; `BatchError('comparison_failed')` → `comparison_failed`; every other v2 `BatchError` (including `unexpected_comparison` or unexpected validation failure of our generated rows) → `unexpected_batch_result`. Other unexpected invocation exceptions → `comparison_failed`; never expose original error. Only inspect the exact trusted v2 exception's single fixed arg for the two mapped codes, avoiding arbitrary exception string formatting.

Validate the complete v2 return before any public result construction: exact built-in dict of keys `schema`,`rows`,`route_counts`; exact schema `cue-lab-typed-batch-result/2`; exact list length 2n, exact ordered row dict keys `id`,`route`,`comparison`, exact built-in str matching generated ID and captured route, exact comparison dict with exact built-in str `decision` in `ACCEPT`,`REJECT`,`ABSTAIN`. Require exact route_counts dict containing five built-in str route keys, each exact built-in dict with three built-in str decision keys and nonnegative exact ints (not bool/subclasses); recompute by rows and require equality. Any envelope/ordering/identity/type/decision/count mismatch → `unexpected_batch_result`, no partial result. Do not reinterpret/recompute or alter any inner comparison trace; underlying pinned v2 returns complete original traces. The gate does not claim to independently validate arbitrary malicious nested trace objects; pinned sources and trusted Python are the boundary.

## 5. Exact output and decision policy

Successful result exact dict keys in order `schema`, `proposal_status`, `rows`, `route_transitions`. `schema` fixed result literal. Per row, exact keys in order `id`, `route`, `baseline_comparison`, `proposed_comparison`, `transition`, `flags`; original opaque ID and route; both complete exact unchanged v2 comparator traces, no rewritten fields. `transition` exact dict keys `baseline`, `proposed` with the corresponding decisions. `flags` exact dict of boolean `lost_accept`, `newly_rejected`, `newly_unresolved` in that order:

- `lost_accept` iff baseline ACCEPT and proposed is REJECT or ABSTAIN.
- `newly_rejected` iff baseline is not REJECT and proposed REJECT (includes ABSTAIN→REJECT).
- `newly_unresolved` iff baseline is not ABSTAIN and proposed ABSTAIN (includes REJECT→ABSTAIN).

A flag describes a state transition, not quality or improvement. They may overlap, never sum to a unique-row denominator. Same unsafe proposal remains unsafe even with no new flag. No `improved` flag, no inferred repair or severity ranking between REJECT and ABSTAIN. Rows returned in original input order. The result does not add raw reference/baseline/proposed fields; unchanged traces can include parsed field/context metadata and values, so treat result as caller data, not anonymity or disclosure approval.

`route_transitions` exact dict all five route keys in same v2 order `inr_numeric`, `inr_words`, `inr_numeric_to_words`, `hindi_tagged_clock`, `civil_date`, each `transition_counts` and `flag_counts`. `transition_counts` exact 3×3 dict of nonnegative int counts, BOTH axes `ACCEPT`, `REJECT`, `ABSTAIN` in that order; outer = baseline, inner = proposed. Each input row increments exactly one cell; unused routes full zeros. `flag_counts` exact keys `lost_accept`, `newly_rejected`, `newly_unresolved` nonnegative ints per route, counting flags independently (overlap allowed). No pooled total, accuracy, percentage, speech result or expected-label count.

Top-level `proposal_status` precedence (even if baseline already unsafe): any proposed REJECT → `BLOCK_PROPOSED_REJECT`; else any proposed ABSTAIN → `REVIEW_PROPOSED_ABSTAIN`; else all proposed ACCEPT → `ALL_WRITTEN_CHECKS_ACCEPTED`. This is only a narrow written change-review status, never permission to issue a TTS/ASR request, deployment guarantee, user approval, model output or proof of meaning/hearing. Invalid source or invalid gate refuses without a proposal status. No automatic suggestion, rewrite, release action or network call.

## 6. Constructed regression scope

The visible invented development controls stipulate every decision transition on each five routes, with full original v2 traces and paired dispatch envelopes from the unchanged pinned v2. There are 7 development batches containing 64 rows and 128 original v2 traces; 79 separate malformed exact-JSON inputs and 14 additional boundary recipes are tested separately (not independent speech results). Both Python runtimes may reproduce these visible traces; UCD differences on other unsupported inputs follow the existing comparator. Tests check one-call paired payload, zero source/dispatch on malformed inputs, status precedence, absent zeros, immutable capture, exact types, date-list separation, defensive v2 envelope/error handling, fixed source boundaries and no ambient module lookup. This is software regression verification, not population, language, model, listening or speech-quality evaluation. See [gate guide](README-GATE.md).
