# Explicit singleton-word readback · written only

A spoken identifier may be written as digits or separate digit words. Sarvam's [Saaras output-mode guide](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/how-to/select-output-mode) illustrates normalized digit output versus verbatim written words. The existing [literal digit comparer](README-PROFILE-V2.md) deliberately checks **glyphs**, not word forms. This separate, explicitly opted-in local helper compares a manually selected complete written readback using a small Hindi/English singleton vocabulary, including Hindi and English words **within the same field**.

## Try it locally

From a trusted verified checkout, Python standard library only. Use two LF-terminated UTF-8 lines: the independently stipulated complete glyph identifier first, followed by its independently selected complete written word sequence.

~~~sh
printf '%s\n' '0048' 'zero शून्य चार eight' | \
  python -I -S -B literal-digits/compare_word_readback.py \
    --reference-digits ascii --candidate-words hi-en-singletons-v1
~~~

This invented example derives four positions and the unchanged original v2 token-only report is `accept / same-digit-sequence`. **The outer command still returns 11, review required.** It does not interpret the surrounding sentence, infer a field, or establish what someone spoke or heard.

| Written word sequence against stipulated `0048` | Derived positions | Nested written token result |
|---|---:|---|
| `zero शून्य चार eight` | 4 | Accept: same sequence |
| `शून्य चार eight` | 3 | Reject: different length |
| `zero शून्य eight चार` | 4 | Reject: different digits |
| `zero शून्य four नौ` | 4 | Reject: different digits |
| `zero शून्य 4 eight` | — | Derivation abstains; no nested comparison |
| `double zero four eight` | — | Derivation abstains; no nested comparison |

No field value is echoed by the report. It gives the declared profiles, derivation status/reason and position count if valid, the exact original nested v2 report or null, and explicit mandatory context review. Count and review metadata can still be sensitive; do not treat low-entropy identifier hashes as confidentiality. This helper emits neither an original/derived code nor a token digest.

## Exact fixed vocabulary

One explicit candidate declaration, `hi-en-singletons-v1`, permits the following exact words in any positional combination, independent of script and without language inference. No provider word list, code or data is imported at runtime. These are independently authored factual single-digit meanings; corroboration includes the [Delhi SCERT math picture dictionary, p13](https://scert.delhi.gov.in/sites/default/files/SCERT/publication%202023-24/math_picture_dictionary.pdf#page=19), [Unicode CLDR49 Hindi cardinal forms](https://github.com/unicode-org/cldr/blob/release-49/common/rbnf/hi.xml), and IIT Bombay CFILT Hindi Shabdamitra entries for [five](https://www.cfilt.iitb.ac.in/hindishabdamitra/expert/%E0%A4%AA%E0%A4%BE%E0%A4%81%E0%A4%9A) and [six](https://www.cfilt.iitb.ac.in/hindishabdamitra/proficient/%E0%A4%9B%E0%A4%B9). These establish ordinary written lexical meanings and spelling variants, not native listening review or recognition accuracy.

| Position | English | Hindi |
|---:|---|---|
| 0 | zero | शून्य |
| 1 | one | एक |
| 2 | two | दो |
| 3 | three | तीन |
| 4 | four | चार |
| 5 | five | पाँच / पांच |
| 6 | six | छह / छः |
| 7 | seven | सात |
| 8 | eight | आठ |
| 9 | nine | नौ |

Only the two additionally listed exact spellings are permitted. Separate 1–32 tokens by exactly one ASCII space; no leading/trailing/doubled space, case-folding, trimming, Unicode normalization, Roman Hindi, grouped numbers, shorthand, glyph/word mixtures, fillers, extra punctuation or arbitrary transcript. Explicit repeated singleton tokens preserve their positions; “double zero” is not two tokens in the accepted vocabulary. Pure or mixed exact listed Hindi/English words are allowed, not arbitrary languages. No extraction, guessing, choosing the matching occurrence or fallback to another parser.

For a valid selected declaration and framed input, refusal precedence is empty candidate, invalid ASCII spacing, over 32 words, then unsupported word. Unsupported separators, controls or normalization variants fail exact membership (CR/LF/surrogates fail framing/encoding). A fully derived candidate maps each word to one transient ASCII position and invokes the exact reviewed original v2 comparer once, with the caller's independent reference alphabet. Original v2 reference-token abstentions, width and digit checks remain unchanged; a failed derivation never loads the comparer. A local dependency error is not an abstention.

## CLI and local verification

`--reference-digits` must be exactly one of the ten [existing v2 names](README-PROFILE-V2.md#exact-reviewed-profile); `--candidate-words` must be exactly `hi-en-singletons-v1`. Both declarations occur once (either pair order). This separate adapter refuses unknown declarations at invocation; existing v1/v2 entry points are unchanged. Strict finite noninteractive stdin, exactly two LF-terminated UTF-8 lines, total 1,024 bytes including terminators, no CR or trailing data. The direct Python `compare_word_readback(reference, candidate, reference_digits, candidate_words)` requires four ordinary built-in strings; bad types raise fixed TypeError and invalid declarations/framing/encoding/cap raise fixed ValueError.

- 11: complete valid review report, even when the nested v2 token result accepts/rejects/abstains.
- 2: invalid invocation, wire framing, encoding, cap or interactive stdin, no report.
- 3: local input/output or fixed-source integrity error, no valid report. A failed write may leave partial stdout; discard it. No retry.
- 0: exact `--help` only.

The exact existing [v2 comparer](compare_tokens.py) is loaded from pinned fixed reviewed sibling bytes only when all words are valid. The local code assumes a trusted POSIX checkout and interpreter, not a sandbox against hostile same-user or in-process modification.

From the trusted source root:

~~~sh
python -I -S -B tools/verify_release.py
# Or this focused local test:
python -S -B -E -m unittest discover -s literal-digits -p test_compare_word_readback.py -q
~~~

Seven local methods check 76 frozen constructed written cases (47 fully derived, 29 with no derivation), including all 22 exact singleton words, genuinely mixed sequences, all ten reference alphabets, leading/all-zero and width/order/position contrasts, exact original v2 reports, actual CLI, refusal and local source/I/O boundaries. These are constructed written software checks, not an ITN system, empirical speech benchmark, language coverage claim, provider test, human observation, or authority to act. No recording, provider call or model-generated transcript is used.
