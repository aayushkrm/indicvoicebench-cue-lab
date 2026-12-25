# Offline release verification

Use the exact source you intend to demonstrate from a trusted checkout or reviewed archive. The verifier is a convenience and consistency gate for this curated release, independent of the browser and optional API clients. It does not download anything, contact a provider, generate/play audio, read credentials, post content or execute a remote CI workflow.

## Run

From the repository root on a POSIX system with Python 3.10+ and Node installed and trusted, and a writable local temporary directory:

```sh
python -I -S -B tools/verify_release.py
```

The isolated Python entry point disables user/site startup and bytecode writing. The verifier selects the current Python executable and `node` on the caller's absolute PATH entries, resolving their installed paths. Relative/empty PATH entries are not searched. No arbitrary suite, command, executable flag, file path, model, network destination or output path can be supplied. It requires POSIX descriptor-relative regular-file and directory operations, no-follow opens and process groups; unsupported platforms fail closed. A working interpreter and a trusted local installation (including its standard library/system startup files) are prerequisites. Have enough temporary space for small test copies. The runner uses an existing absolute `TMPDIR` outside the source (or `/tmp` if unset); it refuses a source-local, nonexistent or relative temporary parent rather than falling back to the checkout. No account, API key, browser or dependency installation is required by the runner.

If you obtained an exact root manifest digest independently from a trusted source, you may also pin it explicitly. Use a lowercase 64-character SHA-256 digest; this placeholder is not an actual digest:

```sh
python -I -S -B tools/verify_release.py --expected-manifest-sha256 YOUR_VERIFIED_DIGEST
```

The digest option checks the root manifest's exact bytes. An untrusted manifest used to supply its own expected digest establishes no independent trust.

## What it checks

1. **Closed source inventory:** exactly 74 regular, single-link source files, with seven manifests including the root. Known directories are opened relative to pinned descriptors; files use no-follow/nonblocking reads, pre/post identity and size checks, a 1 MiB per-file cap (64 KiB per manifest), and an 8 MiB aggregate cap. Unexpected files/directories, omitted files, special types, links, duplicate/invalid/traversal manifest paths, missing manifest entries and any checksum discrepancy fail closed. No arbitrary filename or raw source contents are printed. The root `.git` name and `.gitignore` cache names (`__pycache__`, `*.pyc`, `.DS_Store`) are ignored by name at the permitted levels, without opening, reading, following links or copying them. Other unlisted entries, including local result files and `node_modules`, require a clean release checkout instead of scanning unrelated contents.
2. **Root and nested checksums:** the root manifest lists all members except itself. Each nested manifest must list exactly its own subtree except itself, and each entry must match the bytes already checked by the root. The exact reviewed payload (70 files, including executable tests, both standalone HTTP-body helpers, nested manifests and the verifier regression file) is pinned in the verifier, preventing its replacement even if a root manifest is regenerated. The new root README/doc and the verifier itself are checked for consistency with the root manifest, not independently authenticated by their own code. For a new release, intentionally update and review the inventory, pins, manifests and suite contracts together rather than editing hashes to suppress unexpected failures.
3. **Private temporary copy:** copy only those verified bytes into a new owner-only temporary checkout. Recheck exact bytes before launching tests. The original checkout is not the subprocess working directory; existing ignored caches and `.git` are not copied. The runner constructs a minimal environment from the selected executable directories and private temporary HOME/cache/TMP locations, rather than inheriting caller variables such as credentials, proxies, `PYTHONPATH`, `NODE_OPTIONS` or model settings. No shell, arbitrary command, interactive stdin, browser runner or optional live client command is used. The existing mock tests and local constructed tests run in their documented working directories. Each subprocess has a 90-second deadline, a 64 KiB combined capture limit, suppressed raw output and fixed expected summary; nonzero exit, missing/skipped test evidence, timeout and unexpected counts fail closed. Active failed process groups receive cleanup. The copy and original source are checked again after successful suites; the temporary directory is removed on normal completion or handled failure.

## Separate reported scopes

The JSON output preserves different units rather than pooling them into a score:

| Suite | Expected count | Meaning |
|---|---:|---|
| standalone-build | 1 | Exact deterministic HTML byte comparison |
| typed-field-controls | 40 | 18 authored labels, 10 parser guards, 12 input-boundary checks |
| typed-field-properties | 66,920 | Generated time/code state cases in the narrow grammar |
| build-tests | 3 | Local build/CSP test methods |
| inr-tests | 54 | Constructed INR policy and local-file boundary test methods |
| inr-word-tests | 12 | Number-word grammar, minor-unit and visible constructed regression methods |
| hindi-clock-tests | 12 | Explicit hour-cycle, digit-script, arithmetic and visible written-policy regression methods |
| transcription-tests | 28 | Mock transport/input-boundary test methods |
| fixture-tool-tests | 38 | Mock transport/output-boundary test methods |
| listener-template-tests | 19 | Unfilled listener-template/artificial record structure methods |
| release-verifier-tests | 37 | Invented local source/manifest and mocked subprocess boundary test methods |

A PASS means all listed local steps returned the expected summaries and checksums matched. It does not mean every possible failure was tested. The verifier does not run the optional browser QA, live API clients or human observations: those remain `NOT_TESTED`. The existing browser report refers to its recorded HTML bytes, not a new browser session. The output includes a root manifest digest for comparison and whether an independent supplied digest was checked. It prints no raw child output or arbitrary paths; on failure, it returns nonzero with the fixed stage and reason. A source failure launches no suite. For a failing test, inspect the respective documented offline test from a trusted source manually; this gate intentionally does not echo unreviewed subprocess logs.

## Trust and limitations

This is not a signature, proof of publisher identity, privacy scanner, disclosure authorization, supply-chain attestation, malicious-code sandbox, OS network restriction, same-UID adversary defense, or production security certification. The verifier must itself be trusted before executing it. A malicious checkout can modify executable code and its verifier together; the manifest digest alone is not a signature. Parent directory/runtime trust and operating-system integrity remain prerequisites; descriptor checks flag observed replacements but cannot prove the absence of concurrent manipulation. The fixed pinned tests use local mocks and do not perform provider requests; the runner does not enforce a general-purpose network sandbox for arbitrary external code. Temporary cleanup on abrupt process/OS failure is not guaranteed. Do not run unreviewed sources simply because they have a manifest or make a public claim based on this report.

The public application remains a synthetic written-field illustration. No model accuracy, acoustic fidelity, real-world error rate, financial correctness, prize eligibility or human comprehension is established by constructed local checks. No public or private data is collected by this runner.
