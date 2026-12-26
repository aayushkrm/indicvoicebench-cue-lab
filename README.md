# IndicVoiceBench · Cue Lab

**Keep a critical written value intact, or abstain when it cannot be resolved.** A time can change notation without changing meaning; a literal code cannot safely lose leading zeroes. Cue Lab makes that distinction inspectable with a decision and reason trace.

**[Try live](https://aayushkrm.github.io/indicvoicebench-cue-lab/)** · **[Local draft handoff](field-batch/README-LOCAL-HANDOFF.md)** · **[Five-case source walkthrough](document-source-review/README.md#five-case-offline-walkthrough)** · **[Three-case written gate](#run-a-local-change-review)** · **[Offline verification](#verify-the-release-in-one-offline-command)** · [Python routes](#use-in-python)

> **Evidence boundary:** The public browser runs six invented time/code examples locally. INR, tagged Hindi clock and civil-date comparators are separate offline Python modules, not browser features. Optional public API clients are mock-tested; this source contains no recorded speech, model responses, measured model quality or human listening observations.

**Separate manual product observation:** [Checkpoint 2 recording and caption](https://github.com/aayushkrm/indicvoicebench-cue-lab/tree/ce672417b26e7986fca6695793f55876dd4e2842/checkpoint-2). One invented badge-code sentence was translated into Hindi by public Sarvam Mayura v1 in the official Indus Playground. The sole code field (`007361`) was manually selected by label; the unchanged local literal comparator returned `ACCEPT` with explicitly declared ASCII/ASCII digit alphabets. The 15-second silent terminal recording shows the local check of that prior UI result, not a live REST call. This single observation on an invented input does not establish speech, language coverage or model quality; programmatic helpers remain mock-tested, and no model response is embedded in this source. The recording uses the original v1 local check; the [source-bound terminal review](literal-digits/README-SOURCE-BOUND.md#terminal-walkthrough) calls the separate written-only v2 adapter with an independently retained full-line digest and exact byte offsets.

## A 60-second walkthrough

**1. Browser: three written decisions.** Open the [live demo](https://aayushkrm.github.io/indicvoicebench-cue-lab/) or `index.html` from a trusted local copy.

- **Accept:** In *Gallery shutters*, choose **Equivalent surface**. `21:46` and `9:46 PM` resolve to the same clock minute.
- **Abstain:** Choose **Ambiguous case**. Bare `9:46` does not determine which half of the day.
- **Reject:** In *Parcel locker*, choose **Different value**. The literal code `0048` is not `48`. Replay the explanation to inspect the reason trace.

In *Ticket kiosk*, each of the three variants changes just one of six raw whitespace tokens (punctuation retained), yet yields a different decision. This is a constructed edit-count contrast, not measured speech WER. The [separate edit-size audit](docs/EDIT-SIZE-AUDIT.md) replays 374 existing written controls and finds exact Accept/Reject ratio collisions in each of five cohorts, with no pooled performance or speech claim. The [atomic-variant audit](docs/ATOMIC-VARIANT-AUDIT.md) separately demonstrates why independently reviewed order/cycle tags and complete written bodies must retain their correlation.

**2. Actual local state: [fixed reminder draft handoff](field-batch/README-LOCAL-HANDOFF.md#try-it).** The [reusable local adapter](field-batch/README-REVIEWED-REMINDER.md) extends the same narrow workflow to independently stipulated values in a caller-owned SQLite database. From a trusted verified checkout, run the same invented fee/time/date task in preview and then with separate local consent.

The two fixed written clock forms `5:42` and `5:42 pm` differ by just three ASCII bytes (` pm`); the fee and date lines are identical. In the declared h12 context, the bare clock abstains while the explicit daypart retains the intended minute. This is a constructed contrast, not an automatic repair or a speech result.

~~~sh
python -I -S -B field-batch/local_reminder_handoff.py
python -I -S -B field-batch/local_reminder_handoff.py --commit-demo-local-draft
~~~

Starting from an empty outbox, the preview, rejected/ambiguous/stale inputs and an accepted draft without local consent leave **0 → 0** action rows. The eligible, separately opted-in draft creates one real temporary SQLite row (**0 → 1**), verified across close/reopen within this run. Exact replay, a conflicting artifact and a later rejected change leave **1 → 1**. The private temporary database is removed; nothing is sent, booked or paid.

**Separate optional examples:** [five-case document-source review](document-source-review/README.md#five-case-offline-walkthrough) · [mixed singleton-word readback](literal-digits/README-WORD-READBACK.md#try-it-locally). Browser **Workflow** illustrates optional public API helpers, each separately opted in and mock-tested only in this release; selecting a stage never sends a request. None of the written or SQLite walkthroughs invokes a provider.

## Run a local change review

From the trusted repository root with Python, run the [fixed voice-workflow recipe](field-batch/README-VOICE-PIPELINE.md). It executes the actual local gate on three invented, complete written tasks (fee, schedule time, enrollment date). No service account, audio, network or model output is needed.

~~~sh
python -I -S -B field-batch/voice_pipeline_recipe.py
~~~

| Constructed task | Accept / Reject / Abstain | Gate exit and outcome |
|---|---|---|
| All retained | 3 / 0 / 0 | 0 · All written checks accepted |
| Changed fee + unresolved clock | 1 / 1 / 1 | 10 · Block proposed rejection |
| Unresolved clock only | 2 / 0 / 1 | 11 · Review proposed abstention |

The recipe also demonstrates three holds **before** any gate call: missing required date, no available final, and an unbound final. These are handwritten projections and caller-side prerequisites, not actual recognition events. The recipe exits 0 when its fixed checks pass; that is separate from the underlying gate exits. No check authorizes a real send or action.

**Call the written gate over actual local HTTP:** the [one-shot loopback review tool](field-batch/README-LOOPBACK-REVIEW.md) accepts three explicit written candidate lines for one fixed invented intent and returns only A/R/U states with no action authority. Run the three-request demo or make one same-computer POST; no external endpoint, provider or configured agent.

**Next: [bind the exact script and selected lines](field-batch/README-BOUND-REVIEW.md).** The runnable example checks full UTF-8 snapshot and complete-line byte-span digests before one unchanged gate call, then demonstrates refusal of a stale span pin. It does not extract arbitrary fields, establish whole-script meaning or verify omitted requirements.

**Document source before written review.** From the same trusted root, run the [fixed pickup-slip walkthrough](document-source-review/README.md#five-case-offline-walkthrough):

~~~sh
python -I -S -B document-source-review/source_walkthrough.py
~~~

Five invented cases call the actual local document reviewer. A matching visible code still holds without annotations; the correct code in a wrong declared region holds; losing leading zeros rejects when source metadata is eligible. No provider, document authenticity, speech result or action claim. This path is separate from the voice recipe.

![Five evidence scopes: browser-local invented time/code A/R/U; offline typed gate and separate selected literal digit or mixed Hindi/English singleton review requiring context; actual temporary local SQLite draft (initial hold/no consent 0→0, eligible explicit consent 0→1 with reopen, replay/conflict 1→1, DB removed with no external action); separate offline Saaras receipt, document source and Dictate checks; six optional public CLI helpers separately opted in and mock-tested only. No browser API calls, connected live pipeline, hearing or model-quality evidence.](docs/evidence-flow.svg)

These are distinct evidence scopes, not a connected live model pipeline; the local SQLite draft uses the bound written gate and separate local consent. The offline typed, local draft, receipt, document-source and raw/finished review paths are not browser features; declared source metadata is not evidence of pixels or document authenticity. Each public CLI request needs independent opt-in. Prism reviews a fixed authored pair, not an actual ASR transcript, and cannot override the written decision.

**Review a local clock/code change in JavaScript:** the separate [single-field change review](docs/CHANGE_REVIEW.md) gives two exact original browser-comparator traces against one stipulated intent, plus transition flags and proposed written-check status. No deployed browser feature or new grammar.

## Use in Python

**For your own explicitly typed written inputs:** the [script-change gate](field-batch/README-GATE.md) compares baseline and proposed surfaces to one reference/route/stipulation using the unchanged v2 adapter, retaining exact per-route transition traces. The [bounded JSON stdin adapter](field-batch/README-GATE-STDIN.md) exposes the same full report and distinct local exits without writing Python. No inferred mode, rewrite, speech result or send authorization. See the runnable recipe and bound-script example above for completeness and literal source-binding checks.

The original [in-memory batch v1](field-batch/README.md) dispatches four explicitly typed routes to the original comparators. The separate [opt-in batch v2](field-batch/README-V2.md) adds civil dates without changing the v1 schema or this example. From a trusted POSIX checkout, use Python 3.10+ (syntax baseline), standard library only:

~~~sh
cd field-batch
python -B - <<'PY'
from typed_batch import compare_batch

result = compare_batch({
    "schema": "cue-lab-typed-batch-input/1",
    "rows": [
        {"id": "fee-01", "route": "inr_numeric_to_words",
         "reference": "The booking fee is INR 42.01.",
         "candidate": "The booking fee is forty-two Indian rupees and one paisa."},
        {"id": "clock-01", "route": "hindi_tagged_clock",
         "reference": "कार्यशाला का आरंभ समय [h23]: १०:१५।",
         "candidate": "कार्यशाला का आरंभ समय [h12]: 10:15।",
         "stipulated_minute": 615},
    ],
})
for row in result["rows"]:
    trace = row["comparison"]
    print(row["id"], trace["decision"], trace["candidate"]["reason"])
PY
~~~

The first row resolves to 4,201 paise (**ACCEPT**). The second lacks the required explicit meridiem (**ABSTAIN**). The complete returned traces and separate counts per route remain available in `result`.

| Offline entry point | Exact supported field |
|---|---|
| [Literal digit token v1](literal-digits/README.md) · [opt-in Indic decimal v2](literal-digits/README-PROFILE-V2.md) | Compare two independently selected identifier tokens across two original or ten opt-in fixed declared digit alphabets; preserve leading zeroes, abstain outside the declared set. Separate CLI, not a browser, batch route or language validator. The opt-in [literal span proposal](literal-digits/README-SPAN.md) locates one structural candidate in a narrow complete written line and always requires separate context review (exit 11). The separate [singleton-word readback](literal-digits/README-WORD-READBACK.md) explicitly compares one manually selected pure or mixed Hindi/English digit-word sequence against a stipulated glyph identifier, preserving zeros and always requiring context review. Written-only; no ITN or speech claim. |
| [Numeric INR](currency-lab/README.md) | Integer paise in three fixed invented contexts; explicit currency, supported grouping and uniform digit scripts. |
| [INR number words](currency-words/README.md) | Fully spelled supported Indian-rupee amounts (lakh/crore and paise), with explicit word/word or numeric-reference/word mode using the unchanged numeric parser. |
| [Hindi tagged clock](hindi-clock/README.md) | Stipulated integer minute, fixed Hindi schedule label, explicit machine h23/h12 tag and uniform ASCII/Devanagari digits. Tags are technical metadata, not official Hindi or expected speech. |
| [Mixed batches v1](field-batch/README.md) · [opt-in v2](field-batch/README-V2.md) | Four original routes in v1; five in v2, including civil dates. Explicit schemas, whole-batch validation, unchanged traces and separate route counts. |
| [Civil date](civil-date/README.md) | Exact written Gregorian date fields with explicit YMD/DMY/MDY machine tags, uniform digits and a stipulated reference date. Standalone or explicit v2 route. |

These are narrow written contracts, not general-language, financial or speech validators. Unsupported notation/changed context abstains; no guessed mode, partial amount, conversion or automatic fallback. The batch interface is in memory, without arbitrary file paths, expected labels, credentials or network requests. See each module's policy and bounded-input rules.

For a separate document-to-voice source boundary, [review one frozen synthetic pickup slip](document-source-review/README.md) before relying on structured Extract fields. It compares independently stipulated written values and source metadata with the original typed routes, refuses missing or uncertain evidence, and keeps caller-visible-only record review in a mandatory hold. It is an offline constructed tool, not a document extraction API integration or a verified provider result.

## Verify the release in one offline command

From the repository root on a trusted POSIX system with Python 3.12+ (SQLite STRICT support), a trusted installed stable Node and a writable local temporary directory:

~~~sh
python -I -S -B tools/verify_release.py
~~~

Run the verifier on a clean release before generating local reports; keep outputs, including the linked INR evaluator reports and optional browser QA, outside the verified checkout.

The [release verifier](docs/RELEASE_VERIFICATION.md) checks the curated inventory, root and nested checksums, reviewed payload pins and deterministic HTML build. It runs fixed offline scopes in a private temporary copy, records runtime-reported Python/Node/Unicode versions, and reports constructed and mock method counts separately. Browser runtime, live APIs and human observations are not tested by this command. Numeric INR diagnostic traces can depend on the Python Unicode database; see the compatibility note. Verification is not a signature, security certification, model evaluation or publication approval.

### Rebuild and test the browser source

~~~sh
python tools/build.py
python tools/build.py --check
node tests/test_demo.cjs
node tests/test_properties.cjs
python -m unittest discover -s tests -p test_build.py -v
~~~

These offline checks require Python standard library and Node, not an account or network service. The property suite's 66,920 generated time/code state checks cover constructed arithmetic, notation and boundary cases only ([counts](tests/property-qa.json)); they are not a speech or language-coverage benchmark.

For the separate optional browser check, use a trusted development checkout with locally installed Playwright, axe-core and Chromium. From that checkout's root, create a fresh external output directory (set `CHROMIUM_PATH` if needed):

~~~sh
qa_dir=$(mktemp -d /tmp/cuelab-qa.XXXXXX) && \
  QA_OUTPUT_DIR="$qa_dir" node tools/browser_qa.cjs
~~~

Keep the output directory outside the verified source tree; without this setting the harness writes into the checkout, including its historical report. A report file can be written before the final accessibility assertion, so require a successful exit and inspect the actual report assertions and screenshots. The included [browser report](browser-qa.json) records earlier responsive, keyboard, motion, input/CSP and synthetic-case checks for its exact HTML, not a fresh browser run or accessibility certification.

## Optional public API workflow

The local browser Workflow illustrates, but does not invoke, three separate opt-in CLI integrations with Sarvam's documented public APIs:

- **[Bulbul text-to-speech (TTS)](https://docs.sarvam.ai/api/api-guides-tutorials/models/bulbul)**: the [fixed-fixture synthesis tool](public-fixture-tools/README.md) can request one authored reference as a new local WAV using the public [TTS REST API](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/rest-api).
- **[Saaras speech-to-text (STT)](https://docs.sarvam.ai/api/api-guides-tutorials/models/saaras)**: with separate explicit upload authorization, the [transcription client](public-transcription/README.md) sends one authorized WAV meeting the narrow local checks to the public [STT REST API](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api). Compare the returned written text manually with a fixed example, or review its captured JSON locally against your own explicit clock/code intent with the [offline transcription receipt review](public-transcription/REVIEW-TRANSCRIPT.md). The latter invokes no service, uses the unchanged Core, and can directly validate separate intent and receipt files without a shell concatenation pipeline.
- **[Sarvam Prism Decisions](https://docs.sarvam.ai/api/token-factory/models/sarvam-prism)**: the [fixed-fixture advisory tool](public-fixture-tools/README.md) requests a separate review-only advisory on one authored written pair through the public [Decisions API](https://docs.sarvam.ai/api/token-factory/decisions-api). It cannot override a deterministic decision.

Outside that unchanged browser workflow, the [fixed Mayura translation preview](public-fixture-tools/TRANSLATION.md) lets a caller inspect one existing invented English identifier fixture with explicitly requested Hindi native or international numerals, optionally request a translation using exact public `mayura:v1`, and independently review one stipulated complete token using the local comparator. This is a separate opt-in CLI, not an observed provider result or working-language coverage.

Also outside the unchanged browser workflow, the [optional Document AI Extract transport](public-fixture-tools/DOCUMENT-EXTRACT.md) supports independently authorized one-shot capture for one fixed invented document, with separately explicit status and result requests. Local hash and transport checks only; every captured result remains pending independent review. Mock-tested, not demonstrated live.

Also separate from the unchanged browser Workflow, **[Dictate](public-transcription/DICTATE.md)**: separately authorized clip upload with an independent WAV digest and a dated public snapshot, then a local raw-versus-finished written comparison against one stipulated clock/code. The degraded raw fallback is a hold, not a successful finishing trace. A matching finished field with a rejected or unresolved raw field is also a review hold; the reviewer exits 0 only when both written checks accept and finishing is declared non-degraded. The public client is mock-tested only. A distinct caller-stipulated review-only pair schema covers the 11-11 snapshot named in the public product blog without changing the exact 04/05 clip-client send allowlist or claiming a captured receipt.

The three browser-illustrated API CLIs require a caller-supplied public model identifier. Each sending CLI requires explicit `--send` consent for a single request. These integrations have mock-only request/response tests and local checks, not demonstrated live-service success. No model defaults or fetched/synthesized result are embedded, and the browser uses none of these APIs live or requests credentials. An actual transcription remains recognition output, not proof of what was spoken or heard.

## Method and future evidence

The browser uses fixed affirmative authored contexts, exact supported clock ranges and explicit disambiguation, or literal code matching with leading zeroes intact. A different supported value rejects; unsupported notation or ambiguous context abstains. Inputs are not silently truncated: beyond the 480-character browser limit or with unsupported control/line-separator characters, the field stays unresolved. Hash-based inline content restrictions are used; without JavaScript the comparison remains unevaluated. The narrow checker does not adjudicate arbitrary contexts, modality, contradictions, full sentence meaning or acoustic fidelity.

[Research methodology](docs/METHODOLOGY.md) distinguishes written-field retention, recognition behavior and independent listening. The [offline blinded listener template](listener-audit/README.md) is an unfilled synthetic metadata/response validator for a possible future session, not actual recordings or human labels. The separate [two-record concordance tool](listener-audit/CONCORDANCE.md) counts paired status and exact complete typed-report equality in future authorized recorded-mode structures; its included tests are invented and establish no hearing, identity, correctness or model quality. All visible controls are constructed policy checks, not independent speech/model results or real-world error rates.

This is a research illustration, not a production or transaction service. A repository-wide license has not been selected.
