# Opt-in Indic decimal profile v2

The existing [literal digit token command](README.md) defaults to v1 (ASCII and Devanagari). It continues to return the same v1 results and bytes, including unresolved declarations for every other alphabet. This profile extends the set of **exact caller-declared positional digit alphabets**, not the field grammar, sentence understanding, language detection, or a provider's language coverage. It is useful when a reviewer already knows both complete corresponding literal tokens and their independently intended digit representations.

## Specify the profile and both alphabets

Use the full profile flag and value first, then the two independently required declarations. The reference is always the first LF-terminated stdin record; the candidate is the second. The order of the declaration flags is immaterial.

~~~sh
printf '%s\n' '0048' '௦௦௪௮' | python -I -S -B literal-digits/compare_tokens.py \
  --profile indic-decimal-v2 --reference-digits ascii --candidate-digits tamil
~~~

This **authored local** example accepts. With the same reference and declarations:

| Candidate token | Decision | Meaning |
|---|---|---|
| `௦௦௪௮` | Accept (0) | Four exact positional digits agree. |
| `௪௮` | Reject (10) | The identifier lost two leading zeroes. |
| `௦௦௮௪` | Reject (10) | Two positions differ. |
| `௦0௪௮` | Abstain (11) | Mixed Tamil and ASCII digits. |
| `0048` | Abstain (11) | Outside the declared candidate alphabet; no fallback. |

Reference and candidate can be any ordered pair from the finite profile, including the same alphabet or two different non-ASCII alphabets. For example, Gujarati and Bengali digits below are two invented, explicitly stipulated tokens. The command does not detect or choose their alphabets.

~~~sh
printf '%s\n' '૦૦૪૮' '০০৪৮' | python -I -S -B literal-digits/compare_tokens.py \
  --profile indic-decimal-v2 --reference-digits gujarati --candidate-digits bengali
~~~

## Exact reviewed profile

These ten fixed ordered alphabets are based on the [Unicode 17.0 decimal intervals](https://www.unicode.org/Public/17.0.0/ucd/extracted/DerivedNumericType.txt), the [Unicode 17.0 South and Central Asia chapter](https://www.unicode.org/versions/Unicode17.0.0/core-spec/chapter-12), and the [CLDR 49 numbering systems chart](https://www.unicode.org/cldr/charts/49/by_type/core_data.numbering_systems.html). The implementation uses the fixed characters below, not the current runtime's general decimal/numeric property.

| Exact declaration | Digits in 0–9 order | Code points | CLDR numbering-system ID (reference only) |
|---|---|---|---|
| ascii | `0123456789` | U+0030–0039 | latn |
| devanagari | `०१२३४५६७८९` | U+0966–096F | deva |
| bengali | `০১২৩৪৫৬৭৮৯` | U+09E6–09EF | beng |
| gurmukhi | `੦੧੨੩੪੫੬੭੮੯` | U+0A66–0A6F | guru |
| gujarati | `૦૧૨૩૪૫૬૭૮૯` | U+0AE6–0AEF | gujr |
| odia | `୦୧୨୩୪୫୬୭୮୯` | U+0B66–0B6F | orya |
| tamil | `௦௧௨௩௪௫௬௭௮௯` | U+0BE6–0BEF | tamldec |
| telugu | `౦౧౨౩౪౫౬౭౮౯` | U+0C66–0C6F | telu |
| kannada | `೦೧೨೩೪೫೬೭೮೯` | U+0CE6–0CEF | knda |
| malayalam | `൦൧൨൩൪൫൬൭൮൯` | U+0D66–0D6F | mlym |

Use only the exact first-column declaration. CLDR IDs, locale tags and language names are **not aliases**. Unicode's Oriya character name corresponds to the declaration odia. Devanagari is one digit representation, not separate Hindi and Marathi language validators.

The [CLDR numbering-system guide](https://cldr.unicode.org/translation/core-data/numbering-systems) distinguishes native, default and traditional numbering systems. Tamil, for example, has latn default, tamldec native and taml traditional. Neither a locale name nor a translation API's native/international numeral setting establishes the actual emitted alphabet. Sarvam's [public translation API](https://docs.sarvam.ai/api-reference/text/translate-text) provides an example of a configurable numeral representation, not a guarantee of how every language/output behaves. Choose both alphabets independently and only then compare the tokens. No CLDR or provider data is fetched at runtime.

Tamil digits U+0BE6–0BEF are distinct from visually confusable Tamil letters and traditional number symbols U+0BF0–0BF2; the latter are not permitted. Historical/fraction digits, other decimal scripts, fullwidth digits, superscripts and mixed alphabets are also excluded. No glyph-confusability correction or Unicode normalization is attempted.

## Interpretation and boundaries

The same bounded wire/semantic contract as v1 applies: two finite noninteractive UTF-8 lines terminated by LF, 1,024 raw bytes total, 1–32 positions each, no CR or trailing bytes. Empty or over-width tokens and characters outside the specifically declared alphabet abstain. A syntactically valid but unsupported declaration abstains; do not guess a fallback. For resolved tokens, compare exact sequence length before positions. The output preserves leading zeroes by never converting either token into an integer. It never echoes token values. Invalid invocation/framing/encoding/wire cap exits 2, local I/O failure exits 3; neither is an abstention.

Only v2 emits the `cue-lab-literal-digit-review/2` schema, with `profile: indic-decimal-v2` and recognized fixed declaration names in `declared_reference_digits` and `declared_candidate_digits` (null if unsupported).

For direct Python use of `compare_indic_decimal_v2(reference, candidate, reference_digits, candidate_digits)`, all four arguments must be exact built-in `str` objects. Non-string containers, values and string subclasses raise a fixed `TypeError` before lookup or comparison; ordinary unsupported declaration strings still abstain with null labels. This new v2 interface does not change the original v1 Python behavior or CLI. Use a trusted checkout and runtime: it is not a security sandbox for hostile in-process code.

The default invocation and `--help` retain the v1 response/usage. Explicit profile help is:

~~~sh
python -I -S -B literal-digits/compare_tokens.py --profile indic-decimal-v2 --help
~~~

If a translator changed the relation around the code, returned several possible codes, omitted it, used an unsupported shape, or the corresponding complete token is uncertain, stop rather than selecting a convenient substring. This tool cannot determine source authenticity, context or whether a translation was correct, audio intelligible, or a transaction authorized. An accepted token is not demonstrated support for any spoken/written language or provider API, and it is not a service-quality or hackathon score.

## Offline verification

~~~sh
python -I -S -B -m unittest discover -s literal-digits -p test_compare_profiles.py -q
~~~

The eight grouped v2 methods include exact 100-character alphabet inventory, all 10,000 single-position combinations across 100 ordered alphabet pairs, actual CLI examples, width/leading-zero, unsupported/visual-confusable/other-script, legacy v1, framing and local-I/O controls. These are constructed exact-code-point tests, not actual translations or speech results. The separate six original v1 methods remain unchanged and run independently in the release verifier.
