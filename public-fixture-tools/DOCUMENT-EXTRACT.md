# Optional Document AI Extract transport for one invented fixture

The [Extract API](https://docs.sarvam.ai/api-reference/doc-ai/job/extract) obtains structured fields asynchronously. Its [JSON result guide](https://docs.sarvam.ai/doc-ai/extract/response-format) distinguishes extracted values from confidence and source-location metadata. This separate optional client is only a way to **capture** that bounded response for independent review. It does not evaluate field correctness, source boxes, confidence, the PDF, speech or translation. It has no demonstrated live service success; all transport checks here are local/fake-only.

## Preview one exact fixture

From the repository root, verify the clean release using the [offline verifier](../docs/RELEASE_VERIFICATION.md), then enter this directory and run:

~~~sh
python -S -B -E document_extract.py submit
~~~

There are no arbitrary document, URL, schema, model, instructions or upload-ID inputs. The command can submit only the shipped invented one-page [PDF](docai-fixture/synthetic-pickup-order.pdf) and [schema](docai-fixture/schema.json). Their fixed raw bytes (PDF 2,449 bytes, SHA-256 `812cfeb0bd62cd09d6eb43a7a7b044353e2b21f7cb7625f629c6fba9924a59ea`; schema 773 bytes, SHA-256 `726196e6ad3ed72cc191131c39bea43dd62d030775e763b83ed1b1d45a84cfa5`) are independently read and checked before any credential or request. The schema asks for the literal printed pickup code, collection date/time, fee, and absent backup code. It does not supply their values. This is not a real reservation.

The preview reports only the exact fixture identity and fixed options. It does not read a credential, create an output directory or file, or send a request. The future upload is one multipart POST to the fixed HTTPS path `/doc-ai/v1/job/extract` with the exact captured PDF, exact inline schema JSON string, basic mode, explicit English `en-IN`, `sarvam-vision-v1`, JSON output and explicit `auto_orient=true` (see [configuration](https://docs.sarvam.ai/doc-ai/extract/configuration)). These are this helper's intended request fields, not observed provider settings. No source URL, generated schema, saved config, user document or automatic correction. The actual request is not authorized by the dry command.

## One explicit future request at a time

Check current documented access, [pricing](https://docs.sarvam.ai/api/getting-started/pricing) and your own authorization before using the client. The published basic Extract price at implementation was ₹1 per page excluding GST, so the one-page fixture is nominally ₹1 pre-tax; this is not a measured charge or guarantee. Existing authorized credentials must be supplied securely through `SARVAM_API_KEY`; never paste a key into commands or source.

Only if you independently authorize creation of **one** job, create a fresh external owner-only capture directory, using a POSIX shell:

~~~sh
capture_dir=$(mktemp -d /tmp/cuelab-extract.XXXXXX) || exit 1
python -S -B -E document_extract.py submit --send --capture-dir "$capture_dir"
~~~

The explicit send reserves two fixed exclusive owner-only files in the chosen empty mode-0700 directory before reading the credential. The directory must be outside the source checkout, and the final directory must not be a symlink. The client never overwrites an existing file or writes to the source checkout. It checks observed file identity and output directory consistency, relying on trusted checkout ancestors and local environment, not guaranteeing security against malicious local software, filesystem mutation or crashing writes. A refusal or uncertain operation can leave empty/partial reserved files. Do not retry automatically: a job may have been created even if the response or local capture failed.

A valid 201 pending submission returns `JOB_CREATED_PENDING` and **exit 11 (hold)** with hashes for the captured response. The job ID stays in the private response, not the terminal summary. No automatic status query follows. The caller must independently verify the exact job ID from an authorized fixture job, not guess, enumerate or fetch other people's jobs or other documents.

For a separate status check, set `known_job_id` privately to that exact independently known job ID from your authorized fixture workflow (do not put actual identifiers in shared shell history). The client deliberately accepts only a lowercase UUID or YYYYMMDD_UUID path shape, matching documented examples; it does not claim support for every service-generated ID. No arbitrary path, endpoint, query, URL or model selection.

~~~sh
python -S -B -E document_extract.py status --job-id "$known_job_id"
~~~

Only if separately authorized to issue **one** status request, use a fresh directory:

~~~sh
status_dir=$(mktemp -d /tmp/cuelab-extract-status.XXXXXX) || exit 1
python -S -B -E document_extract.py status --job-id "$known_job_id" --send --capture-dir "$status_dir"
~~~

The client issues exactly one GET to the fixed [job status endpoint](https://docs.sarvam.ai/api-reference/doc-ai/job/status), checking exact returned job ID, declared Extract pipeline and known status. A response declaring completion yields `STATUS_COMPLETED_REPORTED` (exit 0, transport/status only); other documented job states are `HOLD_JOB_STATE` (exit 11). No polling and no automatic result fetch. A completed declaration is not verified field or source evidence.

Only after independently establishing that you may fetch results for this authorized exact job, preview the separate fetch:

~~~sh
python -S -B -E document_extract.py results --job-id "$known_job_id"
~~~

If you independently authorize **one** result request, reserve a new capture directory:

~~~sh
result_dir=$(mktemp -d /tmp/cuelab-extract-results.XXXXXX) || exit 1
python -S -B -E document_extract.py results --job-id "$known_job_id" --send --capture-dir "$result_dir"
~~~

The GET path is the fixed [results endpoint](https://docs.sarvam.ai/api-reference/doc-ai/job/results) with `?format=json`. The client checks only response identity, declared Extract type and known terminal status. It captures the bounded JSON object unchanged rather than interpreting/confidently selecting fields. Even a declared completed result returns `RESULT_CAPTURED_REVIEW_REQUIRED` (exit 11). The documented 409 `RESULTS_NOT_READY` response is separately `HOLD_RESULTS_NOT_READY` (exit 11); that response need not contain a returned job ID; an explicitly returned ID must match the requested ID. No retries, automatic submissions, output download URLs, or external redirects. The optional helper is not a full provider schema validator and its limited status handling is not a job manager.

## What is captured, and what is not

The only successful-response files are `response.wire` and `response.json` in the explicitly chosen private directory. The first is the exact response entity body **after HTTP transfer framing removal** (not network packets or chunk delimiters); the second is exact uncompressed UTF-8 JSON bytes, not reserialized values. With identity encoding the files match. The [official troubleshooting guide](https://docs.sarvam.ai/doc-ai/resources/troubleshooting) documents gzip on results; the local client accepts ordinary identity or one complete gzip member with separate 256 KiB received and decoded caps, and only the documented JSON media type (ordinary application/json with optional UTF-8 charset). Independent reviewers may reject smaller inputs: a 128 KiB inner-result review profile must refuse larger captures, not truncate them or promote them to verified evidence. It rejects unsupported framing, duplicate/defective framing headers, extension/trailer chunk forms, truncated/oversized/concatenated gzip or invalid JSON, duplicate decoded keys, invalid scalar text, disallowed number forms, literal credential echo and unexpected identity/status. Close-delimited HTTP JSON uses EOF and strict JSON parsing, which does not independently prove complete delivery. No arbitrary error body is printed or captured as a successful response.

The console prints only an operation/status transport summary, explicit declared job fingerprint for GETs, HTTP status, encoding and captured byte counts/hashes. It does not print raw documents, source boxes, values, job IDs or credentials. Capture files and even digest fingerprints may be sensitive; keep them private and outside the source checkout. Compare file hashes against the summary before use. The operator must independently preserve the intended PDF identity, schema, job ID and authorization. A job ID, reported status, matching filename, confidence or coordinate does not establish that a provider actually read the expected file or that the extracted field is correct. The client cannot authenticate metadata, a manually edited playground output or a response from another run. No extracted value is automatically accepted.

The upload and two GET operations each use the fixed HTTPS host and verified TLS, a 60-second socket-operation timeout (not an end-to-end deadline), no redirects or retries, and refusal on inherited nonempty `SSLKEYLOGFILE` before credential access. Local fixture validation, file identity, framing, gzip, JSON, capture and response-shape failures refuse (exit 2) or report local output failure (exit 3); hold/operational outcomes are not field decisions. Use a fresh directory for each separately authorized operation. No data from actual solutions, UI captures, private documents, API keys or provider results is shipped here.

Offline tests from this directory:

~~~sh
python -S -B -E -m unittest discover -s docai_transport_tests -q
~~~

The grouped tests use only the exact invented fixture, local dry CLI and mock HTTP responses: multipart bytes, transport endpoint/headers, ordinary gzip/chunk framing and bounds, private capture identity/exclusive creation, job status/identity/refusal, no redirects and no real key or network. They do not prove availability, pricing, source correctness, or actual Document AI model behavior.
