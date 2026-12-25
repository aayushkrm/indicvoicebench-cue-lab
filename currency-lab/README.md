# Optional INR written-field lab

An offline, deliberately narrow companion to Cue Lab. Compare two written Indian-rupee amounts in the same fixed affirmative example context. The comparator recognizes explicit INR/₹ or the phrase “Indian rupee(s)”, exact Indian or Western comma grouping, one/two fractional digits, optional explicit rupee-and-paise components, and uniform ASCII or Devanagari digits. Amounts become exact integer paise without rounding. Compare equal values → Accept, different supported values → Reject, unsupported notation or context → Abstain.

The [precise policy](POLICY.md) cites the RBI, Government of India and Unicode/CLDR sources for the decimal currency and selected formatting conventions. This is a research illustration with three invented English sentence templates, **not a comprehensive CLDR parser**, general-language or multilingual sentence validator, speech evaluator, financial advice, exchange-rate calculator or payment tool. Bare “Rs.”, ambiguous currencies, negative/approximate amounts, malformed grouping, words/scales, mixed scripts, modality and changed context abstain. The public browser demo is unchanged.

## Try a local comparison

From this directory, Python standard library only:

~~~sh
python - <<'PY'
from inr_comparator import compare
from pprint import pprint
pprint(compare(
    "The ticket price is ₹2,34,567.80.",
    "The ticket price is INR 234567.8.",
))
PY
~~~

Both phrases describe the same supported integer minor-unit amount in the same invented context. The trace exposes the parsed notation, digit script, grouping, minor-unit value and the decision reason. The module neither reads nor writes a file or makes network requests. The optional evaluator is a local POSIX command-line helper. Choose one regular synthetic-control JSON dataset (up to 1 MB), with an exact supplied SHA-256, and a new .json report in an existing owner-controlled, writable/searchable directory that is not group- or world-writable. Directory-indicating path syntax, direct symlink/special-file inputs, and observed identity changes are refused. The completed report is written to a mode-0600 temporary file and exclusively linked at the new name; existing targets are never overwritten. No directory creation, network, credentials, model response or human data are needed. This local boundary is not a defense against arbitrary same-UID filesystem manipulation; if a directory changes permissions or a cleanup failure is reported, inspect your selected directory for a temporary file.

## Reproduce the constructed checks

From the repository root (the evaluator commands require local POSIX no-follow, directory-descriptor and hard-link support):

~~~sh
python -m unittest discover -s currency-lab -p 'test_*.py' -v
review_dir=$(mktemp -d /tmp/cuelab-inr.XXXXXX) && \
  python currency-lab/evaluate_controls.py --dataset currency-lab/development-controls.json --expected-sha256 79a47471b4b7087c502cd6e466da32ec45daf13655116c3645ff64b911d47133 --out "$review_dir/inr-development-review.json" && \
  python currency-lab/evaluate_controls.py --dataset currency-lab/reviewer-controls.json --expected-sha256 0f26179f7f8d6781ff073da525d45e8db047f6325e843de845eb069895da765a --out "$review_dir/inr-reviewer-review.json"
~~~

Run release verification on the clean checkout before generating reports. The commands keep both new report files in a fresh owner-controlled directory outside the checkout, so they do not add unlisted files to the verified source. Use a new report filename for each invocation. The data and tests use invented strings only; their expectations are policy labels, not real-world observations.

- **Authored development controls:** 100/100 label matches, 22 Accept, 22 Reject, 56 Abstain. These examples were known when implementing the policy. 44 decisive/100; no observed false decisive on this designed set.
- **Separately authored reviewer controls:** 60/60 label matches in a policy-controlled review, with 16 Accept, 16 Reject, 28 Abstain and zero observed false decisive. Reviewer fixtures were authored before implementation, and the implementer did not receive them until the implementation and development output were locked. The reviewer knew the policy: this is not independent linguistic or population validation. Reviewer annotations on 93 supported sides matched the expected integer minor-unit values; 27 null annotations matched unsupported sides. Now included as visible, fixed regression fixtures with neutral row IDs, **not a new blind holdout**.
- **Constructed arithmetic checks:** 60,654 generated arithmetic and format assertions, including a complete grid of minor-unit values 0–9,999. The 54 unit-test methods include the 31 policy/reviewer methods and 23 local file-boundary regressions.

Do not pool these denominators or interpret them as model accuracy, human comprehension, natural-language coverage, safety certification, or actual financial correctness. No speech, audio or model output is evaluated here. The parser only checks whether a narrowly recognized written numeric field is equal. It deliberately abstains outside its grammar, including some valid ordinary expressions.

### Source provenance

The comparator's functional body is unchanged from the pre-review implementation; only its module description is adapted for this standalone example. The evaluator preserves its exact decision/aggregation function; the local CLI I/O adapter is separately hardened (raw path validation, bounded no-follow regular-file read, file identity checks and exclusive publication of a complete report). Both visible regression reports reproduce the same bytes as before this I/O hardening. No decision logic or labels changed. The development and reviewer fixtures preserve their invented input strings, labels and ordering with neutral metadata and reviewer row identifiers. The original test methods are unchanged except for the newly packaged development-file digest; the independent reviewer replay is an additional regression test. See [QA.json](QA.json) for scoped reproducibility counts. Its README digest records the earlier documented replay; the current root and nested manifests pin this updated README. Only the report-output guidance changed, not the evaluator, fixtures, report-byte digests or historical QA receipt.
