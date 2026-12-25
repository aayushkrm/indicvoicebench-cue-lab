# Review a transcription receipt locally

The separate `review_transcript.py` consumer joins an explicit, independently prepared **written intent** to one captured JSON transcription receipt. It runs exactly one unchanged time/code Core comparison; no API request, credential access, audio, listener judgment, inferred field, normalization or rewrite. The original transcription client and browser are unchanged. This is a local written-field check, not a speech or downstream-action authorization.

This page describes unbound intent/receipt version1. The same consumer also has an explicit [bound local receipt review version2](BOUND-RECEIPT.md) for the optional local captured-WAV digest; it never upgrades an old receipt automatically or authenticates a provider response. Version1 report and exits remain exactly as described below.

## Try a constructed example

From the trusted repository root, with installed Python and Node on POSIX:

~~~sh
printf '%s\n%s\n' \
  '{"schema":"cue-lab-written-intent/1","kind":"identifier","reference":"The parcel locker PIN is 0048.","stipulatedCue":"0048"}' \
  '{"transcript":"The parcel locker PIN is 48.","language_code":"en-IN"}' | \
  python -I -S -B public-transcription/review_transcript.py
~~~

Expected: exit 10 and a complete JSON report with `comparison.state` equal to `reject`, reason `different-value`, observed `48`. The two records are invented, not a service result. For a separately captured successful transcription helper receipt, prepare an explicit intent record and keep both files in a private directory outside the verified checkout. Both files must contain exactly one JSON object and its terminal LF. If the producer failed, do not reuse a stale receipt.

~~~sh
python -I -S -B public-transcription/review_transcript.py --intent-file "$intent" --receipt-file "$receipt"
~~~

Use these two exact flags in this order for separately stored records. The consumer captures and checks each file independently before the original parser/worker, so a failed read or a previously concatenated two-record file cannot be mistaken for a successful two-file handoff. No-argument stdin remains supported for an already assembled trusted two-record stream, as above; stdin is not consulted in explicit file mode. Do not rely on the last command of a shell pipeline to detect an upstream failure. Check the original producer exit and never reuse a stale receipt. No arbitrary output path, other flags (including help), provider/client launch, credentials, automatic upload or network. Do not chain a new send as part of this command. Choose a trusted installed Node on absolute caller PATH entries. Explicitly declared custom affirmative clock/code contexts are allowed; the Core's narrow grammar still decides. Use invented data when testing; do not publish real codes, PII, credentials or private speech/transcripts.

## Exact input

Two nonempty physical UTF-8 JSON records, each terminated with LF, no other lines, raw CR/CRLF, BOM at record start or trailing bytes. Space/tab JSON whitespace is permitted inside a physical record. Record byte limits including LF: intent 16,384, receipt 1,048,576; total 1,064,960. No-argument stdin reads at most total+1 bytes from finite noninteractive FD0; no read/write deadline or malicious-pipe guarantee. In explicit file mode, each named regular single-link file must contain its own single nonempty physical LF-terminated record, within its role's byte cap. Reject direct symlinks, hard links, special files, one file supplied for both roles, invalid directory-indicating syntax and empty or dash-leading operands (use `./-name` for the latter). POSIX terminal no-follow/nonblocking descriptor reads are bounded by the individual cap+1; require observed file identity and metadata consistency before/after each read and recheck both paths before parsing the captured bytes. Trust the selected private directory ancestors and runtime. This is not an atomic two-file filesystem snapshot, sandbox, proof of freshness or authorization. Intent keys exactly `schema`, `kind`, `reference`, `stipulatedCue`, all strings. Schema literal `cue-lab-written-intent/1`. Kind explicitly `clock` or `identifier`. Reference and stipulated cue each at most 2,048 UTF-16 code units (astral scalars count as two). These are transport caps, not added grammar. Unresolvable reference/cue within bounds reaches the Core unchanged.

Receipt keys exactly `transcript` (string) and optional `language_code` (null or exact public helper syntax `(?:[A-Za-z]{2,3}(?:-[A-Za-z]{2})?|unknown)`, ASCII/fullmatch). This accepts the actual successful output format of the optional [transcription helper](README.md). A captured manual UI text may be encoded in the same schema as **caller-supplied** text; it is not proof of API origin. Language is shape-checked only, never used to infer locale, type or speech. The transcript has no separate length limit inside the wire cap: empty input, unsupported controls or over the original Core's 480 UTF-16-unit limit retain the Core's own abstention reasons. No truncation, trimming, type coercion or Unicode normalization by this adapter.

Strict UTF-8 and native standard-library JSON parser, duplicate decoded keys refused (including escaped equivalents), no numeric tokens, arrays or nested objects; a quote/escape-aware resource scanner limits unquoted structural punctuation to 64 and flat depth, leaving syntax to native JSON. Isolated decoded surrogates are refused; valid escaped surrogate pairs decode to scalar strings, ordinary escaped controls remain original data. BOM inside a string is data for Core. These are bounded local transport rules, not general JSON acceptance (see [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259.html) §§4, 8, 9).

## Exact report and boundary

After both complete records validate, read only fixed `src/cue-check.js` (4,590 bytes, SHA-256 `afc81bd4b3fcac4e9249b748c956b446eeea3877dba9349f7326300a87f82b3d`). Regular single-link source, terminal no-follow/nonblocking open, bounded descriptor read, pre/post observed identity and SHA check. Trust checkout ancestors, Python stdlib, OS and installed Node on absolute PATH entries. Capture exact verified source once and pass it to one reviewed static Node worker, clean empty child environment (no inherited NODE_OPTIONS or keys), fixed command, shell disabled, 10-second subprocess timeout and no arbitrary child arguments. Fresh VM with module binding evaluates those bytes and calls the original compare exactly once. Child input cap 2,097,152 bytes; child stderr discarded, stdout has an 8,192-byte **post-capture** cap, not a streaming bound or sandbox against arbitrary malicious code. No source reread, retry or fallback.

Compact ASCII JSON report, one LF, exact fields:
`schema` = `cue-lab-written-transcript-review/1`, `kind`, `intent_sha256`, `receipt_sha256`, `core_sha256`, `comparison` (full original `state,reason,observed,detail` trace). Each input digest hashes the **exact consumed record bytes including its LF**, not a reconstructed JSON payload. It does not authenticate the intent, transcript, earlier chronology, provider response, WAV lineage, consent or actual hearing. The receipt helper has an optional separate captured-WAV pin but its JSON output does not bind that hash to this report. No raw reference/transcript/language echo; the original observed typed value can contain a caller's literal code or time, so keep reports appropriately private.

| Exit | Meaning | stdout |
|---:|---|---|
| 0 | Original Core accept | Complete report |
| 10 | Original Core reject | Complete report |
| 11 | Original Core abstain | Complete report |
| 2 | Invocation/framing/shape/encoding/transport refusal | None |
| 3 | Input/source/worker/output operational failure | None before write; possible partial output on a failed stdout write |

A nonaccept written result is not a transport error and is not retried. All accepted is not deployment or transaction permission. Report is fully serialized/capped at 8,192 bytes then one application FD1 write; on short/error write discard any partial output. Fixed error code + LF to stderr once best effort, no input value/path/exception detail. Invocation/TTY/read/total bound → `invalid_arguments`, `stdin_tty`, `stdin_io`, `input_limit`; stdin framing/role caps → `record_framing`, `intent_limit`, `receipt_limit`. In explicit file mode, role path/type/framing refusals (`intent_file_path`, `receipt_file_path`, `intent_file_type`, `receipt_file_type`, `intent_file_framing`, `receipt_file_framing`), `same_input_file` and role byte limits use exit 2. A read/open failure (`intent_file_io`, `receipt_file_io`) or observed identity/metadata change (`intent_file_changed`, `receipt_file_changed`) uses exit 3. Capture and role framing of both files precede original parsing; no raw path or partial report is printed on input refusal. Parse intent completely then receipt: `invalid_utf8`, `invalid_json_bom`, `json_structure_limit`, `json_flat_structure`, `duplicate_key`, `invalid_json_number`, `invalid_json`, `non_scalar_unicode`, `invalid_intent`, `intent_text_limit` or `invalid_receipt`. Scanner bound before native parser, first native hook/grammar refusal wins. Input validation is complete before any Core/runtime access. Operational codes: `core_integrity`, `node_unavailable`, `worker_input`, `worker_timeout`, `worker_failed`, `unexpected_trace`, `output_serialization`, `output_limit`, `stdout_io` (and `stdin_io`). This is source integrity in a trusted checkout, not a security attestation or defense against hostile same-process/runtime/OS actors.

## Verify offline

~~~sh
cd public-transcription
python -S -B -E -X utf8 -m unittest discover -s review_transcript_tests -q
~~~

Separate 16 grouped test methods (original 10 plus six for explicit paired-file input): 52 constructed complete exact original Core traces (18 existing authored examples, six invented custom context controls and 28 technical boundaries), 55 raw input refusal controls, 11 generated wire/UTF-16-cap recipes, actual isolated old transcription helper mock stdout into the new consumer for all 18 authored outcomes, plus FD/source/worker/output fault controls. The six added methods exercise all 52 original v1 and 43 original v2 frozen complete reports through the actual two-file CLI, exact file cap/framing and existing parser refusals, malformed arguments, separate-file/missing-role/alias/FIFO boundaries and detected mutation/IO failures before Core access. Expected valid traces came from the released unchanged Core before implementing its adapters. Mock helper uses only technical zero sample bytes, fake connection and reader, no real service, credential, audio playback, private transcript or human observation. Original 35 transcription and 42 fixture-tool method scopes remain separate. See [release verification](../docs/RELEASE_VERIFICATION.md). These are constructed transport and exact typed output checks, not statistical speech/model performance or independent linguistic validation.
