# Optional public transcription client

A small, separate Python command-line example of the documented speech-to-text REST API. It contains no recordings, measured results, model defaults, or private configuration.

The public [transcription reference](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) and [REST guide](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api) describe the HTTPS endpoint, multipart audio input, authentication header, short-clip limit and a transcript response. Consult those pages for currently available public model and language choices. This example intentionally supports only canonical mono PCM16 WAV at 8 or 16 kHz, at most 30 seconds, with no extra WAV metadata. That is a local client restriction, not a claim that the service rejects all other formats.

## Local use

Requires modern Python, with the standard library only. Select audio you own or are authorized to share. Supply a regular file path, not one ending in a directory separator or terminal dot component. The following validates one file locally without accessing a key or sending anything. Replace the quoted placeholder with a public model identifier and version from the public reference.

~~~sh
python transcribe.py chosen.wav --model "PUBLIC_MODEL:VERSION"
~~~

The public guide documents the SARVAM_API_KEY environment variable; supply your own key there, not in source or command arguments. The client reads it only after validation and explicit consent. To authorize one upload of the selected clip, supply the exact `--send` flag. Abbreviated options are not accepted:

~~~sh
python transcribe.py chosen.wav --model "PUBLIC_MODEL:VERSION" --send
~~~

For an optional byte-level handoff check, manually copy the earlier independently known SHA-256 (for example the synthesis helper's reported digest) into EXPECTED_WAV_SHA256. The digest is exactly 64 lowercase hexadecimal characters; no normalization or duplicate pin flag is accepted. With a trusted earlier digest, use:

~~~sh
python transcribe.py chosen.wav --model "PUBLIC_MODEL:VERSION" --expected-wav-sha256 "$EXPECTED_WAV_SHA256"
python transcribe.py chosen.wav --model "PUBLIC_MODEL:VERSION" --expected-wav-sha256 "$EXPECTED_WAV_SHA256" --send
~~~

The pin is optional and CLI-only. Its syntax is checked before reading the selected file; a valid pin is compared with SHA-256 of the exact bounded, validated WAV bytes already captured in memory, before any credential access or connection. A mismatch refuses without echoing either digest or path, in both dry and send modes. Without the flag, selected-file behavior is unchanged. This does not automatically chain requests, authenticate an earlier artifact, or prove future on-disk identity, consent, speech quality or general security. A direct programmatic caller of `transcribe_once` can separately verify the raw bytes it supplies; the function's signature is unchanged. A matching pin never grants send consent or bypasses existing validation.

The optional language argument supplies a documented language code. If omitted, the service's documented detection behavior applies. This client fixes the operation to standard transcription, requires the model explicitly and sends the original WAV bytes with a generic filename. It checks the selected regular file's identity and metadata before/after bounded reading and keeps the validated bytes in memory; detected file changes cause abstention from sending. This is a local safeguard, not a guarantee against all concurrent filesystem activity. It returns the transcript, and language code if present, as reversible JSON on stdout. No automatic file output, log, retry, redirect, audio conversion or arbitrary URL. The exact supplied ASCII key is also checked against the selected WAV bytes before connecting; an exact match is refused rather than placing the credential in the multipart body. This is a byte sentinel safeguard, not an inspection of speech or a general sensitive-content detector. The local socket timeout, bounded response, and response framing/encoding checks are client safeguards, not service guarantees. The socket timeout is not an overall request deadline.

The local HTTP subset accepts one `application/json` Content-Type (optionally an explicit UTF-8 charset), one ordinary Content-Length or ordinary chunked framing, and identity/no Content-Encoding. Actual duplicate framing/media fields, conflicting length/coding, unsupported parameters and malformed delimiters are refused. The helper also refuses any observed standard-library `HTTPMessage.defects` (or missing defect metadata) before reading the body, because the parser may omit malformed lines and expose only the remaining fields. This checks parser-reported defects, not complete raw-wire validation; tolerated syntax may not be reported. See [RFC 9112 §5.1](https://www.rfc-editor.org/rfc/rfc9112.html#section-5.1) and [Python parser defect documentation](https://docs.python.org/3/library/email.errors.html). The chunk reader uses only the already-open body stream, requires hexadecimal sizes and exact CRLF boundaries including the final zero-chunk terminator, and caps decoded bytes, size-line length, chunk count and framing metadata. It deliberately refuses chunk extensions and nonempty trailers even though valid HTTP can use them. Close-delimited JSON remains supported; EOF alone cannot independently distinguish a complete response from an interrupted connection. This is a narrow local safeguard informed by [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#section-8.3) and [RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html#section-7.1), not full HTTP conformance or a claim about actual service framing.

For a send, the runtime must leave `SSLKEYLOGFILE` unset or empty. In ordinary environment-honoring Python, the default SSL context can enable TLS key logging (see the [Python 3.12](https://docs.python.org/3.12/library/ssl.html#ssl.create_default_context) and [3.13](https://docs.python.org/3.13/library/ssl.html#ssl.create_default_context) documentation). A nonempty setting is refused after send consent, before the client reads the key, and also at direct transport entry before TLS context construction. The fixed error does not echo its value. The client does not change the environment or the default certificate and hostname verification settings. Dry previews remain local and do not construct a TLS context. Use a trusted runtime and process environment; this safeguard is not a general guarantee against sensitive logging, hostile in-process changes or other runtime modifications.

## Verify offline

~~~sh
python -m unittest discover -s tests -v
~~~

Run tests with the inherited `SSLKEYLOGFILE` unset or empty. Dedicated tests use only a synthetic isolated setting and verify refusal before the credential reader and connection/context factories, unchanged temporary-path contents, unaffected dry preview, and normal verified mock transport for unset/empty controls. No TLS handshake or session-secret logging is exercised. Every request/response test uses a mocked connection; additional cases exercise the actual Python HTTP header parser and bounded local chunk reader using in-memory scripted bytes, not a server. A technical byte sentinel reproduces an exact key-in-WAV match and verifies refusal before a connection. Audio-validation tests use technical RIFF byte structures with zero sample bytes or byte sentinels; no recording or generated speech is distributed. No actual service response, account access, or measured recognition performance is asserted. A wired API integration is not evidence of a successful live run. The historical QA.json records the original 32-method pre-pin receipt, including the earlier source and README digests. The current 35-method suite preserves those original methods and adds three optional-pin methods, including 35 predeclared invented cases, actual dry CLI checks and the unchanged behavior of repeated older flags. No real request, audio playback or measured result is asserted. Current source verification uses the exact current root and nested manifests. This standalone source is under review; a repository-wide license has not been selected.
