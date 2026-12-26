# Offline release verification

Use the exact source you intend to demonstrate from a trusted checkout or reviewed archive. The verifier is a convenience and consistency gate for this curated release, independent of the browser and optional API clients. It does not download anything, contact a provider, generate/play audio, read credentials, post content or execute a remote CI workflow.

## Run

From the repository root on a POSIX system with trusted installed Python 3.12+ (SQLite STRICT support), a stable Node executable, and a writable local temporary directory:

```sh
python -I -S -B tools/verify_release.py
```

The isolated Python entry point disables user/site startup and bytecode writing. The verifier selects the current Python executable and `node` on the caller's absolute PATH entries, resolving their installed paths. Relative/empty PATH entries are not searched. No arbitrary suite, command, executable flag, file path, model, network destination or output path can be supplied. It requires POSIX descriptor-relative regular-file and directory operations, no-follow opens and process groups; unsupported platforms fail closed. A working interpreter and a trusted local installation (including its standard library/system startup files) are prerequisites. Have enough temporary space for small test copies. The runner uses an existing absolute `TMPDIR` outside the source (or `/tmp` if unset); it refuses a source-local, nonexistent or relative temporary parent rather than falling back to the checkout. No account, API key, browser or dependency installation is required by the runner. The fixed loopback review-tool tests require local IPv4 loopback bind/connect on ephemeral ports; no outbound service or provider connection is attempted.

If you obtained an exact root manifest digest independently from a trusted source, you may also pin it explicitly. Use a lowercase 64-character SHA-256 digest; this placeholder is not an actual digest:

```sh
python -I -S -B tools/verify_release.py --expected-manifest-sha256 YOUR_VERIFIED_DIGEST
```

The digest option checks the root manifest's exact bytes. An untrusted manifest used to supply its own expected digest establishes no independent trust.

## What it checks

1. **Closed source inventory:** exactly 204 regular, single-link source files, with eleven manifests including the root. Known directories are opened relative to pinned descriptors; files use no-follow/nonblocking reads, pre/post identity and size checks, a 1 MiB per-file cap (64 KiB per manifest), and an 8 MiB aggregate cap. Unexpected files/directories, omitted files, special types, links, duplicate/invalid/traversal manifest paths, missing manifest entries and any checksum discrepancy fail closed. No arbitrary filename or raw source contents are printed. The root `.git` name and `.gitignore` cache names (`__pycache__`, `*.pyc`, `.DS_Store`) are ignored by name at the permitted levels, without opening, reading, following links or copying them. Other unlisted entries, including local result files and `node_modules`, require a clean release checkout instead of scanning unrelated contents.
2. **Root and nested checksums:** the root manifest lists all members except itself. Each nested manifest must list exactly its own subtree except itself, and each entry must match the bytes already checked by the root. The exact reviewed payload (200 files, including executable tests, both standalone HTTP-body helpers, the static documentation diagram, nested manifests and the verifier regression file) is pinned in the verifier, preventing its replacement even if a root manifest is regenerated. The new root README/doc and the verifier itself are checked for consistency with the root manifest, not independently authenticated by their own code. For a new release, intentionally update and review the inventory, pins, manifests and suite contracts together rather than editing hashes to suppress unexpected failures.
3. **Private temporary copy:** copy only those verified bytes into a new owner-only temporary checkout. Recheck exact bytes before launching tests. The original checkout is not the subprocess working directory; existing ignored caches and `.git` are not copied. The runner constructs a minimal environment from the selected executable directories and private temporary HOME/cache/TMP locations, rather than inheriting caller variables such as credentials, proxies, `PYTHONPATH`, `NODE_OPTIONS` or model settings. No shell, arbitrary command, interactive stdin, browser runner or optional live client command is used. The existing mock tests and local constructed tests run in their documented working directories. Each fixed test/build subprocess has a 90-second deadline, a 64 KiB combined capture limit, suppressed raw output and fixed expected summary; nonzero exit, missing/skipped test evidence, timeout and unexpected counts fail closed. Before suites run, two fixed interpreter identity probes use the same resolved executables, private working directory and child environment, each with a 10-second capture deadline and 1 KiB output cap. Unexpected identity text fails closed before tests. Only the constrained version fields are returned; raw output, executable paths and arbitrary environment values are not emitted. Active failed process groups receive cleanup. The copy and original source are checked again after successful suites; the temporary directory is removed on normal completion or handled failure.

The [optional edit-size audit](EDIT-SIZE-AUDIT.md) and [atomic-variant audit](ATOMIC-VARIANT-AUDIT.md) are separate explicit retrospective research commands over fixed written controls; they are pinned as source but not additional verifier suites or performance scores.

## Separate reported scopes

The JSON output preserves different units rather than pooling them into a score:

| Suite | Expected count | Meaning |
|---|---:|---|
| standalone-build | 1 | Exact deterministic HTML byte comparison |
| typed-field-controls | 41 | 18 authored labels, 11 parser guards, 12 input-boundary checks |
| typed-field-properties | 66,920 | Generated time/code state cases in the narrow grammar |
| time-code-change-review-tests | 18 | Separate descriptor/dependency/fault recipes; 78 exact constructed pairs and 61 malformed inputs in each of CommonJS and isolated Node VM |
| build-tests | 3 | Local build/CSP test methods |
| literal-digit-tests | 6 | Constructed cross-script identifier retention, actual CLI, refusal and local I/O methods |
| indic-decimal-profile-tests | 8 | Explicit ten-alphabet profile, 10,000 constructed single-position combinations, legacy v1, actual CLI, refusal and local I/O methods |
| literal-span-selector-tests | 7 | Constructed structural span selection, original v2 token traces, exact Unicode17 scope, actual CLI/source and I/O methods; all results require review |
| source-bound-literal-tests | 17 | Frozen written source/span controls and 800-case ordered-alphabet property matrix (100 pairs × 8 families), unchanged original selector and nested v2 parity, actual bounded seven-record CLI parity/framing/FD tests, explicit hold/refusal, no-echo and fixed-source/fault methods; all results require review |
| singleton-word-readback-tests | 7 | Fixed mixed Hindi/English singleton written readbacks, frozen original v2 report parity, actual CLI and fixed-source/I/O methods; all results require review |
| inr-tests | 54 | Constructed INR policy and local-file boundary test methods |
| inr-word-tests | 12 | Number-word grammar, minor-unit and visible constructed regression methods |
| hindi-clock-tests | 12 | Explicit hour-cycle, digit-script, arithmetic and visible written-policy regression methods |
| civil-date-tests | 17 | Exact tagged Gregorian date traces, constructed arithmetic/format/refusal and fixed fixture replay methods |
| field-batch-tests | 15 | Original explicit v1 routing, exact direct-trace and fixed-source boundary methods |
| field-batch-v2-tests | 16 | Opt-in v2 routing, v1 compatibility, direct traces and fixed-source boundary methods |
| script-change-gate-tests | 14 | Constructed paired script-change transitions, exact v2 traces and boundary methods |
| bound-script-review-tests | 10 | Constructed exact snapshot/complete-line span binding, original gate report parity, refusal and source/capture boundary methods |
| document-source-review-tests | 10 | Fixed synthetic document and source metadata, original written traces, uncertainty/absence/geometry refusal and mandatory visible-only hold methods |
| document-source-walkthrough-tests | 5 | Actual fixed five-case reviewer walkthrough, exact output, source-pin and local refusal methods |
| gate-stdin-tests | 22 | Nineteen constructed raw JSON/FD, exact gate report and fixed-source transport methods plus three fixed invented voice-workflow recipe methods (including actual/injected output failures) |
| local-reminder-handoff-tests | 7 | Fixed original bound/direct report oracle, actual isolated SQLite zero-action holds, consent, persistence, replay/conflict, rollback and checked CLI methods |
| reviewed-reminder-draft-tests | 17 | Independently stipulated written intent and local consent, seven original bound/direct report oracles, actual two-row persistence/replay/conflict, caller transaction, real COMMIT busy/rollback and isolated child process termination before/after COMMIT qualification methods |
| loopback-review-tool-tests | 11 | Actual loopback-only single-request HTTP, fixed-intent original gate parity, malformed/framing/refusal/no-echo and local source/I/O fault methods; no external endpoint or action |
| transcription-tests | 38 | Mock transport/input-boundary methods including TLS debug-environment refusal, optional captured-WAV SHA pin, final serialized-output guard and local CLI report output failures |
| dictate-review-tests | 22 | Invented raw/finished written transitions, conservative holds, degradation, exact review-only snapshot provenance, one-shot public mock transport and local receipt binding/refusal and serialized-output marker methods |
| transcript-review-tests | 16 | Constructed declared-intent/receipt exact original Core and mock transcription stdout handoff, bounded input/source/worker/FD and explicit paired-file capture methods |
| bound-receipt-tests | 8 | Constructed local bound receipt mock handoff, exact old client/v1 parity, stale-digest and original Core v2 review, capture/transport refusals |
| fixture-tool-tests | 49 | Mock transport/output-boundary methods including TLS debug-environment refusal, exact Decision numeric-literal range, and checked advisory/synthesis report emission |
| document-extract-transport-tests | 13 | Invented fixed PDF/schema dry CLI, mock one-shot multipart/status/results, bounded gzip and private capture/refusal methods |
| translation-fixture-tests | 11 | Fixed translation actual preview, real stdout and explicit caller-stream report output failures, mock opt-in wire and response validation, separate stipulated token review methods |
| listener-template-tests | 20 | Unfilled listener-template/artificial record structure methods |
| listener-concordance-tests | 18 | Invented paired-record literal concordance, byte binding, refusal and CLI methods |
| release-verifier-tests | 42 | Invented local source/manifest, runtime identity and mocked subprocess boundary test methods |

A PASS means all listed local steps returned the expected summaries and checksums matched. It does not mean every possible failure was tested. The verifier does not run the optional browser QA, live API clients or human observations: those remain `NOT_TESTED`. The existing browser report refers to its recorded HTML bytes, not a new browser session. The output includes a root manifest digest for comparison and whether an independent supplied digest was checked. It prints no raw child output or arbitrary paths; on failure, it returns nonzero with the fixed stage and reason. A source failure launches no suite. For a failing test, inspect the respective documented offline test from a trusted source manually; this gate intentionally does not echo unreviewed subprocess logs.

## Runtime identity and diagnostic compatibility

Receipt schema `cue-lab-offline-release-check/2` adds `runtime_identity` to the separate suite results. Python reports its numeric version, release level/serial and `unicodedata.unidata_version`; Node reports its numeric dotted version and `process.versions.unicode`. The probe accepts only constrained numeric versions and the enumerated Python release-level tokens (nonstandard or prerelease Node version strings are refused). An early failure can leave an identity null; a successful run includes both. Identity probes are not additional test counts or interpreter authentication.

Locally checked combinations for this release were Python 3.12.16 (UCD 15.0.0) and Python 3.13.5 (UCD 15.1.0), each with Node 24.24.0 (Unicode 17.0). The 3.12+ full-verifier requirement (new local storage scope) and stable Node requirement are not a claim of testing every later runtime, platform or Unicode version. Retain the receipt when comparing runs.

The unchanged numeric INR comparator uses its interpreter's `unicodedata.category` in the early C-category (disallowed code points) and N-category (unsupported numeric script) guards. A separate local synthetic comparison of all 1,114,112 Python code-point values, including surrogate values, found 627 C-membership changes between those two Unicode databases (622 Cn→Lo and 5 Cn→So) and no N-membership changes. In 56,430 constructed comparisons (all 627 changed code points × five valid authored notation types × six insertion locations × reference/candidate/both placements), both runtimes abstained; supported flags and minor-unit values matched. All full traces changed: the unsupported side's early `disallowed_codepoint` reason became `context_syntax` or `amount_notation_syntax`, with context/digit-script metadata also differing where known. Fifteen separate fixed controls had identical full traces. The result applies only to these tested constructions, not all strings or future databases. The old comparator, labels and policy are unchanged. A port using pinned Unicode 15.0 categories cannot infer full-trace equality against a newer database merely from matching decisions.

To inspect one synthetic boundary locally, from the repository root run under each trusted installed Python version:

~~~sh
python -B - <<'PY'
import sys, unicodedata
sys.path.insert(0, "currency-lab")
from inr_comparator import compare
reference = "The ticket price is INR 42.01."
candidate = "The ticket price is INR " + chr(0x2FFC) + "42.01."
result = compare(reference, candidate)
print(unicodedata.unidata_version, result["decision"], result["candidate"])
PY
~~~

The example abstains on both of the tested versions but exposes the distinct unsupported trace. It is a written-field boundary illustration, not linguistic or speech evidence. The regular verifier records runtime identity and runs the existing constructed tests; it does not enumerate or compare multiple installed runtime databases automatically.

## Trust and limitations

This is not a signature, proof of publisher identity, privacy scanner, disclosure authorization, supply-chain attestation, malicious-code sandbox, OS network restriction, same-UID adversary defense, or production security certification. The verifier must itself be trusted before executing it. A malicious checkout can modify executable code and its verifier together; the manifest digest alone is not a signature. Parent directory/runtime trust and operating-system integrity remain prerequisites; descriptor checks flag observed replacements but cannot prove the absence of concurrent manipulation. The fixed pinned tests use local mocks and do not perform provider requests; the runner does not enforce a general-purpose network sandbox for arbitrary external code. Temporary cleanup on abrupt process/OS failure is not guaranteed. Do not run unreviewed sources simply because they have a manifest or make a public claim based on this report.

The public application remains a synthetic written-field illustration. No model accuracy, acoustic fidelity, real-world error rate, financial correctness, prize eligibility or human comprehension is established by constructed local checks. No public or private data is collected by this runner.
