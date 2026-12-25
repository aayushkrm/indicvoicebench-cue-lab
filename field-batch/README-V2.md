# Typed-field batch v2

**Explicit opt-in for all five written-field routes.** The original [batch v1](README.md) is unchanged: four routes, `/1` schemas and original outputs. Select `typed_batch_v2.compare_batch_v2` and `/2` explicitly when you want a civil-date row alongside the existing typed modules. The browser still runs its separate invented time/code examples only.

## Run five typed rows together

From a trusted POSIX checkout, in `field-batch/`, with Python standard library:

~~~python
from typed_batch_v2 import compare_batch_v2

report = compare_batch_v2({
    "schema": "cue-lab-typed-batch-input/2",
    "rows": [
        {"id": "price-01", "route": "inr_numeric",
         "reference": "The ticket price is ₹2,34,567.80.",
         "candidate": "The ticket price is INR 234567.8."},
        {"id": "fee-02", "route": "inr_words",
         "reference": "The booking fee is forty-two Indian rupees and one paisa.",
         "candidate": "The booking fee is forty-three Indian rupees and one paisa."},
        {"id": "fee-03", "route": "inr_numeric_to_words",
         "reference": "The booking fee is INR 42.01.",
         "candidate": "The booking fee is forty-two Indian rupees and one paisa."},
        {"id": "clock-04", "route": "hindi_tagged_clock",
         "reference": "कार्यशाला का आरंभ समय [h23]: १०:१५।",
         "candidate": "कार्यशाला का आरंभ समय [h12]: 10:15।",
         "stipulated_minute": 615},
        {"id": "date-05", "route": "civil_date",
         "reference": "Workshop enrollment date [DMY]: 03/04/2027.",
         "candidate": "Workshop enrollment date [MDY]: 03/04/2027.",
         "stipulated_date": [2027, 4, 3]},
    ],
})
for item in report["rows"]:
    print(item["id"], item["comparison"]["decision"])
~~~

Expected output:

```text
price-01 ACCEPT
fee-02 REJECT
fee-03 ACCEPT
clock-04 ABSTAIN
date-05 REJECT
```

The date row is a different valid day because the explicitly stipulated date order changed what identical numerals mean. The missing meridiem on the clock row is unresolved. INR field comparisons retain exact minor units. All rows are invented written records, not speech or model outputs.

## Contract

The result uses `cue-lab-typed-batch-result/2`, ordered original IDs and routes, and each selected comparator's complete unchanged trace. Five separate route-count maps have Accept/Reject/Abstain counts and zeros for absent routes. The four original routes retain their exact comparator behavior. The `civil_date` route uniquely requires a valid independently stipulated Gregorian `[year, month, day]` list of exact integers; the existing clock route alone takes an exact stipulated minute. These are independently supplied technical metadata, not inferred from text. Malformed metadata refuses the entire batch before any comparator source read; supported transport text that is outside a comparator's grammar yields the original trace (often Abstain). No guessing, coercion of field type, normalization, fallback, partial result or pooled accuracy score.

The adapter captures all validated rows immutably before source access, then gives each date call a fresh list. Both versions use only needed fixed SHA-256-pinned original source files from a trusted checkout, with bounded descriptor-relative identity checks before compilation and the existing numeric-to-word bridge precheck. Caller must trust the local interpreter/checkout/ancestors and not mutate inputs concurrently. No file paths, CLI, network, credentials or provider request are accepted as input. These are local software boundaries, not OS sandboxing or a production scheduling/payment service. See the [exact v2 policy](POLICY-V2.md), [civil date](../civil-date/README.md), [INR numeric](../currency-lab/README.md), [INR number words](../currency-words/README.md), and [Hindi tagged clock](../hindi-clock/README.md) for narrow grammar and limitations.

## Reproduce the separate tests

From the repository root:

~~~sh
python -B -m unittest discover -s field-batch -p 'test_typed_batch.py' -v
python -B -m unittest discover -s field-batch -p 'test_typed_batch_v2.py' -v
~~~

The first command retains the fifteen original v1 methods. The sixteen v2 methods check explicit version/schema refusal, complete direct-trace parity, metadata and immutable capture, source integrity and fail-closed behavior. Locally checked on Python 3.12 and 3.13. The root [release verifier](../docs/RELEASE_VERIFICATION.md) executes these scopes separately from a verified temporary source copy.

- Prior routes: 538 transport-eligible of 554 existing visible constructed rows matched the original direct full traces and v1 rows/counts. Seven non-string rows and nine invalid stipulations were transport-ineligible.
- Civil-date route: 239 transport-eligible of 288 visible constructed rows matched the exact original direct traces. Twelve non-string rows and 37 invalid date stipulations were transport-ineligible; these are deliberate schema boundaries, not changed standalone comparator labels.
- Separate direct checks exercise the metadata guard against standard-library Gregorian arithmetic across selected year and month boundaries, explicit five-route dispatch, exact resource caps and fixed-source refusal. No real-data, provider, browser or human evaluation is represented.

These are constructed dispatch/trace-equivalence checks, not new blind data, population accuracy, language coverage, model quality or speech comprehension.
