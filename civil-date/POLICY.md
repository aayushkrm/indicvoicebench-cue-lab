# Exact typed civil-date policy /1

Constructed written records only. This narrow comparator addresses day/month order ambiguity and exact valid Gregorian date equality under stipulated machine metadata. It does not evaluate spoken dates, ASR/TTS, human understanding, general-language semantics, practical scheduling, financial/medical dates, local calendar usage, historical observance, or dates at locations/time zones. Existing public Cue Lab time/code, INR, Hindi clock and original batch v1, browser and their evidence are not changed. No real data, API, audio, provider result or human labels enter this development exercise.

## Basis for the deliberately narrow grammar

[RFC 3339 §§5.6–5.7](https://www.rfc-editor.org/rfc/rfc3339.html#section-5.7) describes Gregorian numeric month/day limits (and points to [Appendix C](https://www.rfc-editor.org/rfc/rfc3339.html#appendix-C) for leap-year arithmetic). These ground date validity only. [UTS #35 / CLDR release 47, Part 4: Dates](https://www.unicode.org/reports/tr35/47/tr35-dates.html#Date_Format_Patterns) illustrates alternative field orders and explicit numbering systems for date patterns, motivating the need to know a written field's order rather than guessing. [Unicode Digit Terminology](https://www.unicode.org/terminology/digits.html) defines the ASCII and Devanagari decimal character sets. Neither the machine tags, fixed English labels, exact separators, width, uniform-script rule, year bounds nor abstention policy below are asserted to be official RFC/CLDR formats, locale preferences or natural spoken forms. No full RFC3339 timestamp parsing, CLDR parsing/normalization or calendar conversion is implemented. The specified Gregorian rules are applied proleptically across the chosen positive-year range without adoption-date gaps; this is arithmetic, not a claim about any historical civil calendar.

## Exact supported written fields

A supported field has one of exactly three invented neutral English labels. Context IDs and labels are fixed (ASCII case and spaces as shown):

| Context ID | Label |
|---|---|
| workshop_enrollment | Workshop enrollment date |
| archive_release | Archive release date |
| exhibition_opening | Exhibition opening date |

Full grammar (notation braces are meta, not literal):

- {label} [YMD]: {YYYY}{s}{MM}{s}{DD}.
- {label} [DMY]: {DD}{s}{MM}{s}{YYYY}.
- {label} [MDY]: {MM}{s}{DD}{s}{YYYY}.

Exactly one U+0020 ASCII space between the label and bracketed tag. Tags are exactly uppercase ASCII [YMD], [DMY], [MDY], followed immediately by ASCII colon and one U+0020 space. The token has exactly two separators of the **same** kind, either ASCII hyphen-minus U+002D or ASCII solidus U+002F, with no spaces. Y has exactly four digit codepoints, M and D exactly two each; padding where needed is required and no other width is supported. The final ASCII full stop U+002E is mandatory, directly after the token. Nothing else.

One side's entire numeric token (all eight digit positions across the three components) must use only one exact digit set: ASCII 0123456789 U+0030–0039, or Devanagari ०१२३४५६७८९ U+0966–096F. Separately supported sides can use different uniform allowed sets, tag order and separators. Explicit tag determines interpretation even when both D/M numbers at most 12; never infer order from number range, tag absence, token shape, locale, other side or stipulated date. Even an untagged apparently unique YYYY-MM-DD is unsupported. Convert only allowlisted uniform token digits by subtracting their codepoint zero base; no other digits or normalization.

Input exact Python type str (not subclasses, numbers, Boolean, list, etc.), at most 160 Unicode codepoints unaltered, no truncation. No strip, case-fold, whitespace collapse, NFC/NFKC, general digit Unicode-category matching, confusable, punctuation, label, transliteration or separator repair. Controls, zero-width/directional marks, NBSP/line breaks, other scripts/compatibility digits, unexpected characters are not accepted. Exact context is required: no qualifiers, negatives, alternatives, comparisons, relative dates, ranges, omitted or two-digit years, named months, ordinals, week/ordinal dates, era/calendar suffixes, date-times/timezones/instants, additional fields, or any unlisted context.

Domain: Gregorian date triple (Y,M,D) with 1 ≤ Y ≤ 9999, 1 ≤ M ≤ 12, and 1 ≤ D ≤ days_in_month. Months 1/3/5/7/8/10/12 have 31 days, 4/6/9/11 have 30, February has 28 or 29. Leap iff Y divisible by four and not by a hundred unless also divisible by four hundred. No year zero or negative year. Do not roll, clamp, carry or repair an invalid day/month, truncate or round values. No conversion to timestamps, timezone offsets, day-of-week or scheduling calculation. Date equality is equality of the exact valid integer triple; canonical ASCII display YYYY-MM-DD is a convenience label only.

## Closed side schema and failure precedence

API `parse_field(value)` returns exactly these keys:
`supported` (bool), `reason` (enumerated str), `context` (context ID or null), `order` (YMD, DMY, MDY or null), `separator` (-, / or null), `digit_script` (ascii, devanagari or null), `ymd` (fresh JSON-style list of three exact int in Y/M/D order, or null), `canonical_ascii_yyyy_mm_dd` (ASCII zero-padded date string or null).
Unsupported side always has both last value fields null, no partial numbers, no raw input echo. Fixed recognized metadata may survive only as detailed below. Supported value always has all metadata populated, reason `parsed_exact_civil_date`. Never return arbitrary input as a reason, context, tag or other field.

Evaluation order is explicit; first failing stage wins, and only metadata from completed stages is retained:

| Stage | Pass condition | Failure reason | Metadata retained on failure (others null) |
|---|---|---|---|
| 1 | exact type str | non_string | none |
| 2 | length ≤160 codepoints | length_cap | none |
| 3 | starts with known exact label plus one ASCII space, and ends with ASCII full stop; remove matched prefix and exactly one final character | context_syntax | none |
| 4 | remaining body starts with known exact tag plus ASCII colon and exactly one ASCII space; remove that marker prefix | order_syntax | context |
| 5 | remaining token contains exactly two total occurrences of ASCII hyphen-minus/solidus combined; they are identical; split into 3 exact-width components according to order | date_shape | context, order |
| 6 | every one of the eight component codepoints belongs to either exact digit set; any outside-set codepoint wins even if other positions mix sets | unsupported_digit_set | context, order, separator |
| 7 | all eight digits belong to just one of the two sets | mixed_digit_scripts | context, order, separator |
| 8 | map three integer values according to tag; valid proleptic Gregorian triple | invalid_gregorian_date | context, order, separator, digit_script |
| success | complete prior stages | parsed_exact_civil_date | all fields populated |

The prefix tests in stages 3–4 are intentionally sequential metadata recognition; remaining bytes must pass all later stages, no substring matching. A leading blank/case-change/missing terminal period/trailing blank fails context_syntax. Double space *after* the label leaves an extra space before tag, thus order_syntax. Double space after the colon leaves an extra space in the token, thus usually date_shape (unless its component widths happen still to pass, in which case unsupported_digit_set). Extra punctuation or a Unicode separator cannot be repaired. A malformed component with correct width but any outside-set character is unsupported_digit_set. Stage 5 does not recognize a separator on width failure. No side becomes supported before every stage succeeds.

## Comparison and independently stipulated reference

API `compare(reference, candidate, *, stipulated_date)` requires the keyword; missing it is a Python interface error, not a default. A valid stipulation has exact Python type list (not tuple/subclass/str/dict/etc.) of length 3; each element exact type int, not Boolean, float, numeric string or int subclass. In Y/M/D order the triple must satisfy the same Gregorian bounds. Invalid shape/type/range gives invalid stipulation null. For valid supplied list, return a fresh list copy, never mutate input.

Parse both sides independently regardless of whether either side or stipulation is valid. Supported traces remain fully retained even when overall decision abstains (including candidate when reference is unsupported or reference/stipulation mismatch). Exact output keys: `schema` fixed literal cue-lab-civil-date-comparison/1, `decision` one of ACCEPT/REJECT/ABSTAIN, `reason` from below, `stipulated_date` valid fresh YMD list or null, `reference` side trace, `candidate` side trace.

| In this precedence order | Decision | Reason |
|---|---|---|
| Reference unsupported | ABSTAIN | reference_unsupported |
| Supplied stipulation invalid | ABSTAIN | invalid_stipulated_date |
| Supported reference triple not equal to valid stipulation | ABSTAIN | reference_stipulation_mismatch |
| Candidate unsupported | ABSTAIN | candidate_unsupported |
| Both supported but contexts differ | ABSTAIN | context_mismatch |
| All above gates pass, canonical triples equal | ACCEPT | equal_civil_date |
| All above gates pass, canonical triples unequal | REJECT | different_civil_date |

ABSTAIN is not evidence for equality or difference; REJECT is reserved for two supported valid dates in the same exact context with independently stipulated reference checked and differing triple. Explicit tags may differ; they resolve field order and are not interpreted as a changed event. Different context always abstains, even for equal or unequal valid dates. No untyped fallback. Input labels/values are not interpreted as natural speech or arbitrary textual facts. Exact triplets are generated only for valid fields and compared without floating point.

## Constructed regression boundaries

Development labels were fixed before implementation. Separately authored policy controls were kept unseen until the implementation froze, and are now visible written-policy regressions, not a new blind test. Report decision and both side traces, decisive coverage and wrong decisive counts separately for each cohort. Unsupported-side reason/metadata checks and generated grammar/arithmetic probes are deterministic software QA, not population, speech or language accuracy. No retrospective scoring or combining cohort denominators. The constructed inputs cover explicit order tags, separators, uniform digit sets, Gregorian date boundaries, reference stipulation and context guards, malformed/unsupported notation, and strict input/refusal behavior. Local arithmetic probes use independently implemented standard-library date validity for selected construction boundaries. No actual provider/recording/human data enter these checks. The comparator is a standalone local Python module. The browser and original batch v1 do not dispatch to it; the separately versioned opt-in batch v2 may call the exact unchanged comparator under its stricter typed metadata transport. The standalone QA concerns this comparator, not batch integration.
