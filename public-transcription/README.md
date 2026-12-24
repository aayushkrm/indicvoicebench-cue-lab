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

The optional language argument supplies a documented language code. If omitted, the service's documented detection behavior applies. This client fixes the operation to standard transcription, requires the model explicitly and sends the original WAV bytes with a generic filename. It checks the selected regular file's identity and metadata before/after bounded reading and keeps the validated bytes in memory; detected file changes cause abstention from sending. This is a local safeguard, not a guarantee against all concurrent filesystem activity. It returns the transcript, and language code if present, as reversible JSON on stdout. No automatic file output, log, retry, redirect, audio conversion or arbitrary URL. The local socket timeout, bounded response, and response framing/encoding checks are client safeguards, not service guarantees. The socket timeout is not an overall request deadline.

## Verify offline

~~~sh
python -m unittest discover -s tests -v
~~~

Every request/response test uses a mocked connection; additional cases exercise the actual Python HTTP response parser using in-memory scripted bytes, not a server. Audio-validation tests use technical RIFF byte structures with zero sample bytes or byte sentinels; no recording or generated speech is distributed. No actual service response, account access, or measured recognition performance is asserted. A wired API integration is not evidence of a successful live run. This standalone source is under review; a repository-wide license has not been selected.
