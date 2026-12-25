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

The optional language argument supplies a documented language code. If omitted, the service's documented detection behavior applies. This client fixes the operation to standard transcription, requires the model explicitly and sends the original WAV bytes with a generic filename. It checks the selected regular file's identity and metadata before/after bounded reading and keeps the validated bytes in memory; detected file changes cause abstention from sending. This is a local safeguard, not a guarantee against all concurrent filesystem activity. It returns the transcript, and language code if present, as reversible JSON on stdout. No automatic file output, log, retry, redirect, audio conversion or arbitrary URL. The exact supplied ASCII key is also checked against the selected WAV bytes before connecting; an exact match is refused rather than placing the credential in the multipart body. This is a byte sentinel safeguard, not an inspection of speech or a general sensitive-content detector. The local socket timeout, bounded response, and response framing/encoding checks are client safeguards, not service guarantees. The socket timeout is not an overall request deadline.

The local HTTP subset accepts one `application/json` Content-Type (optionally an explicit UTF-8 charset), one ordinary Content-Length or ordinary chunked framing, and identity/no Content-Encoding. Actual duplicate framing/media fields, conflicting length/coding, unsupported parameters and malformed delimiters are refused. The helper also refuses any observed standard-library `HTTPMessage.defects` (or missing defect metadata) before reading the body, because the parser may omit malformed lines and expose only the remaining fields. This checks parser-reported defects, not complete raw-wire validation; tolerated syntax may not be reported. See [RFC 9112 §5.1](https://www.rfc-editor.org/rfc/rfc9112.html#section-5.1) and [Python parser defect documentation](https://docs.python.org/3/library/email.errors.html). The chunk reader uses only the already-open body stream, requires hexadecimal sizes and exact CRLF boundaries including the final zero-chunk terminator, and caps decoded bytes, size-line length, chunk count and framing metadata. It deliberately refuses chunk extensions and nonempty trailers even though valid HTTP can use them. Close-delimited JSON remains supported; EOF alone cannot independently distinguish a complete response from an interrupted connection. This is a narrow local safeguard informed by [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#section-8.3) and [RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html#section-7.1), not full HTTP conformance or a claim about actual service framing.

## Verify offline

~~~sh
python -m unittest discover -s tests -v
~~~

Every request/response test uses a mocked connection; additional cases exercise the actual Python HTTP header parser and bounded local chunk reader using in-memory scripted bytes, not a server. A technical byte sentinel reproduces an exact key-in-WAV match and verifies refusal before a connection. Audio-validation tests use technical RIFF byte structures with zero sample bytes or byte sentinels; no recording or generated speech is distributed. No actual service response, account access, or measured recognition performance is asserted. A wired API integration is not evidence of a successful live run. This standalone source is under review; a repository-wide license has not been selected.
