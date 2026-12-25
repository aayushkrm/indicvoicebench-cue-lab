# Opt-in literal span proposal for a complete written line

When a caller has an independently stipulated literal identifier and a declared digit alphabet but only has an entire candidate line, this optional local tool can propose **one exact decimal run** for manual review. It does not choose whichever occurrence matches the reference. It is separate from the [original token-only v1](README.md) and [explicit Indic decimal v2](README-PROFILE-V2.md) interfaces; neither changes.

From the repository root with a trusted Python and exact reviewed checkout, use two UTF-8 lines terminated by LF: independent reference token first, complete candidate line second. Explicitly specify each alphabet. This invented example proposes `००१७` (four positions, including both leading zeros):

~~~sh
printf '%s\n' '0017' 'कोड ००१७ है।' | python -I -S -B literal-digits/select_span.py \
  --reference-digits ascii --candidate-digits devanagari
~~~

The report has `selection_status: selected` and nested v2 `token_comparison.state: accept`. The exact selected token's code-point range is `[4,8)` and UTF-8 byte range `[10,22)` in the candidate line (zero-based half-open). The exit is **11, review required**, not success of sentence meaning or permission to act. A candidate `कोड १७ है।` can yield a distinct selected token and nested `reject: different-length`; a line with two codes, even identical, cannot select either. All three commands require review.

| Complete candidate, reference `0017` | Structural result | Nested literal comparison |
|---|---|---|
| `The code is 0017.` (ASCII declared) | selected | same digit sequence |
| `The code is 17.` (ASCII declared) | selected | different length |
| `Code 0018 or 0017.` | abstain: multiple runs | none |
| `Code 00,17.` | abstain: multiple runs | none |
| `Code A0017.` | abstain: unsupported context shape | none |
| `Code: 0017.` | abstain: unsupported context shape | none |
| `Do not use code 0017.` (ASCII declared) | selected | same digit sequence; **context not evaluated** |

**A selected span is just a candidate for review.** It may occur in negated, qualified, unrelated or contradictory language, or beside unresolved number words. The helper does not know which field someone intended, infer a language, or establish translation adequacy, acoustic correctness, source authenticity, or downstream permission. For any operational use, independently confirm the meaning of the complete corresponding field and preserve the original written surface and uncertainty. Never treat a matching nested token as an approved sentence, replace the original, or choose the declared alphabet/token after seeing the expected match. No external data or provider request is made.

## Exact narrow grammar

- Both declared alphabets are the exact ten names in the [v2 profile](README-PROFILE-V2.md), no default or aliases. A syntactically valid unknown candidate declaration abstains; an unsupported reference remains a v2 nested abstention if a span is structurally selected.
- Count every maximal contiguous Unicode **17.0 Decimal_Number (Nd)** run anywhere in the entire supplied candidate text, before considering the declared target alphabet. Exactly one run of 1–32 positions must exist and every digit must belong to that single declared alphabet. Never truncate, strip zeros, transliterate, or normalize. More than one run (even if equal), unsupported/mixed script, missing digits, or width over 32 abstains. Grouped codes, decimal numbers and times with separated numeric components cannot select a convenient substring.
- The complete line must be nonempty words separated by one or more ASCII spaces, with no leading or trailing spaces. One word consists of exactly the full run. Each other word begins with a fixed letter then contains only fixed letters or marks. The only allowed terminal punctuation is one ASCII period or U+0964 danda as the final character, with at least one separate context word. `0017.` alone abstains, while `The code is 0017.` is the explicitly permitted terminal sentence-stop convention: this is not a determination that a point represents sentence punctuation rather than numeric meaning. Bare `0017` is eligible. All other punctuation, separator/symbol signs, adjacent alphanumerics or combining marks at the digit run, tabs, non-ASCII spaces, format/control/default-ignorable characters and non-decimal numeric symbols cause structural abstention. Legitimate written contexts outside this grammar, including some Indic joiner uses, are unsupported, not evaluated as wrong. Number words are not interpreted.
- The static 770 Decimal_Number codepoints are based on [Unicode 17.0 DerivedNumericType](https://www.unicode.org/Public/17.0.0/ucd/extracted/DerivedNumericType.txt). Context words are pinned ASCII letters plus [Unicode 17.0 General_Category](https://www.unicode.org/Public/17.0.0/ucd/extracted/DerivedGeneralCategory.txt) L/M in U+0900–U+0D7F (nine consecutive Indic blocks), excluding numeric and [Default_Ignorable_Code_Point](https://www.unicode.org/Public/17.0.0/ucd/DerivedCoreProperties.txt). The frozen tables contain 565 letter and 203 mark codepoints, checked against Unicode17 local Node property data and exact merged interval fingerprints. The digits and context sets are exact code-point sets, not whole-block membership, script identification, glyph inspection, or permission to accept other alphabets. Python runtime Unicode properties are not used; the fixed policy can include assigned Unicode17 characters that the runtime's older UCD does not recognize. Newer unlisted characters do not expand it.

The two records must occupy at most 16,384 UTF-8 bytes including both final LFs, without CR, malformed UTF-8, surrogate scalar values or extra records. No truncation. For direct use, `select_span(reference, candidate, reference_digits, candidate_digits)` requires four exact built-in strings; bad types raise a fixed `TypeError`, malformed declaration/framing/scalar/bound a fixed `ValueError`. Other valid unsupported surfaces abstain. A selected run invokes the unchanged v2 comparator from reviewed fixed sibling bytes once; absence or mismatch of that local source causes a fixed local integrity refusal. The direct/CLI contracts assume a trusted checkout and runtime, not a hostile in-process sandbox.

## Report and exit interpretation

`cue-lab-literal-span-review/1` returns `scope: selected-literal-token-only`, `selection_status` (`selected` or `abstain`), fixed reason, `context_not_evaluated: true`, `review_required: true`, a known candidate declaration or null, and exact UTF-8 candidate line SHA-256 (excluding its LF). A selection additionally provides `selected_span` with zero-based half-open code-point offsets (Unicode scalars, not graphemes or UTF-16), UTF-8 byte offsets, the exact raw token and its SHA-256, plus the independent unmodified v2 `token_comparison` report. An abstention has both fields null; it does not call the comparator or substitute a guessed token. No top-level accept/reject state, raw full candidate or reference token is echoed. Hashes associate bytes only; they are not authentication, secrecy or source/translation provenance. **The selected identifier itself and hashes may be sensitive**: use invented or specifically authorized local text, keep reports private, and never publish personal codes/receipts.

| Exit | Meaning |
|---:|---|
| 11 | Every valid report, selected or abstain, requires independent review. Inspect nested token-only A/R/U separately. |
| 2 | Invalid invocation, noninteractive framing, encoding or byte cap; no report. |
| 3 | Local I/O or pinned-source integrity refusal; no valid report (partial stdout is possible if writing fails). |
| 0 | Exact `--help` only, not a data review. |

Use the existing explicit token-only v2 CLI for its unchanged token equality decisions and exits 0/10/11, not to infer sentence meaning. Neither command can replace independent source/context review.

## Offline verification

~~~sh
python -I -S -B -m unittest discover -s literal-digits -p test_select_span.py -q
~~~

Seven method groups execute 96 independently authored fixed reports (43 selections, 53 structural abstentions), exact nested original v2 parity and byte offsets, Unicode17 table boundaries, direct argument/loader refusal, actual CLI, and controlled local I/O checks. These are constructed written controls, not actual translations, speech, comprehension, model quality or language coverage. The older v1/v2 suites remain independent and unchanged.

## Unicode data notice

The frozen code-point table is derived from the above Unicode data, which is distributed under [Unicode License v3](https://www.unicode.org/license.txt). The required associated copyright and permission notice follows.

```
UNICODE LICENSE V3

COPYRIGHT AND PERMISSION NOTICE

Copyright © 1991-2026 Unicode, Inc.

NOTICE TO USER: Carefully read the following legal agreement. BY
DOWNLOADING, INSTALLING, COPYING OR OTHERWISE USING DATA FILES, AND/OR
SOFTWARE, YOU UNEQUIVOCALLY ACCEPT, AND AGREE TO BE BOUND BY, ALL OF THE
TERMS AND CONDITIONS OF THIS AGREEMENT. IF YOU DO NOT AGREE, DO NOT
DOWNLOAD, INSTALL, COPY, DISTRIBUTE OR USE THE DATA FILES OR SOFTWARE.
Permission is hereby granted, free of charge, to any person obtaining a
copy of data files and any associated documentation (the "Data Files") or
software and any associated documentation (the "Software") to deal in the
Data Files or Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, and/or sell
copies of the Data Files or Software, and to permit persons to whom the
Data Files or Software are furnished to do so, provided that either (a)
this copyright and permission notice appear with all copies of the Data
Files or Software, or (b) this copyright and permission notice appear in
associated Documentation.
THE DATA FILES AND SOFTWARE ARE PROVIDED "AS IS", WITHOUT WARRANTY OF ANY
KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT OF
THIRD PARTY RIGHTS.
IN NO EVENT SHALL THE COPYRIGHT HOLDER OR HOLDERS INCLUDED IN THIS NOTICE
BE LIABLE FOR ANY CLAIM, OR ANY SPECIAL INDIRECT OR CONSEQUENTIAL DAMAGES,
OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS,
WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION,
ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THE DATA
FILES OR SOFTWARE.
Except as contained in this notice, the name of a copyright holder shall
not be used in advertising or otherwise to promote the sale, use or other
dealings in these Data Files or Software without prior written
authorization of the copyright holder.
```
