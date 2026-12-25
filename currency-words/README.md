# Optional INR number-word lab

A separate offline extension of the [numeric INR comparator](../currency-lab/README.md). It asks whether a fully spelled, explicit Indian-rupee amount resolves to the same integer paise in one of three fixed affirmative written contexts. Exact lakh, crore, thousand and sub-thousand groups occupy disjoint place values; supported tens hyphens and bounded conjunctions do not change the value. Exact whole-rupee and paisa/paise agreement is required. The [precise policy](POLICY.md) cites RBI, Government of India and NCERT sources for currency units and Indian number scales. Its restricted English grammar is an invented research policy, not an official or comprehensive linguistic standard.

## Try it locally

From this directory on a trusted POSIX system with Python 3.10+ (standard library only):

~~~sh
python -B - <<'PY'
from inr_words import compare
from pprint import pprint

pprint(compare(
    "The booking fee is INR 42.01.",
    "The booking fee is forty-two Indian rupees and one paisa.",
    mode="numeric_reference_to_words",
))
PY
~~~

The two supported fields resolve to 4,201 integer paise in the same authored context: **ACCEPT**. A different supported value gives **REJECT**. Unsupported text or a changed context gives **ABSTAIN**, without a guessed partial amount. The word trace includes the whole number, paise and four Indian positional-group coefficients; the reference trace retains numeric notation, script and grouping if applicable.

| Explicit mode | Reference | Candidate |
|---|---|---|
| `words` | Supported spelled INR | Supported spelled INR |
| `numeric_reference_to_words` | Unchanged supported numeric INR | Supported spelled INR |

No mode is selected automatically. A numeric candidate is deliberately unsupported in both modes; use the separate numeric lab if comparing two numeric surfaces. The bridge loads and executes only the exact SHA-256-pinned bytes of the bundled numeric comparator (byte-identical to the separate lab). Its numeric digit scripts, separators and unit semantics remain unchanged; the word side has a stricter exact printable-ASCII, 160-codepoint grammar. No floating point, rounding, conversion, approximate amounts, mixed word/digit surface, unsupported currencies, qualifiers, signs or general sentence inference. Some ordinary meaningful expressions are intentionally unsupported. There are no API calls, credentials, arbitrary input-file loader, command-line sender or output-file writer. The only fixed-path read by the comparator is the verified numeric source when first using the bridge, within a trusted reviewed source tree. POSIX no-follow/nonblocking file checks and a pinned digest protect that narrow load, not arbitrary untrusted code or operating-system state.

## Reproduce the separate constructed checks

From the repository root:

~~~sh
python -B -m unittest discover -s currency-words -p 'test_*.py' -v
~~~

- **Development controls:** 130/130 decision labels, 260/260 exact side values/null labels, 30 Accept / 30 Reject / 70 Abstain. 60/130 decisive; zero observed incorrect decisive decisions under these labels.
- **Separately authored reviewer controls:** 72/72 decisions and 144/144 side values/null labels, 18 Accept / 18 Reject / 36 Abstain. 36/72 decisive; zero observed incorrect decisive decisions on this constructed set. Its labels were written from the policy independently of the implementation before the source and development output were locked; the reviewer knew the policy. Word/word accounts for 45 pairs and 18 decisive; numeric-reference/words accounts for 27 pairs and 18 decisive. The reviewer data is now a visible fixed regression set, **not a fresh blind holdout**.
- **Twelve unit-test methods:** include the full 0–999 final component under four format choices, all 0–99 minor values under two, every positive coefficient 1–99 across three scales with format/residual alternatives, seeded 3,000 composed amounts and paired format comparison, negative grammar and Unicode/unit/context limits, exact numeric-source verification and substituted-file refusal, and both constructed regressions. The local verifier reports test methods separately from authored pairs and arithmetic cases.

The source comparator's functional body and evaluator are unchanged from the reviewed implementation; its descriptive header and fixture metadata are adapted for this standalone release. The comparator performs only a narrow written-field comparison. The evaluator accepts explicitly supplied in-memory invented controls; it is not a general-purpose I/O or collection tool. The browser demo and six optional public API fixtures are unchanged.

The counts do **not** establish speech recognition or synthesis accuracy, real-world language coverage, financial correctness, model quality, human comprehension or transaction safety. Unsupported syntax is not evidence of wrong speech or amount. Do not pool the development and reviewer sets into a model score. See [QA.json](QA.json) for scoped local evidence.
