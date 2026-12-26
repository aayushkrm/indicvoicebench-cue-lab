# Review retained literal digits after optional fixed-fixture translation

This narrowly scoped companion to Cue Lab tests a practical question: if a translation changes the numeral script, did **one explicitly selected literal identifier token** retain its exact digit sequence? It is not a sentence translator for arbitrary text, an automatic identifier extractor, a linguistic evaluator, or a score for a model/language pair.

## 1. Select the requested digit representation

Public contract: [Mayura model guide](https://docs.sarvam.ai/api/api-guides-tutorials/models/mayura) and [REST translation reference](https://docs.sarvam.ai/api-reference/text/translate-text). The selected body is pinned to the existing invented code-a sentence (30 characters), explicit public `mayura:v1`, en-IN → hi-IN, formal mode and one explicit `numerals_format`: international or native. No other input, endpoint, model, language, mode or output-script parameter can be selected. The two formats isolate the requested numeral representation; the provider's general output-script setting is not selected. The official Mayura limit is 1,000 characters, not a local client limit inferred from these tests.

Run the [offline verifier](../docs/RELEASE_VERIFICATION.md) from the root of a trusted clean checkout. Then inspect both choices from this directory; neither command reads a credential, constructs a TLS context, creates a file, or sends a request:

~~~sh
python -S -B -E translation_preview.py --numerals-format international
python -S -B -E translation_preview.py --numerals-format native
~~~

Each JSON preview identifies the invented fixture, the exact request fields, character count, and SHA-256 of the compact JSON request body that would be sent. It also declares the corresponding expected digit alphabet for later manual review: ASCII for international and Devanagari for Hindi native. These are the requested representations for this one fixed target and not detected output properties. The caller must independently verify and explicitly select the comparator alphabet; neither a language nor a numeral setting establishes an observed token. Unicode [CLDR numbering-system guidance](https://cldr.unicode.org/translation/core-data/numbering-systems) distinguishes default, native and traditional numbering systems, so we make no broader language-to-alphabet inference.

## 2. Optionally authorize exactly one request

Use only your own authorized account following its current limits and the public documentation. See [pricing and credits](https://docs.sarvam.ai/api/getting-started/pricing): as documented when this local fixture was prepared, pay-as-you-go translation was ₹2 per 1,000 characters excluding GST and rounded to the character. At that rate, a 30-character request is a nominal ₹0.06 before GST; two separately authorized requests total ₹0.12. This is arithmetic from a published rate, not an account-specific quote, a guarantee of billing, or a measured charge.

Only after reviewing the selected request, if you explicitly authorize that one request, supply the credential through the existing documented environment variable `SARVAM_API_KEY` and choose the matching full command below. These are two alternatives. Each invocation independently requires consent; there is no batch, retry or automatic second request.

~~~sh
python -S -B -E translation_preview.py --numerals-format international --send
python -S -B -E translation_preview.py --numerals-format native --send
~~~

The request goes to the same fixed HTTPS host as the other public fixture helpers, with a new exact `/translate` path and 16 KiB local response cap. The shared transport independently refuses a translation payload that differs from the frozen fixture. Exact argument order is required as shown; no duplicate, abbreviated or alternate parameters, URLs, text, file/output path, stdin, or key argument. The key is read only after the pinned fixture, exact selection, bounded JSON and inherited SSL key-log setting are checked. Nonempty `SSLKEYLOGFILE` refuses the opt-in request before credential access. Existing verified TLS context, 60-second socket-operation timeout, no redirects or retries, and narrow JSON/framing safeguards are shared with the existing helpers; see their [safeguards](README.md#safeguards-and-testing).

The local response subset checks status, bounded JSON, exact documented fields (nullable nonempty printable request ID within a local bound, translated text, exact en-IN source metadata), and nonempty bounded translated text without C0/C1 controls or ill-formed surrogates. It does not validate Hindi language, Unicode display semantics, sentence meaning or that the requested digits were emitted. Arbitrary remote errors and request IDs are withheld; only the selected translated text and source metadata are shown, with literal credential-echo guards on decoded and serialized output. This is a conservative structural subset, not the complete provider response contract or production security certification. The CLI writes one newline-terminated ASCII JSON report. The shared checked emitter also requires caller-supplied or redirected text streams to accept the entire report in one write and flush successfully. Missing or disconnected stdout, short or closed streams, or a failed write/flush return exit 3 with a fixed best-effort diagnostic, not a retry. Discard a partial report or any report from a nonzero run, even if a failed flush leaves complete-looking JSON. An opt-in request may already have been processed; do not infer from a missing report that it can safely be repeated.

## 3. Separately review the corresponding literal token

In the translated text, a reviewer must independently establish whether the same identifier context is present and select one complete literal token. If multiple tokens, a changed relation, absent identifier, uncertain correspondence, incorrect script or unsupported shape prevent selection, stop and document that unresolved condition. Never remove digits, normalize, combine tokens or convert to an integer. The separate [token comparator](../literal-digits/README.md) only compares the two submitted sequences under the declared alphabets. These are **authored local examples** with stipulated tokens, not provider outputs or automatically extracted candidates. From this directory:

~~~sh
printf '%s\n' '0048' '००४८' | python -I -S -B ../literal-digits/compare_tokens.py --reference-digits ascii --candidate-digits devanagari
printf '%s\n' '0048' '४८' | python -I -S -B ../literal-digits/compare_tokens.py --reference-digits ascii --candidate-digits devanagari
printf '%s\n' '0048' '०0४८' | python -I -S -B ../literal-digits/compare_tokens.py --reference-digits ascii --candidate-digits devanagari
~~~

The examples accept equal digits, reject the shorter sequence, and abstain for mixed alphabets respectively. Exit codes 0/10/11 describe **only the supplied tokens**; an accept cannot establish that the surrounding translated request is correct, safe or usable. For international format, use `--candidate-digits ascii`. If local token review cannot proceed, keep the translation unverified; the translation helper cannot turn an unresolved example into an acceptance.

### Optional source-bound review

For a successfully delivered code-a translation response report (complete JSON, exit 0), independently retain the complete decoded `translation.translated_text` field as exact UTF-8 bytes and its full-line SHA-256 at capture, before manually selecting the corresponding complete literal identifier. Use those bytes, not the ASCII JSON escapes or the request-body digest `request_preview.json_sha256`. Keep the original bytes, digest, independently stipulated reference `0048` and zero-based half-open UTF-8 byte offsets private. Do not repair or re-pin a stale line, infer the candidate alphabet from the requested numeral format, or use a partial or nonzero translation-helper report.

Follow [the written-only source-bound terminal walkthrough](../literal-digits/README-SOURCE-BOUND.md#terminal-walkthrough); from this directory run `python -I -S -B ../literal-digits/source_bound_literal.py` with the exact seven private stdin records. It makes no provider request, verifies byte consistency rather than authenticity or context, and both source/span-verified nested Accept/Reject/Abstain results and holds return exit 11 (review required). Matching digits never authorize action. The existing [manual Playground recording](https://github.com/aayushkrm/indicvoicebench-cue-lab/tree/ce672417b26e7986fca6695793f55876dd4e2842/checkpoint-2) is a distinct invented badge input and earlier v1 local check, not execution of this code-a helper or the new v2 CLI. The linked local terminal controls are independently invented, not provider outputs.

## Verification scope

~~~sh
python -S -B -E -m unittest discover -s translation_preview_tests -q
~~~

Eleven grouped methods check actual documented preview commands, missing/disconnected standard output and a short write after one mocked request, explicit caller-stream full/short/closed/write/flush failures in preview and one-shot mock-send paths, the opt-in entry point through fake HTTPS transport, exact wire body/context/credential boundaries, error/framing/cap/closure/refusal behavior, and eight deliberately constructed mock written surfaces (four per numeral format). Tests independently stipulate each corresponding token for the existing literal comparator. No real API, account access, key, network connection, translation-quality result or language coverage is exercised by these checks. A future real provider trial needs separate authorization and independent review. This tool neither changes the browser UI nor computes leaderboard or working-language claims.
