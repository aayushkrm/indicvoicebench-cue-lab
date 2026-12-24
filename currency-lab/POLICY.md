# Scoped INR written-field policy v1
The policy preceded the comparator implementation and independently authored reviewer controls. All examples are invented synthetic strings; no actual provider output, financial transaction, speech or model result. This is a deliberately restricted typed field comparator, not a comprehensive lexical/linguistic normalizer, CLDR implementation, legal interpretation, general entailment classifier, currency conversion or financial advice.

## Primary sources motivating — not defining — this custom scope
- Reserve Bank of India, [Indian Currency FAQ](https://www.rbi.org.in/scripts/FAQView.aspx?Id=136), updated April 15 2025, Q1: the Indian rupee (INR), symbol ₹, 100 paise in a rupee.
- Government of India, [Coinage Act 2011, section 7](https://upload.indiacode.nic.in/showfile?actid=AC_CEN_2_11_00052_201111_1517807327275&filename=201111.pdf&type=actfile), decimal division into 100 units. No claim about valid circulating denominations or payment rounding.
- Unicode, [UTS #35 Part 3, Numbers](https://unicode.org/reports/tr35/tr35-numbers.html), primary and secondary grouping intervals; [official CLDR project's en-IN JSON data](https://github.com/unicode-org/cldr-json/blob/main/cldr-json/cldr-numbers-full/main/en-IN/numbers.json), ASCII digits, period decimal, comma grouping, standard Indian grouped decimal and currency formats, and other currency pattern variants. This policy accepts exact Indian and Western grouping syntaxes as explicit documented formatting alternatives, not every locale format or every CLDR parser behavior.
- Unicode, [Digit Terminology](https://www.unicode.org/terminology/digits.html), ASCII digits and U+0966–U+096F Devanagari decimal digits.

## Exact grammar (not a claim of general language validity)
Only strings, at most 160 Unicode code points each, no Unicode general-category C (control, format, surrogate, private-use or unassigned) characters. No trim, case fold, NFKC, punctuation repair, digit guessing, or arbitrary Unicode normalization. The only accepted digit mapping is uniform ASCII U+0030–0039 or uniform Devanagari U+0966–096F across the entire amount on one side, including fractional and paise component digits. Map those ten Devanagari digits exactly to ASCII. Other digit systems and mixtures abstain. Two sides may use different supported digit systems. All other accepted characters are explicitly in the grammar.
Each side must match the entirety of exactly one template (ASCII spaces in surrounding context, comma/period literal, case sensitive):
1. `The ticket price is {A}.`
2. `The deposit amount is {A}.`
3. `The booking fee is {A}.`

Within the amount A only, a separator S is exactly one of U+0020 (space), U+00A0 (NBSP), U+202F (narrow NBSP); each occurrence may independently be any of those three. No other whitespace or repeated separator. After explicit digit mapping:
- I = ungrouped integer `0|[1-9][0-9]{0,8}`; or exact Western `[1-9][0-9]{0,2}(,[0-9]{3})+`; or exact Indian `[1-9][0-9]?(,[0-9]{2})*,[0-9]{3}`. For either grouped notation remove commas only after entire syntax matches; max nine integer digits total. No leading zero except single zero. One comma group may match both grouping expressions; its value is the same.
- N = I alone, or I + literal period + one or two digits. Fraction absent means zero minor units; a single fractional digit is tens of paise (right-pad with 0); two digits are exact paise. No decimal rounding, no implicit leading zero, no fractional grouping, no third digit.
- P = one or two digits representing 0–99 paise (explicit minor component only; leading zero allowed, not carried to another rupee). No signs, grouping, decimal fraction or scaling.
A is exactly one of:
1. ₹ + optional one S + N (currency symbol prefix only)
2. INR + S + N (uppercase literal currency code)
3. N + S + INR
4. N + S + `Indian rupee` or `Indian rupees`
5. I + S + `Indian rupee` or `Indian rupees` + S + `and` + S + P + S + `paisa` or `paise`
No grammar-based plurality inference: the finite spellings are accepted even if number agreement would be unusual. Two-component forms require integral rupees in the I position; fractions plus an additional paise component are unsupported.
Represent every supported amount in exact nonnegative integer paise, 100×I+minor, up to 99,999,999,999 minor units; no floats, no rates, no conversion to other currency, no overflow/truncation/rounding. Zero is a supported exact amount, not missing.

## Decision rules
- Both sides supported and same exact template: ACCEPT if equal integer minor units, REJECT if different.
- Otherwise ABSTAIN, including missing/wrong/different currency, ambiguous 'Rs.' or bare rupee(s), paise-only, currency duplicate, unknown/different templates, negation/modality/approximation/ranges/extras, amount words/lakh/crore/scientific notation, malformed grouping or decimal, sign/negative/accounting notation, leading zero in rupee integer, unsupported scripts, control chars, overly long or nonstring field. An unsupported candidate is not a proof of incorrectness, nor an unsupported reference a usable proposition.
- No attempt to infer general sentence meaning, repair unsafe inputs, compare within arbitrary contexts, or declare unseen financial/linguistic validity. This is equality of a syntactically recognized written field only.

Emit exact decisions and structured reason trace (supported status, context ID, notation, canonical minor units, script or unsupported reason), not confidence or human-quality labels. Treat raw input only as local text. A selected class expectation is a development-policy label, not an empirical annotation. Record coverage/decisive and false-decisive outcomes separately, each corpus alone. Development and separately authored reviewer controls are provided for reproducible offline regression; do not combine their counts or infer performance beyond their constructed policy scope.
