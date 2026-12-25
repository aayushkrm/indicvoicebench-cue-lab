# Bind the exact selected lines before reviewing

**Invented written example** for optional bound script review. The baseline and proposed snapshots are different full UTF-8 text artifacts. One field value changes, another representation changes notation; an independently stipulated expected intent stays fixed. Run from a trusted verified checkout. It uses explicit byte offsets and independently locked fixture digests, not substring search, auto-extraction, inferred tags, post-change hash recomputation, audio or provider observations.

```sh
cd field-batch
python -B - <<'PY'
from copy import deepcopy
from bound_script_review import compare_bound_script_change, BoundScriptError

baseline = (
    "Reminder draft — शाम\n"
    "The booking fee is INR 62.08.\n"
    "कार्यशाला का आरंभ समय [h23]: १७:४०।\n"
    "End of draft.\n"
).encode("utf-8")
proposed = (
    "Revised draft — शाम\n"
    "The booking fee is INR 62.09.\n"
    "कार्यशाला का आरंभ समय [h12]: 5:40 pm।\n"
    "End of draft.\n"
).encode("utf-8")

# Exact known fixture pins. A real caller independently retains approved pins
# and selects complete LF-delimited lines; never silently updates after a mismatch.
request = dict(
    baseline_utf8=baseline,
    baseline_sha256="fa4bf8462fceeb5a021f9df07464a1015a1052ddd1f1cf3a30b0e658f83a4705",
    proposed_utf8=proposed,
    proposed_sha256="0d65129c5c599b71d401a86cc6e8d15111033cd5a7500167391e76ecfe804adc",
    required_ids=["fee", "clock"],
    rows=[
        {"id": "fee", "route": "inr_numeric",
         "reference": "The booking fee is INR 62.08.",
         "baseline_span": {"start_byte": 29, "end_byte": 58,
             "sha256": "331aeee6fd6b9e8e06ead5f5283527468d613e10b1ee1e1660006c05e5afc20b"},
         "proposed_span": {"start_byte": 28, "end_byte": 57,
             "sha256": "296eb0a4819bf5fd3b3e5e7f6e902ab20a9f86e53c1f00a280d5108a4f27f082"}},
        {"id": "clock", "route": "hindi_tagged_clock",
         "reference": "कार्यशाला का आरंभ समय [h23]: १७:४०।", "stipulated_minute": 1060,
         "baseline_span": {"start_byte": 59, "end_byte": 140,
             "sha256": "92d0c5fde8cc01f2c2ceb4d4530347a589c87c0e10120b73b8fdd755c61746b7"},
         "proposed_span": {"start_byte": 58, "end_byte": 133,
             "sha256": "6fab513e117356f91a958f6ca49e1e16797157a945d151c81f440ed7867790b7"}},
    ],
)
report = compare_bound_script_change(**request)["gate_report"]
print(report["proposal_status"])
for row in report["rows"]:
    print(row["id"], row["transition"]["baseline"], "->", row["transition"]["proposed"])

# Simulate retaining an old per-line digest after changing the full snapshot.
stale = deepcopy(request)
stale["rows"][0]["proposed_span"]["sha256"] = stale["rows"][0]["baseline_span"]["sha256"]
try:
    compare_bound_script_change(**stale)
except BoundScriptError as exc:
    print("Binding refused:", exc.args[0])
else:
    raise AssertionError("example expected refusal")
PY
```

Expected output:

```text
BLOCK_PROPOSED_REJECT
fee ACCEPT -> REJECT
clock ACCEPT -> ACCEPT
Binding refused: span_digest_mismatch
```

The unchanged gate's complete original report rejects the changed fee and accepts the equivalent stipulated minute. Its expected direct report was fixed before writing the wrapper. A separate constructed direct-gate stale-input check supplying the old fee sentence as the proposed row accepted both despite that sentence being absent from the new full snapshot. This is expected from a comparator of **supplied** fields, not a gate bug. The wrapper refuses the stale span hash mismatch before opening the gate. The script uses LF-delimited complete lines, not arbitrary substring evidence. It intentionally cannot verify what the rest of the source means, omitted real-world requirements, independent metadata correctness, which repeated occurrence is semantically relevant, who approved the digest, spoken content, a completed final response, or whether any action can safely occur. No actual speech/transactions are involved. The tags are technical written metadata and must not be guessed or inserted into spoken text.

## Scope and local checks

The [exact policy](POLICY-BOUND-REVIEW.md) defines six closed keyword arguments, strictly bounded exact bytes and LF-only complete line offsets, independent snapshot and span digest checks, route/required ID and overlap constraints, and fixed refusal codes distinct from original written abstention. The wrapper captures the complete request before loading the original exact pinned gate, calls it once, then returns the entire unchanged gate report plus only binding metadata. This is not a general extraction API, a new CLI, or a browser feature. Use the earlier [voice-workflow recipe](README-VOICE-PIPELINE.md) for where manual written review belongs in a developer pipeline. Preserve explicitly stipulated intent and task completeness independently; a verified bind does not establish the meaning of unselected text or authenticity of a caller's pins.

```sh
# From the trusted repository root:
python -B -m unittest discover -s field-batch -p 'test_bound_script_review.py' -v
```

The ten local methods replay 13 invented valid complete results against exact original-gate report hashes fixed beforehand, 49 policy refusal controls, and separate constructed type, capture, loader, source, malformed report and error mapping probes. Limits include snapshot bytes, codepoint ranges, row count and actual doubled-reference budget. No actual speech, audio, linguistic population accuracy, human judgment, provider requests, network or browser tests. Results may contain sensitive typed fields, offsets, low-entropy hashes or IDs; do not publish a real caller's inputs or report. Use a trusted POSIX checkout/interpreter, with no concurrent untrusted changes. See [release verification](../docs/RELEASE_VERIFICATION.md).
