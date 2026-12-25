# Review a Dictate finishing step, not the sound

Dictate returns two written surfaces from one clip: recognition text and finished text. Finishing can format numbers, remove fillers or adapt writing. A changed critical field can be introduced before **or** after finishing; matching text cannot establish what was heard.

Cue Lab supplies two separate optional tools. The public clip client is **mock-tested**, with no demonstrated live Dictate service result in this release. The offline reviewer compares the two written surfaces against one independently stipulated clock or literal code using the unchanged time/code Core. It does not repair either surface, extract fields from arbitrary scripts, infer intended meaning, or act on a result. Both surfaces are from one response, not independent recognition measurements.

## Try a constructed review first

From the repository root, with trusted Python and Node installed:

~~~sh
python -B public-transcription/review_dictate.py <<'JSONL'
{"schema":"cue-lab-written-intent/2","kind":"identifier","reference":"The exhibit pickup code is 0183.","stipulatedCue":"0183","expected_wav_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
{"schema":"cue-lab-local-dictate-receipt/1","wav_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","model":"dictate-v1-2026-11-04","language_code":"en-IN","transcript":"The exhibit pickup code is 0183.","text":"The exhibit pickup code is 183.","degraded":null}
JSONL
~~~

This is an invented two-record example with a fictional matching digest, **not an API response or audio result**. It returns raw ACCEPT, finished REJECT, `lost_accept: true`, `BLOCK_PROPOSED_REJECT` and exit 10. The full original traces remain separate. Use only independently known fictional examples for experimentation, not real PINs, account numbers or personal records.

For a real local workflow, seal the intended field and expected WAV digest before making a request. Supply exactly two nonempty UTF-8 JSON records (one LF after each, no literal CR), in the order shown. Keep the explicit intent record separate from the freshly captured, successful receipt. Check both file captures and the client exit status before constructing the two-record input. Do not pipe unchecked or stale file concatenation into a reviewer, or treat a dry preview as a receipt. The reviewer itself reads stdin only.

For the captured-client workflow, the first record is the existing [bound intent](BOUND-RECEIPT.md) version /2. The second requires the separate Dictate receipt version /1 exactly, with the five projected provider fields shown (model, language, transcript, text, degraded), schema and local WAV digest. It does not accept a normal STT receipt or arbitrary provider JSON. No service is contacted by the reviewer.

| Outcome | Exit | Interpretation |
| --- | ---: | --- |
| `BOTH_WRITTEN_CHECKS_ACCEPTED` | 0 | Finishing is declared non-degraded and **both raw and finished** surfaces meet this one stipulated written check. |
| `REVIEW_ACCEPTED_FINISH_UNVERIFIED_RAW` | 11 | Finished surface meets the written check, but raw surface rejects or abstains. Keep both traces and hold for review; a matching finish alone cannot verify the recognition text or sound. |
| `BLOCK_PROPOSED_REJECT` | 10 | Finished text has a parsed, different value in the supported field. |
| `REVIEW_PROPOSED_ABSTAIN` | 11 | Finished surface is unsupported, unresolved or otherwise not comparable under the Core. |
| `HOLD_DEGRADED` | 11 | Known service degradation with exact raw fallback; raw trace only, no successful finishing comparison or transition. |
| Invalid input / local failure | 2 / 3 | Refusal or operational error, no completed report. Ignore any incomplete stdout. |

For a non-degraded pair the report includes both exact Core traces, directional states, and flags for losing ACCEPT, newly rejected, or newly unresolved. A rejected or unresolved raw form may become an accepted written form, or the reverse. The former remains a review hold even when finished text matches exactly, because the raw check did not establish retention. Only two separate written accepts from the same declared non-degraded receipt return exit 0. They are not independent recognition measurements. No transition or two-surface acceptance is evidence of acoustic correctness, a gain in intelligibility, causal attribution, or authorization to act. If degradation is non-null, the receipt must carry an identical raw fallback and the reason must be one of the six documented clip codes. Unknown reasons, inconsistent fallback, a stale digest, malformed fields, duplicate JSON members and invalid Unicode are refused before comparison. Empty valid text is not a successful cue: the unchanged Core abstains.

The local two-record limits are 16,384 intent bytes and 1,048,576 receipt bytes including each LF; reference and stipulated string limit 2,048 UTF-16 units. The Core's original 480 UTF-16-unit candidate bound and exact unsupported reasons apply without truncation. No complete source sentences are echoed in the report, but parsed clock/code values and digest fingerprints can still be sensitive. Store outputs privately. The fixed, hash-checked original Core is loaded by the existing local reviewer transport in a fresh Node process for each comparison. This relies on a trusted checkout and trusted installed runtimes, not a sandbox against malicious local software.

## Separate review-only model declaration

There is a documented snapshot discrepancy: the official [Dictate release blog](https://www.sarvam.ai/blogs/sarvam-dictate) names `dictate-v1-2026-11-11` in an example request and returned model, while the [API model catalog](https://docs.sarvam.ai/api/getting-started/models) currently names the 04 and 05 snapshots and the [pinning guide](https://docs.sarvam.ai/api/api-guides-tutorials/dictate/how-to/pin-model-version) demonstrates 05. This does not establish that pinning 11-11 is accepted by the current clip endpoint. The clip client's exact 04/05 send and local captured-receipt allowlist remains unchanged; do not silently substitute a model or use a moving alias. A pinned live trial needs separate verified access and explicit authorization; this source does not conduct one.

If an independently retained written pair carries the exact **declared** snapshot 11-11, use the separate explicit review-only record below. It is not a captured receipt from this client's opt-in upload, and must not be relabeled as one. Do not construct it from uncertain model identity, incomplete captures, different source material or guessed finishing. Preserve the reported degradation exactly. The first record remains the independently stipulated intent v2. The second explicitly supplies the exact review-only schema, declared snapshot, both written surfaces, degradation and a separate caller-declared source digest. The same narrow en-IN or null language field, scalar text and six documented degradation codes (or null) apply. Both digest declarations must match exactly; the reviewer does not read a WAV, independently authenticate the pair, or attest how either declaration was obtained.

The following **invented local** example uses a fictional digest and hypothetical written surfaces, not actual UI output, a provider response or an upload receipt:

~~~sh
python -B public-transcription/review_dictate.py <<'JSONL'
{"schema":"cue-lab-written-intent/2","kind":"identifier","reference":"The exhibit pickup code is 0183.","stipulatedCue":"0183","expected_wav_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
{"schema":"cue-lab-review-only-dictate-pair/1","declared_wav_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","model":"dictate-v1-2026-11-11","language_code":"en-IN","transcript":"The exhibit pickup code is 01.83.","text":"The exhibit pickup code is 0183.","degraded":null}
JSONL
~~~

It reports raw abstain, finished accept, `REVIEW_ACCEPTED_FINISH_UNVERIFIED_RAW`, exit 11. The separate result uses schema `cue-lab-written-dictate-review-only/1`, source-record fingerprint `pair_sha256`, `declared_wav_sha256` and `declared_wav_digest_match`. It never uses the captured-receipt fingerprint or local WAV-match fields. The conservative written-check policy (including degraded raw-only hold) and exact original Core traces remain the same. Even exit 0 cannot verify the claimed model, audio, transcript provenance, consent, chronology, speech accuracy or permission to act. A different schema or snapshot, stale/malformed digest, unknown language, degradation inconsistency or other invalid pair is refused before comparison. No general snapshot inference or migration, provider call or playback occurs. Do not publish private pairs or literal identifiers.

## Optional one-shot clip client

Read the official [Dictate clip contract](https://docs.sarvam.ai/api-reference/dictate/clip) and [pricing](https://docs.sarvam.ai/api/getting-started/pricing) before separately authorizing a request. This client intentionally supports a narrow 30-second canonical mono 16-bit PCM WAV subset at 8 or 16 kHz, not every service format. The review-only snapshot above cannot be selected in this client, even for preview. It requires an explicit documented dated public snapshot (`dictate-v1-2026-11-04` or `dictate-v1-2026-11-05`), a known independent exact lowercase SHA-256 and one selected WAV. It fixes `en-IN`, `transcribe`, and the clean style; no target cue, vocabulary, context, output rules or inferred language is sent. The returned snapshot must match exactly; result language may be en-IN or null. Check service availability and pricing separately; the published pay-as-you-go price was ₹0.50/min before GST when this narrow adapter was implemented.

Run the local preview with your own specifically authorized WAV path and independently known intended digest, using explicit variables from your private evidence workflow:

~~~sh
python -B public-transcription/dictate_clip.py "$owned_wav" \
  --model dictate-v1-2026-11-04 --expected-wav-sha256 "$intended_sha256"
~~~

The dry preview validates and prints only a local confirmation, with no credential read, request or receipt. **Only if authorized** to upload that exact selected clip, with existing credentials supplied securely in the documented `SARVAM_API_KEY` environment variable (never in commands, source or examples), repeat that command with `--send`. There is no automatic chaining, fallback or retry. Capture the complete successful stdout privately outside the verified source checkout. A successful **clip-client** exit merely means receipt capture; degradation or empty text may still be present. The separate offline reviewer returns exit 0 only for both written checks accepted and declared non-degraded finishing; other accepted finishes may remain holds. Nonempty `SSLKEYLOGFILE` causes refusal before credential read or TLS context creation. The HTTPS path is exactly `/v2/dictate` with no trailing slash; redirects are never followed. The same validated, hash-matched captured bytes are uploaded without reopening the file.

The bounded JSON response parser uses existing narrow HTTP framing rules. Only the two texts, model, language field and degradation field are projected into a local receipt; usage, corrections, request ID and other service metadata are not copied or interpreted. This is not a full service-response schema validator. The receipt digest is computed locally from captured upload bytes, not a provider acknowledgement, independent hearing result, or authentication of the JSON. Identical WAV bytes processed at another time or by another configuration can yield different responses; a caller can misstate any metadata. A digest match does not establish consent, authenticity, chronology, completion of every field, or permission to act.

The exact supplied ASCII credential is checked against the decoded projected response and again against the final serialized receipt before stdout. JSON escaping can recreate a locally permitted literal ASCII marker even when it is absent from decoded text. This is a conservative representation-boundary check, not a claim about actual provider credential syntax, a real credential incident, or detection of all transformed sensitive data. If a collision occurs, withhold the receipt with the fixed refusal; do not retry an already attempted request automatically. Dry previews still do not read a credential.

Offline regression command (from the module directory):

~~~sh
python -B -m unittest discover -s dictate_tests -q
~~~

The tests use only invented written pairs, technical PCM sample bytes, and in-memory mock HTTP responses. They do not call the service, create credentials, play audio, or establish speech accuracy.
