# Optional local captured-WAV receipt and bound written review

The existing public transcription helper can optionally return a **local** captured-input digest alongside its original typed-review receipt. This addresses accidental substitution of an old valid receipt for a *different* intended WAV. It is explicitly opt-in, changes neither the service request nor the deterministic comparator, and makes no extra call. The [ordinary unbound receipt review](REVIEW-TRANSCRIPT.md) and default transcription stdout remain unchanged.

## Capture an optional local receipt

Use a short authorized WAV, trusted local checkout and independently known matching expected WAV SHA-256. Keep any captures in an owner-private directory outside the verified source. First use the existing dry preview WITHOUT the new flag:

~~~sh
python transcribe.py "$wav" --model "$TRANSCRIPTION_MODEL" --language en-IN --expected-wav-sha256 "$EXPECTED_WAV_SHA256"
~~~

Only for a separately authorized real upload, from this directory, the optional exact `--receipt` flag requires both the exact `--send` flag and one independently supplied `--expected-wav-sha256`:

~~~sh
python transcribe.py "$wav" --model "$TRANSCRIPTION_MODEL" --language en-IN --expected-wav-sha256 "$EXPECTED_WAV_SHA256" --receipt --send
~~~

The caller captures successful stdout privately and checks producer exit status; do not reuse a prior receipt after a failure. There is no automatic upload, receipt file, review or retry. The one no-value receipt flag must be exact and unique; an abbreviation, duplicate or equals-value form is refused by the existing sanitized argparse error behavior. Help/usage now lists the option. Other flags' existing behavior is unchanged (including repeated --send still permitting at most one call). Existing model/language and provided SHA syntax validation precede the receipt prerequisite; a missing send or expected pin then refuses before WAV read/key/connection with `Use --receipt only with --send and --expected-wav-sha256.` Existing exact WAV read/format/hash match and TLS safeguards apply. No receipt/digest is emitted on pre-send or unsuccessful request errors. The actual CLI now checks its one ASCII LF report write; a missing/disconnected stdout or an incomplete write exits 3 with a fixed best-effort diagnostic and no retry. A partial write may still leave an incomplete receipt, and a completed write does not establish downstream receipt consumption. Discard a failed/partial receipt; an opted-in request may already have been processed.

On success only, the same captured in-memory bytes already validated and passed to the original transcription operation supply the computed WAV SHA-256 (not a later filename read, or a claimed response field). Optional flat stdout key order, reversible ASCII JSON using existing default spaces and terminal LF:
`{"schema": "cue-lab-local-transcription-receipt/1", "wav_sha256": "<64 lowercase hex>", "transcript": "<original validated text>", "language_code": "en-IN"}`
The language field is present only if present in the original validated response; null/value/omitted is preserved. This is the local helper envelope, not a field returned by the [documented public STT API](https://docs.sarvam.ai/api/api-reference/speech-to-text/transcribe), and not a provider request-ID substitute. No model, voice, raw audio, path, key, request identifier or other response field is added. Without --receipt, ordinary output and dry behavior are byte-identical.

## Bound review of one intent and receipt

Same local `review_transcript.py` consumer, explicit independent version2 intent. Prepare the intent record with expected SHA from your independently known intended WAV, not by copying a stale receipt's digest. Use two distinct private files, each containing exactly one nonempty JSON record with terminal LF: the intent and a successful fresh bound receipt. From repository root:

~~~sh
python -I -S -B public-transcription/review_transcript.py --intent-file "$intent" --receipt-file "$receipt"
~~~

The direct two-file mode checks each role independently before the existing parser and worker, so a missing, unreadable or previously concatenated input cannot silently produce a report. See the [complete file and stdin contract](REVIEW-TRANSCRIPT.md). No-argument stdin remains available for an already assembled trusted two-record stream. A fully constructed local example with an invented metadata digest (not an actual WAV or provider result):

~~~sh
printf '%s\n%s\n' \
  '{"schema":"cue-lab-written-intent/2","kind":"identifier","reference":"The parcel locker PIN is 0048.","stipulatedCue":"0048","expected_wav_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}' \
  '{"schema":"cue-lab-local-transcription-receipt/1","wav_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","transcript":"The parcel locker PIN is 48.","language_code":"en-IN"}' | \
  python -I -S -B public-transcription/review_transcript.py
~~~

Expected: exit10, complete report schema `cue-lab-written-transcript-review/2`, `local_wav_digest_match:true`, observed `48`, original Core Reject/different-value. If the independently expected SHA differs from the receipt SHA, refuse before opening Core source or worker (exit2, `wav_digest_mismatch\n` stderr, empty stdout). This is a metadata mismatch, **not** a written-field Reject or Abstain. Do not retry or reconstruct a digest to force a match. Matching digest does not override the typed result or authorize a further action.

Version2 intent exact keys schema,kind,reference,stipulatedCue,expected_wav_sha256, all strings, schema `cue-lab-written-intent/2`, kind clock or identifier, reference/cue up to2,048 UTF-16 units. Receipt exact keys schema,wav_sha256,transcript and optional language_code, exact schema `cue-lab-local-transcription-receipt/1`, lowercase64 hex SHA, exact string transcript and optional original language syntax/null. Check the two exact decoded digest strings for equality before Core. Language is never evidence or a mode selector. Both records use the existing [strict flat two-record transport](REVIEW-TRANSCRIPT.md), original byte/scalar/cap/FD/worker contract and no truncation. Old intent/1 accepts only old unbound receipt; new intent/2 accepts only new local receipt. No auto-version fallback.

Refusal precedence: direct-file mode first captures and checks each role independently (role path, size, framing and observed identity/IO safeguards); no-argument stdin retains original framing, per-record byte caps and strict native JSON/encoding/duplicate/scalar guards. Both modes use the same original parser. Parse intent fully; explicitly selected /2 closed fields/types/kind failure `invalid_bound_intent`, existing intent text cap `intent_text_limit`, malformed expected digest string `invalid_expected_wav_sha256`. Parse receipt only thereafter; wrong shape/schema/types/language `invalid_bound_receipt`, malformed receipt digest string `invalid_receipt_wav_sha256`, unequal digests `wav_digest_mismatch`. All exit2 fixed sanitized codes with no stdout; no Core source/runtime/worker before both valid and matched. Unknown intent schema remains old invalid_intent; /1 with new receipt remains old invalid_receipt. Operational exit3 preserves original worker error vocabulary and no raw echo; explicit file capture also uses fixed role-specific IO/observed-change codes as documented in the review guide. Matched record reaches unchanged single Core exactly once; old A/R/U exits0/10/11.

Matched /2 JSON report adds explicit local digest match metadata to exact record SHA fields and original trace: ordered fields schema,kind,intent_sha256,receipt_sha256,core_sha256,wav_sha256,local_wav_digest_match (true),comparison. The existing /1 report is unchanged (no new keys). Each record hash includes its terminal LF; same compact ASCII serialization/output cap and I/O contract. No raw reference/transcript/language echo except original observed typed value, which can itself be private. Store appropriately and never put real codes, PII or credentials into public examples.

## Limits and offline checks

This associates a trusted local helper's captured input bytes with its local receipt metadata and compares them to an independently declared expected digest. It does **not** authenticate provenance, sign/attest a receipt, establish that the provider processed the bytes, prove audio/meaning/consent/chronology, or protect against caller fabrication, old receipts for identical WAV bytes or different model/config/repeated processing of the same bytes. No actual WAV read occurs in review. The official manual Playground does not create this helper's local receipt; manually captured text remains honest caller-supplied unbound /1, not evidence of a bound API result. No auto-send, release/deploy authorization or speech/model quality claim. Trust the local checkout/runtime and independent expected digest; the existing worker stdout cap is post-capture, not a malicious-runtime sandbox.

~~~sh
cd public-transcription
python -S -B -E -X utf8 -m unittest discover -s bound_receipt_tests -q
~~~

Separate 8 grouped constructed/mock methods: 18 independently frozen old client parity cases and 3 old unbound CLI reports; 7 expected versioned successful receipts and 17 opt-in validation/failure cases; actual matched capture/path replacement and composed mock A/B stale-receipt checks; 43 v2 complete original Core reports, 41 raw transport/version/digest refuses and 9 generated byte/UTF-16 wire recipes, output/source failure controls. Technical equal-length mock PCM bytes only, injected fake connection/reader, no actual provider/credential, playback, human observation or measured speech result. Original 35 transcription and 10 unbound review methods unchanged, separate from this new scope.
