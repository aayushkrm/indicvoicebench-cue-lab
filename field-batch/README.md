# Optional mixed typed-field batch adapter

The standalone typed modules have distinct grammars. This small, local in-memory adapter lets a caller compare multiple explicitly typed written fields in one ordered batch, with the original reason traces intact. It does not infer a type, switch modes, process speech, or add a benchmark score.

This is the original four-route **version 1**. The separate [explicit opt-in version 2](README-V2.md) adds a typed civil-date route without changing v1 schemas or outputs.

From this directory on a trusted POSIX checkout, with Python standard library only:

~~~python
from pprint import pprint
from typed_batch import compare_batch

pprint(compare_batch({
    "schema": "cue-lab-typed-batch-input/1",
    "rows": [
        {
            "id": "fee-01",
            "route": "inr_numeric_to_words",
            "reference": "The booking fee is INR 42.01.",
            "candidate": "The booking fee is forty-two Indian rupees and one paisa.",
        },
        {
            "id": "schedule-01",
            "route": "hindi_tagged_clock",
            "reference": "कार्यशाला का आरंभ समय [h23]: १०:१५।",
            "candidate": "कार्यशाला का आरंभ समय [h12]: 10:15 am।",
            "stipulated_minute": 615,
        },
    ],
}))
~~~

The two invented examples return **ACCEPT**, with their respective exact 4,201 paise and minute-of-day 615 traces. A result contains `schema`, ordered `rows` (each with the same opaque ID, explicit route and full unchanged `comparison`), and `route_counts`. Counts are separate by route, with Accept/Reject/Abstain counts and zero for unused combinations. They are actual decisions in this supplied batch, **not** accuracy, quality, or a pooled metric.

## Explicit routes

| Route | Source |
|---|---|
| `inr_numeric` | [Numeric INR lab](../currency-lab/README.md) |
| `inr_words` | [INR word/word lab](../currency-words/README.md) |
| `inr_numeric_to_words` | [INR numeric-reference/words bridge](../currency-words/README.md) |
| `hindi_tagged_clock` | [Hindi machine-tagged clock lab](../hindi-clock/README.md) |

The route is mandatory. The tagged clock route alone requires an exact integer minute 0–1439. Its h23/h12 markers are stipulated technical metadata, not official Hindi notation or expected spoken words. Each comparator remains an intentionally narrow written-field contract. Different supported values reject; unsupported or unresolved text abstains under the unchanged comparator, never coerced into another route.

## Boundary and failures

See the [closed input/result policy](POLICY.md). Use 1–128 rows with unique opaque ASCII IDs, exact built-in strings, at most 2,048 code points per input string and 65,536 in the combined batch. No truncation: a string longer than a comparator's existing 160-codepoint limit but within the adapter's bound reaches that comparator and yields its original length-cap trace. Empty or unsupported strings can be valid adapter input. Bad envelope/row metadata, an unexpected field (including an expected label), duplicate ID, non-string input, invalid stipulated integer or an adapter limit violation rejects the entire batch before any comparator loads or runs. Failure raises a fixed-code `BatchError` (subclass of ValueError), not a partial response. Errors do not echo raw IDs/strings/paths. Successful traces contain parsed values by design; choose opaque IDs and handle the returned data appropriately.

Only needed fixed original source files are opened from the adapter's trusted checkout location captured at import, independent of later working-directory changes and SHA-256 pinned before compiling their verified bytes. The existing word module independently verifies its bundled numeric reference for its explicit bridge mode. The adapter does not add directories to the import search path or register loaded comparators in `sys.modules`; ordinary trusted standard-library imports apply. It is an in-memory function, with no CLI/JSON file loader, caller-supplied file path, file writer, key, API or browser dependency. The POSIX fixed-source checks assume a trusted interpreter/standard library, checkout/ancestors, operating system and nonconcurrently-mutated input. They are not a sandbox or arbitrary adversary defense. Retain the exact Python Unicode identity when interpreting reason traces; the numeric parser's existing runtime-category behavior is unchanged.

## Reproduce

From the repository root, run:

~~~sh
python -B -m unittest discover -s field-batch -p 'test_typed_batch.py' -v
~~~

Fifteen local regression methods check closed transport and failure semantics, explicit routing/no fallback, complete direct trace equality, counts/order/no input mutation, fixed-source substitution/link/FIFO/replacement refusal, needed-only loading and no partial output. Direct trace regression uses the 538 eligible rows of the 554 already-visible invented controls across the three existing labs. Sixteen are excluded from that transport replay (seven non-string inputs, nine invalid stipulations); those are outside this adapter's exact schema, not changed comparator results. This is a dispatch/trace-equivalence check against the same original local comparators, not a fresh holdout, linguistic sample, accuracy measure or speech evaluation. No actual model/human result, live service, or public browser change is claimed.
