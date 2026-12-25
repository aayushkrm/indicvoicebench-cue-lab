# Did the written code survive a digit-script change?

A literal identifier is a sequence, not a quantity. `0048` and `००४८` use different digit shapes but can represent the same four positions under explicitly declared alphabets. `४८` has only two positions; treating the two strings as numbers would hide that loss.

The command below uses the unchanged default v1 profile (ASCII and Devanagari). For an explicit ten-alphabet profile, see [Indic decimal v2](README-PROFILE-V2.md); it is opt-in and does not change v1 results or unresolved declarations.

This offline Python command checks **two already-selected tokens**. It has no model, service, locale guesser or sentence extractor. Use it when testing an application that intentionally represents digits in a different script. For example, Sarvam’s [translation API](https://docs.sarvam.ai/api-reference/text/translate-text) has an explicit `numerals_format` choice. The API’s `native` setting does not by itself specify Devanagari: choose this check only when you independently know the exact intended alphabet and the identity of the field. No API is called here.

## Run it

From the trusted repository root, use a UTF-8 terminal and Python 3.10+:

```sh
printf '%s\n' '0048' '००४८' | python -I -S -B literal-digits/compare_tokens.py \
  --reference-digits ascii --candidate-digits devanagari
```

This invented example exits **0** and reports `accept` / `same-digit-sequence`. With the same reference and declarations:

| Candidate token | Decision | Why |
|---|---|---|
| `००४८` | Accept (0) | Four positions agree. |
| `४८` | Reject (10) | Leading zeroes were lost. |
| `००८४` | Reject (10) | The last two digits are transposed. |
| `०0४८` | Abstain (11) | Mixed alphabets; the second sign is ASCII zero. |
| `0048` | Abstain (11) | It is not in the declared candidate alphabet. No fallback. |

Use two **independently selected, complete** token values, not whole utterances or bare text scraped by searching for the first number. Use an invented identifier in shell examples; keep real material out of command history. The tokens go on stdin, not in this program’s arguments. For private local use, redirect a prepared single input file containing the two records. Verify upstream production succeeded first: this command cannot determine where records came from.

## What the result means

Each side independently declares `ascii` ([U+0030–0039](https://www.unicode.org/Public/18.0.0/charts/nameslist/0000/)) or `devanagari` ([U+0966–096F](https://www.unicode.org/Public/18.0.0/charts/nameslist/0900/)). The first stdin line is the reference and the second is the candidate, even if the two flags are reversed. Both must resolve to 1–32 positions in their own alphabet. Compare equal-length sequences position by position without integer conversion. No trimming, thousands separators, number words, Unicode normalization, arbitrary decimal-digit classes, transliteration, language detection or context rewrite. Each flag occurs once, with a syntactically valid lowercase ASCII name of up to 32 characters (`[a-z][a-z0-9-]*`). An unsupported such declaration yields an unresolved side rather than a guessed mapping.

Exact input: finite noninteractive stdin; two UTF-8 records each terminated by LF, no CR or trailing bytes. Empty records are legal framing but unresolved. Total limit 1,024 bytes including terminators; at most 1,025 read to check the limit. Within it, an unsupported declaration takes precedence over empty token, over-width (>32 Unicode scalar values), then character outside the declared alphabet. The `cue-lab-literal-digit-review/1` JSON response reports `state`, `reason`, `reference_status` and `candidate_status`; it does not echo either token or alphabet label. With two resolved sides, width mismatch takes precedence over digit mismatch. A framing, encoding, invocation or wire-limit refusal exits 2. I/O failure exits 3; discard any partial stdout. These operational exits are **not** abstentions. `--help` alone prints usage without reading input. Use a finite trusted producer: the read bound is not a wall-clock deadline.

An accepted token does **not** establish that the translator chose the right code, the surrounding sentence is correct, the source was authentic, the text matched any audio, or an account or action is authorized. It does not claim support for a language, a complete translated script, or a provider’s output. This tool is separate from the ASCII time/code browser and the INR, date, and clock grammars. Its fixed policy is tested on constructed inputs, not speech, model outputs or an independently sampled linguistic corpus.

```sh
python -I -S -B -m unittest discover -s literal-digits -p test_compare_tokens.py -q
```
