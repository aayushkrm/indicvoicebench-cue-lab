# Hindi typed schedule-field clock policy v1

**Invented written schedule fields only.** This is a separate typed-format illustration, not a natural-language, ASR/TTS, acoustic, speech or population-accuracy evaluation. Hindi label wording is stipulated for toy records and has not been independently fluency/naturalness-reviewed. The existing time/code and INR comparators remain unchanged.

## Primary evidence and scope boundary

- [Unicode Digit Terminology](https://www.unicode.org/terminology/digits.html) distinguishes ASCII decimal digits U+0030–U+0039 and Devanagari decimal digits U+0966–U+096F. The latter are used for Hindi and other languages. This motivates the two exact numeric codepoint sets, not treating a script as a language or accepting every Unicode decimal digit.
- [CLDR release 47: Hindi locale data (hi)](https://unicode.org/cldr/charts/47/summary/hi.html), Core Data → Numbering Systems, lists Latin digits as default and Devanagari as native; Gregorian time patterns include h:mm a (short) and HH:mm (24-hour flexible pattern), and the abbreviated formatting day-period values are am and pm. The same chart distinguishes flexible lexical dayparts. This does not say that every Hindi reader uses these exact formats, or that our toy templates are idiomatic.
- [UTS #35/CLDR release 47, Part 1: Core](https://www.unicode.org/reports/tr35/47/tr35.html) and [Part 4: Dates](https://www.unicode.org/reports/tr35/47/tr35-dates.html) distinguish hour-cycle conventions and hour/minute patterns; h23 is 0–23, h12 is 1–12 with a day-period cue for resolution, distinct from other hour cycles and variable day periods. Our explicit literal machine tags [h23] and [h12], spacing, labels, allowed AM/PM spellings and refusal policy are deliberately invented typed metadata and grammar, **not official CLDR/Hindi surface notation or something an ASR utterance is expected to include**.

This is a comparison of two exact written records under explicitly stipulated hour-cycle metadata. In particular an h23 field can represent unambiguous 10:00–12:59 without AM/PM because its technical tag supplies the hour cycle; the same bare token in ordinary text is not assumed to resolve a daypart. A previously untyped transcript must not be made decisive by guessing or attaching h23/h12. There is no inference about spoken daypart or date/event relationship.

## Closed text format

Every supported side is exactly one of these three invented neutral Hindi schedule-field labels followed by one ASCII space, the machine-mode tag, one ASCII colon, one ASCII space, the clock token, the literal final danda U+0964; nothing else. The context labels below are exact Unicode strings (internal spaces U+0020).

| Context ID | Exact label |
|---|---|
| workshop | कार्यशाला का आरंभ समय |
| exhibition | प्रदर्शनी का प्रवेश समय |
| reading | पठन सत्र का आरंभ समय |

Explicit full grammar (the notation braces are explanatory only and not literal):
- {label} [h23]: {HH:mm}।
- {label} [h12]: {h:mm SPACE meridiem}।

The tag literals are exactly lowercase ASCII bracketed [h23] and [h12]. The colon immediately after the closing bracket is ASCII U+003A, followed by exactly one ASCII space. The separators within the clock are also ASCII colon only. There is one exact final U+0964 danda, no preceding extra space, no ASCII period or extra punctuation afterward. No leading/trailing whitespace, doubled spaces, NBSP, tabs, line separators, inserted marks, casing normalization, NFC/NFKC, casefold, transliteration or confusable repair. All genuine context variability or qualifying/competing text is unsupported; only the three exact labels and mode tags count. The mode token's ASCII digits 23 or 12 are fixed technical metadata outside the clock numeric token; the digit uniformity restriction applies to the **hour and minute together**, not the literal tag or Hindi label.

Inputs must have exact Python type str (not numeric, array, Boolean or object), at most **160 Unicode codepoints** per side, checked before syntax; no truncation. Exact grammar permits the listed literals, ASCII spaces/colon, the terminal danda, exact numeric digit sets and the below limited ASCII meridiem forms only. Other characters, controls, Unicode directionality/zero-width characters, surrogate values, supplementary characters, punctuation, unlisted scripts or combining changes cannot be repaired; unsupported sides abstain. No general Unicode normalization or category-based acceptance of other digits. The literal context labels include their existing Devanagari characters and signs exactly as written here.

## Exact numeric token, two declared modes

The clock token consists of decimal digits drawn only from the two fixed sets:
- ASCII: 0123456789 (U+0030–U+0039)
- Devanagari: ०१२३४५६७८९ (U+0966–U+096F)

All digits of the hour and minute **on one side** must belong to exactly one of these sets. Digits on different sides may use different allowed scripts; do not repair mixed scripts within a side. No sign, thousands separator, fullwidth/Arabic/Urdu/Bengali/Tamil or other decimal script, mathematical/superscript/compatibility numeral, decimal dot, words or roman numerals. Convert only exact vetted token digits by their codepoint value (subtract base), not a general transliteration or normalization.

- **h23**: precisely two digits hour, ASCII colon, precisely two digits minute; 00–23 hours and 00–59 minutes. Leading zero is required for hours 00–09 and minutes 00–09. 24:00 and anything >23 or >59 abstain. No suffix or prefix meridiem in this mode; even an apparently matching marker is unsupported. The explicit literal h23 tag, not inferred hour value, disambiguates 10–12.
- **h12**: one or two digits for hour, ASCII colon, exactly two digits minute, one ASCII space and one of the **four exact strings** am, pm, AM, PM. Hour numeric value 1–12, minute 00–59. One-digit hours 1–9 or precisely one leading zero for 01–09 accepted, with 10–12 naturally two digits. No zero hour, no 13–23, no larger widths or multiple/other padding; mixed-case Am/aM/Pm/pM, dot abbreviations a.m./p.m., no space, two spaces, non-ASCII spacing, prefix AM/PM, duplicate/conflicting meridiem, lexical Hindi daypart (morning/night etc.), noon/midnight terms or missing meridiem abstain. Even if natural or localized wording is valid elsewhere, it is not an alias here.

No unspecified/missing/unknown tag or automatic fallback by token shape, parsed digit count or inferred hour. h11, h24, uppercase H23/H12, 24h/12h and bracket/punctuation variants are outside this exact grammar. No date/day offset, timezone, duration, seconds, fraction, approximation, negative/conditional/alternate statement, additional number or extra context including an event-time relationship outside these exact labels. Total input matches the whole grammar, not substrings.

Compute exact integer minute of day (no time zone, date or duration): h23 → 60×hour + minute; h12 → 60×((hour modulo 12) + (12 if pm/PM else 0)) + minute. Thus h12 12:00 am = 0, 12:00 pm = 720; h23 00:00 = 0 and 23:59 = 1439. Exact integer canonical range 0–1439; no overflow, carry, rounding or inference.

## Interface decision and trace

API: parse_field(value) returns a closed structured side trace. compare(reference, candidate, *, stipulated_minute) takes the two explicit tagged field strings and independently stipulated reference minute. The argument is mandatory and must have exact Python type int (Boolean, float, numeric string, null or out-of-range not valid). An invalid supplied stipulation produces ABSTAIN; missing keyword is an interface error, never a default. Parse both sides independently and preserve their traces even if comparison abstains. If reference unsupported, stipulation invalid, reference minute not equal to stipulated, candidate unsupported, or exact context ID differs, return ABSTAIN. Otherwise (same context and both supported with verified reference) equal integer minute of day → ACCEPT; different minute → REJECT. Different valid tags or different uniform scripts on two sides can compare, because they explicitly encode the same typed minute domain; context IDs are distinct and cannot be equated.

Emit decision/reason, valid stipulated minute or null, both side traces with supported flag, reason, context ID/mode/digit script (only if known from exact parse), minute_of_day integer or null, canonical_ascii_hhmm string or null, parsed hour/minute components and canonical meridiem (am/pm or null). Supported side values are retained **even when context differs or independently stipulated reference does not match**; overall ABSTAIN neither asserts equality nor difference of the asserted event. Unsupported side must expose no partial numeric or canonical value, no guessed hour or daypart, no raw input echo; all numeric fields and canonical string/meridiem are null. Exact reason signals may distinguish invalid type/length, fixed context or mode syntax, clock shape, unsupported digit set/mixed digit scripts, conflicting or missing meridiem, range, invalid stipulation, reference/stipulation mismatch, candidate unsupported and changed context. Reason labels are implementation-defined within this taxonomy; prospective evaluation labels are decision and each side's supported integer minute/null.

### Illustrative invented examples (not clinical, financial or real events)

- workshop [h23] १०:१५ and the same workshop [h12] 10:15 am, stipulated 615 → ACCEPT.
- reading [h23] १२:०० and the same reading [h12] 12:00 AM, stipulated 720 → REJECT (720 vs 0).
- workshop [h23] १०:१५ and exhibition [h23] १०:१५ → ABSTAIN even though both sides independently parse to 615.
- h12 tag with १०:१५ and no suffix, or 1०:15 am (mixed scripts), or h23 24:00 or missing tag, unknown daypart, different punctuation/context → unsupported side / ABSTAIN.
- A supplied stipulated minute different from the parsed reference causes ABSTAIN, never a false definitive comparison.

Every supported string is a machine-labelled invented written schedule field, not a natural spoken Hindi phrase. Do not infer broad language quality, whether heard speech included tags, actual human comprehension, relative calendar/event fidelity or time zone. The existing Cue Lab time/code and INR policies remain unchanged.


## Constructed regressions

The authored development controls and separately authored reviewer controls are visible constructed regression examples, not speech evidence, measured word/character accuracy, an independent sample of Hindi, or proof of real-world coverage. The reviewer was independent of the implementation when writing controls from the same policy; the fixtures are no longer hidden. Keep their label and side-value denominators separate, retain abstention and all disagreements, and do not change existing comparators or claim correctness outside the stipulated exact format. No provider calls, audio, human observations or transactions.
