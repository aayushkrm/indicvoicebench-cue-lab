# Optional public fixture tools

These local Python standard-library helpers use fixed, invented examples from Cue Lab. They do not accept arbitrary text, user recordings, batch requests or URLs. The fixture file is pinned by its size and SHA-256; it must be the regular file selected and opened without a direct symbolic link or special file. Detected changes or replacements are rejected before credential access rather than transmitted. The browser UI remains unchanged, local-only and does not use an API key.

## Select one fixture locally

From this directory:

~~~sh
python fixtures.py
~~~

The catalog lists IDs such as clock-a and code-a and the three authored variants. Select one of them. For the advisory and synthesis commands, supply the public model identifier from the current official documentation. Model/voice syntax is checked locally, but availability and compatibility are not proven until a caller explicitly requests the service. The shell variables below are caller-supplied and have no defaults.

## 1. Advisory decision on a fixed written pair

Consult the public [Decisions API guide](https://docs.sarvam.ai/api/token-factory/decisions-api), [Sarvam Prism model documentation](https://docs.sarvam.ai/api/token-factory/models/sarvam-prism), and [endpoint reference](https://docs.sarvam.ai/api-reference/decisions/systemone).

Set DECISION_MODEL to the public Prism model identifier from those docs. Inspect one fixed example and its candidate **without** a request or credential:

~~~sh
python advisory.py --fixture clock-a --variant abstain --model "$DECISION_MODEL"
~~~

To authorize a single request, supply your own key in the documented SARVAM_API_KEY environment variable, and use the full flag:

~~~sh
python advisory.py --fixture clock-a --variant abstain --model "$DECISION_MODEL" --send
~~~

The client submits only the authored reference, stipulated typed field, candidate surface, field type, and one typed decision question. It does not send the candidate's expected variant label or a local decision. It checks the returned answer type, all option probabilities, their approximate sum, highest-probability choice, rescaled confidence and reported token usage. For Decisions responses, fractional JSON numbers are retained as exact decimal values until selected probabilities and confidence pass the finite mathematical range `[0,1]`, preventing an out-of-range literal from becoming valid through binary floating-point rounding; decimal parse failures are refused. The existing approximate sum, rescaled-confidence tolerance, top-probability threshold and ordinary float report are unchanged. This is a local malformed-input safeguard, not exact-decimal calibration or a claim about actual provider output. It displays the top probability and rescaled confidence separately. Its illustrative 0.9 threshold applies to the **top probability**, not the rescaled confidence. Either unresolved/disagreement/low top probability means review is needed; aligned advisory is still an advisory, not an automated acceptance.

The authored variant label is not a newly computed local score. Open the corresponding fixture and variant in Cue Lab to examine its deterministic result. The model receives the stipulated reference field; this is an example of structured advisory triage, not a blinded benchmark or calibration study. No results from the service have been measured by this helper's tests.

## 2. Optional synthesis → transcription → written comparison

Consult the public [REST speech synthesis guide](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/rest-api) for current public model, voice and language choices. Set SYNTHESIS_MODEL and SYNTHESIS_VOICE to compatible documented identifiers. These authored references are English, so en-IN is the appropriate example language. The caller chooses the language from the documented set.

Run the clean [release verifier](../docs/RELEASE_VERIFICATION.md) from the repository root before generating local outputs, then return to `public-fixture-tools/`. The examples below create a fresh owner-private directory outside the verified checkout. If directory creation or the dry preview fails, stop and resolve the error before proceeding. Keep the same shell and external path for the handoff, or use that directory’s explicit absolute path. Choose an existing owner-controlled, writable and searchable local directory that is not symlinked or group/world-writable, and a **new**, unused WAV filename. Do not use a trailing directory separator or terminal dot component. This operation needs POSIX directory descriptor and hardlink support (the client fails safely on unsupported systems/filesystems). Preview locally: no key is read, no request is sent, and no file is created; only the pinned fixture and current output path identity, access permissions and target-absence preflight are checked. This does not create a write-test file or guarantee that later storage and hardlink operations will succeed:

~~~sh
handoff_dir=$(mktemp -d /tmp/cuelab-wav.XXXXXX) && \
  python synthesize.py --fixture clock-a --model "$SYNTHESIS_MODEL" --voice "$SYNTHESIS_VOICE" --language en-IN --output "$handoff_dir/new-example.wav"
~~~

Only if you authorize the request and creation of that one new file, use your documented SARVAM_API_KEY environment variable and the full flag:

~~~sh
python synthesize.py --fixture clock-a --model "$SYNTHESIS_MODEL" --voice "$SYNTHESIS_VOICE" --language en-IN --output "$handoff_dir/new-example.wav" --send
~~~

The request contains the fixed authored reference, the caller's explicit model/voice/language, and a WAV/16 kHz output request. The client validates one bounded base64 response and accepts only canonical mono PCM16 WAV at 16 kHz, 30 seconds or less (a local subset, not a promise of the service output). It writes complete validated bytes to a private temporary name, then atomically creates the selected new filename using an exclusive hardlink. Existing paths, symlinks, observed identity changes and unsupported filesystems fail safely; no overwrite or conversion. A concurrent OS/directory failure can leave a temporary name or a complete output, so inspect the directory before explicitly retrying. The client does not play, convert, repair, or automatically upload the output.

If you obtained that file and authorize a separate transcription request, choose a publicly documented transcription model as described in the [public transcription helper](../public-transcription/README.md). For optional exact-byte lineage, manually copy the SHA-256 reported by the earlier synthesis result into EXPECTED_WAV_SHA256; do not substitute a new hash of a later selected file. First validate locally, then explicitly send if authorized. Run from this same directory using your chosen public transcription model:

~~~sh
python ../public-transcription/transcribe.py "$handoff_dir/new-example.wav" --model "$TRANSCRIPTION_MODEL" --language en-IN --expected-wav-sha256 "$EXPECTED_WAV_SHA256"
python ../public-transcription/transcribe.py "$handoff_dir/new-example.wav" --model "$TRANSCRIPTION_MODEL" --language en-IN --expected-wav-sha256 "$EXPECTED_WAV_SHA256" --send
~~~

The optional digest pin checks the exact validated captured bytes before credential access and refuses a mismatch; omitting it retains the original selected-file behavior. It is not automatic chaining, a proof of earlier authenticity, or a new send authorization. Keep the WAV outside the verified source if you retain it. Manually compare the returned written text to clock-a in the browser lab. This is not an automated evaluation or a claim that the synthesized audio or recognition preserved meaning. The advisory tool above is limited to existing authored candidate variants, not an automatic judge of the returned transcript. These helpers do not change the public UI, local fixture labels, or source files. No playback or generated audio is distributed with this source.

## 3. Optional fixed translation → separately stipulated literal token

[Review retained literal digits after translation](TRANSLATION.md). Preview one exact invented code-a request for public Mayura in either declared numeral format, optionally authorize one request, and independently select the complete corresponding token for the separate local digit comparator. There is no automatic extraction or translation quality judgment.

## Safeguards and testing

- Local preflight is default. Each sending helper requires the exact --send option; shortened options, free-form text and endpoint overrides are rejected. Credential read happens only after selections, request and (for synthesis) output preflight validate. There is one fixed HTTPS endpoint per helper, no redirect following, retries, logs of remote error text, or implicit model defaults. Translation uses one explicitly pinned public model, while the advisory and synthesis helpers require their documented model-selection flags.
- For a send, the runtime must leave `SSLKEYLOGFILE` unset or empty. In ordinary environment-honoring Python, the default SSL context can enable TLS key logging (see the [Python 3.12](https://docs.python.org/3.12/library/ssl.html#ssl.create_default_context) and [3.13](https://docs.python.org/3.13/library/ssl.html#ssl.create_default_context) documentation). A nonempty setting is refused after send consent, before the client reads the key, and also at direct transport entry before TLS context construction. The fixed error does not echo its value. The client does not change the environment or the default certificate and hostname verification settings. Dry previews remain local and do not construct a TLS context. Use a trusted runtime and process environment; this safeguard is not a general guarantee against sensitive logging, hostile in-process changes or other runtime modifications.
- Client byte caps, 60-second socket-operation timeout (not a total request deadline), typed JSON validation and exclusive output are local safeguards. They are not a claim of production security or of live endpoint behavior. Real model/voice access, output format and service responses have not been exercised by these tests.
- The intentionally narrow local HTTP response subset accepts a single `application/json` Content-Type (optionally an explicit UTF-8 charset), ordinary Content-Length or ordinary chunked framing, and identity/no Content-Encoding. Actual duplicate framing/media fields, conflicting length/coding, unsupported parameters and malformed delimiters are refused. The helper also refuses any observed standard-library `HTTPMessage.defects` (or missing defect metadata) before reading the body, because the parser may omit malformed lines and expose only the remaining fields. This checks parser-reported defects, not complete raw-wire validation; tolerated syntax may not be reported. See [RFC 9112 §5.1](https://www.rfc-editor.org/rfc/rfc9112.html#section-5.1) and [Python parser defect documentation](https://docs.python.org/3/library/email.errors.html). The bounded chunk reader checks exact hexadecimal size lines and CRLF data/final terminators on the already-open body stream, caps decoded bytes, metadata and count, and refuses chunk extensions and nonempty trailers (valid HTTP may use them). Close-delimited JSON remains supported, but EOF alone cannot independently distinguish complete delivery from interruption. See [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#section-8.3) and [RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html#section-7.1). This is not a full HTTP parser or proof of provider behavior.
- For these advisory and synthesis JSON reports, a complete stdout write is required for exit 0. Unavailable or incomplete report output returns local exit 3, with a fixed best-effort diagnostic and no automatic retry. An already completed request may have been sent. A synthesis report failure can leave the complete exclusive WAV in the selected directory; inspect it before any explicit retry. The client never removes the published WAV to recover a missing receipt. Discard any partial report or report from a nonzero exit; without the original successful synthesis digest receipt, do not claim the optional exact-byte lineage handoff. This checks local report emission, not downstream receipt or service/audio quality.
- The credential stays outside source/commands and browser; it is read from the documented environment variable. Local preview does not echo model or voice parameter values. Outputs include only validated fields, and unexpected sensitive text is withheld.
- Use Python 3 with its standard library. Run tests with the inherited `SSLKEYLOGFILE` unset or empty. Dedicated tests use only a synthetic isolated setting and verify refusal before the credential reader and connection/context factories, unchanged temporary-path contents, unaffected dry previews, and normal verified mock transport for unset/empty controls. No TLS handshake or session-secret logging is exercised. The test suite replaces the HTTPS constructor with a network-forbidden sentinel and supplies mock connections. In-memory scripted bytes test the standard-library HTTP header parser and bounded local chunk reader without a server. The standalone HTTP-body helper is identical to the transcription copy. Structural WAV validation fixtures contain only technical byte structures, not recorded or generated speech.

~~~sh
python -m unittest discover -s tests -v
python -S -B -E -m unittest discover -s translation_preview_tests -q
~~~

The historical QA.json retains its earlier source digests and original 42-method fixture-tool receipt. The current 49-method suite adds exact Decision numeric-literal range and direct/default decoding compatibility checks, plus five checked report-output methods for advisory and synthesis (actual dry and one-shot mocked subprocesses, short writes, explicit streams, diagnostics and the sensitive-output guard); the current documentation also describes the external output location and the transcription client’s separate optional pin. Current source verification uses the exact current manifests. This source is a fixed synthetic workflow illustration, not measured speech or model performance evidence. No live request, private model configuration, audio playback, or automatic adjudication result is bundled.

For a separate fixed-document transport with no arbitrary input documents or automatic polling, see [Document AI Extract](DOCUMENT-EXTRACT.md). It is mock-tested only and captures private source metadata for later independent review, not a field verifier.
