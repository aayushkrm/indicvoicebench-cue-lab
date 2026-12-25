# Civil date

**Distinct date order, exact Gregorian validity, explicit abstention.** This standalone offline Python module compares two invented written fields in the same fixed context. It does not parse arbitrary prose, spoken dates, date-times, relative dates or real scheduling instructions. Its explicit [YMD], [DMY] and [MDY] machine tags are stipulated metadata, not natural speech or official locale-standard notation. No mode is guessed.

## Try three decisions

From a trusted checkout, enter `civil-date/` and use Python standard library:

~~~sh
python -B - <<'PY'
from civil_date import compare

reference = "Workshop enrollment date [DMY]: 03/04/2027."
stipulated = [2027, 4, 3]  # independently known year, month, day
for candidate in [
    "Workshop enrollment date [MDY]: 04-03-2027.",
    "Workshop enrollment date [MDY]: 03/04/2027.",
    "Workshop enrollment date 03/04/2027.",
]:
    result = compare(reference, candidate, stipulated_date=stipulated)
    print(result["decision"], result["reason"], result["candidate"]["ymd"])
PY
~~~

Expected written decisions:

```text
ACCEPT equal_civil_date [2027, 4, 3]
REJECT different_civil_date [2027, 3, 4]
ABSTAIN candidate_unsupported None
```

The unchanged numerals in the second comparison describe a different date because the explicit order changed. Untagged notation is unresolved, even when a human might infer it. Gregorian year, month and day limits include the century leap-year rule; invalid dates never roll over. Each supported side retains an exact Y/M/D integer list and a convenience zero-padded ASCII date display. Uniform ASCII or Devanagari numeric tokens, permitted separators and fixed contexts are defined in the [exact policy](POLICY.md). Compare independently stipulated reference first; context or unsupported/malformed input abstains, never a definitive changed date. No calendar or timezone conversion. The browser and original batch v1 do not dispatch to this module. The separate [explicit opt-in batch v2](../field-batch/README-V2.md) can route civil-date fields with exact stipulated metadata.

## Reproduce the constructed checks

On POSIX using a trusted local checkout and Python 3.10+ syntax baseline:

~~~sh
python -B -m unittest -v test_civil_date
python -B evaluate_controls.py
~~~

The runner accepts no arguments, arbitrary path, credentials, network or external data. It only reads the two fixed adjacent fixture files under a trusted checkout, using bounded regular single-link/no-follow opens and exact size/digest checks. It refuses unverified bytes or unexpected fixture structure and prints separate concise matrix/trace summaries; the local import `evaluate_visible_controls("development")` or `evaluate_visible_controls("reviewer_visible_regression")` returns complete expected and observed traces. The comparator itself is a pure in-memory function with no file or network I/O. Root [offline release verification](../docs/RELEASE_VERIFICATION.md) additionally checks the curated source inventory, nested checksums and fixed test suite from a verified temporary copy. Local path protection is not an operating-system sandbox or authentication of an untrusted interpreter/checkout.

| Constructed cohort (separate) | Full comparison traces matched | Complete side traces matched | Accept / Reject / Abstain | Wrong decisive |
|---|---:|---:|---:|---:|
| Development | 136/136 | 272/272 | 24 / 24 / 88 | 0/48 decisive |
| Separately authored reviewer controls, now visible | 152/152 | 304/304 | 36 / 24 / 92 | 0/60 decisive |

These are deterministic written-policy controls, not a speech benchmark, real-world accuracy estimate or a fresh blind evaluation. The reviewer controls were fixed before implementation and are now published as regression examples. Complete traces include supported values or explicit nulls/reasons. No fixture labels were fitted to measured speech; no provider calls or human observations are represented. Separate arithmetic/format tests include all positive four-digit years' February 29 validity, selected end-of-month boundaries across a 400-year Gregorian cycle, exact order/separator/script combinations, refusal precedence and bounded fixture access. See [QA.json](QA.json) for separate counts. Gregorian arithmetic is compared against Python standard-library date validity in these constructed tests, not general historical/locale/calendar data.
