# Typed script-change gate /1

**Review a proposed script change against the same explicit intended written field.** Use this local tool before optional synthesis, or to compare separately supplied written recognition outputs; it does not synthesize, transcribe, infer fields, rewrite scripts or promise a better spoken result. It surfaces lost acceptance, newly rejected and newly unresolved fields while retaining all prior unsafe proposal states. Only the five existing offline Python v2 routes are supported; the browser's six time/code scenarios and public CLI tools remain separate.

## Try three invented changes locally

From the trusted POSIX checkout in `field-batch/`, Python standard library only:

~~~sh
python -B - <<'PY'
from script_change_gate import compare_script_change_gate

review = compare_script_change_gate({
    "schema": "cue-lab-script-change-gate-input/1",
    "rows": [
        {"id": "fee", "route": "inr_numeric_to_words",
         "reference": "The booking fee is INR 73.04.",
         "baseline": "The booking fee is seventy-three Indian rupees and four paise.",
         "proposed": "The booking fee is seventy-three Indian rupees and five paise."},
        {"id": "clock", "route": "hindi_tagged_clock",
         "reference": "कार्यशाला का आरंभ समय [h23]: १८:३७।",
         "baseline": "कार्यशाला का आरंभ समय [h12]: 6:37 pm।",
         "proposed": "कार्यशाला का आरंभ समय [h12]: 6:37।",
         "stipulated_minute": 1117},
        {"id": "date", "route": "civil_date",
         "reference": "Workshop enrollment date [DMY]: 19/05/2031.",
         "baseline": "Workshop enrollment date [DMY]: 19/05/2031.",
         "proposed": "Workshop enrollment date [YMD]: 2031-05-19.",
         "stipulated_date": [2031, 5, 19]},
    ],
})
print(review["proposal_status"])
for item in review["rows"]:
    print(item["id"], item["transition"]["baseline"], "->", item["transition"]["proposed"])
PY
~~~

Expected output:

```text
BLOCK_PROPOSED_REJECT
fee ACCEPT -> REJECT
clock ACCEPT -> ABSTAIN
date ACCEPT -> ACCEPT
```

The change from four to five paise is rejected; the missing meridiem is unresolved; the explicitly tagged Gregorian date is retained. These are authored **written** examples. The technical Hindi/date tags are caller-stipulated metadata, not something to infer from untyped speech or insert automatically into a transcript. Inspect `baseline_comparison` and `proposed_comparison` for the existing complete unchanged reason traces, and `route_transitions` for per-route counts, including absent-route zeros. A gate flag describes a decision transition, not an estimated acoustic error or model-quality change.

## Contract

Three surfaces share one row ID, route, intended reference and valid typed stipulation if needed. No side-specific metadata or auto-matching. Validate and snapshot the entire change set before any source read, including the 64-row, 2,048-codepoint per-surface and 65,536-codepoint doubled-reference transport limits. Invoke exactly one pinned existing [v2 batch](README-V2.md) with two rows per intent; preserve its exact comparison traces. [v1](README.md) and v2 remain unchanged. The loader uses fixed descriptor-relative, bounded verified source and no ambient v2 import. The reviewed checkout, its ancestors, standard library, operating system and nonconcurrent caller input remain trusted prerequisites; not a sandbox or guarantee against hostile in-process mutation.

`proposal_status` is **BLOCK_PROPOSED_REJECT** if any proposed field rejects, **REVIEW_PROPOSED_ABSTAIN** if none rejects and any abstains, and **ALL_WRITTEN_CHECKS_ACCEPTED** only if all proposed written checks accept. An already rejected or unresolved baseline cannot excuse an unsafe proposal. Per-route `transition_counts` matrices have baseline states on rows, proposed on columns (ACCEPT/REJECT/ABSTAIN); each input contributes once. `flag_counts` for `lost_accept`, `newly_rejected`, `newly_unresolved` count potentially overlapping conditions; do not sum them as unique rows. These are review labels and counts, not automatic release permission, a pooled accuracy score or proof that speech retained meaning. The result adds no raw reference/baseline/proposed text fields; unchanged traces can contain parsed values/context. Keep caller data private. Any malformed set or failed source/comparison/response integrity check raises one fixed `GateError` code with no partial report; see [exact policy](POLICY-GATE.md).

## Reproduce the local checks

From the repository root:

~~~sh
python -B -m unittest discover -s field-batch -p 'test_script_change_gate.py' -v
~~~

The separate 14-method suite replays 7 invented batches (64 gate rows and 128 exact original v2 traces, including all nine transitions on all five routes), 79 prescribed JSON refusals, and additional exact built-in, codepoint/aggregate/row cap, snapshot, alias, fixed-source, malformed response and error-mapping controls. Original v1 and v2 methods remain separate. The [release verifier](../docs/RELEASE_VERIFICATION.md) executes this additional scope from a checked temporary source copy; keep generated local reports outside the verified checkout. All controls are constructed software regression checks, not independent speech/model performance, natural-language accuracy, listener data, or real transaction/scheduling validation. No credentials/network or audio are used.
