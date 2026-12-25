# IndicVoiceBench · Cue Lab

A standalone research illustration for evaluating meaning-critical written fields. A clock can have equivalent written forms; a literal access code cannot safely lose leading zeroes. Cue Lab makes **Accept**, **Reject** and **Abstain** inspectable rather than hiding each comparison behind a single similarity score.

**[Open the live Cue Lab](https://aayushkrm.github.io/indicvoicebench-cue-lab/)** · [Research methodology](docs/METHODOLOGY.md) · [Offline verification](#verify-the-release-in-one-offline-command)

## A 60-second walkthrough

1. **Same time, different surface.** In *Gallery shutters*, select **Equivalent surface**. The stipulated time `21:46` and `9:46 PM` resolve to the same field: Accept.
2. **Missing information.** Select **Ambiguous case**. The bare time `9:46` does not determine which half of the day: Abstain.
3. **A changed literal.** Open *Parcel locker* and select **Different value**. The literal code `0048` is not `48`: Reject. Replay the explanation to inspect the reason trace.
4. **Follow the evidence workflow.** Open **Workflow** to inspect the separate optional synthesis, transcription and advisory tools. Nothing is sent from the browser; the advisory cannot override the typed decision.

You can also open **index.html** directly from a trusted local copy. All six browser scenarios are invented written examples. The lab contains no recorded speech, model responses or measured model quality. Its comparisons run in the browser without external API requests; optional command-line clients have separate explicit send controls and mock-only integration tests.

## Verify the release in one offline command

From a trusted copy of this exact source on a POSIX system with Python 3.10+ (syntax baseline) and a trusted installed stable Node, run:

~~~sh
python -I -S -B tools/verify_release.py
~~~

The [release verifier](docs/RELEASE_VERIFICATION.md) checks the explicitly curated file inventory, root and seven nested checksums, reviewed payload pins and deterministic build. It runs the fixed offline suites in a private temporary copy, records runtime-reported Python/Node and Unicode database versions, reports separate constructed/test-method scopes, and does not run browser checks or live API calls. Numeric INR unsupported-side diagnostic traces can depend on the Python Unicode database; see the compatibility note in the verifier documentation. Its consistency checks are not a signature, security audit, model evaluation or proof of publication approval.

## Method and limitations

The illustration uses only its fixed affirmative, authored reference contexts. The narrow rule distinguishes a clock from a literal digit string. It requires a single supported exact clock-time relation or typed code field, valid range, explicit disambiguation when needed, and unchanged surrounding event context. Different values reject; unsupported notation and ambiguous context abstain. Candidate text is never silently shortened: beyond the 480-character comparison limit, or with unsupported control/line-separator characters, it remains unresolved. The app uses hash-based inline content restrictions, and displays the unevaluated decision if JavaScript is unavailable. It does not adjudicate arbitrary reference contexts, modality, contradiction, general sentence meaning or acoustic fidelity, and its invented test cases do not establish error rates on real data. Human listening and full sentence entailment would be different research questions.

## Methodology and future evidence

The short [methodology note](docs/METHODOLOGY.md) explains why written-field retention, recognizer behavior, and independently collected listening observations must remain separate. It cites public speech-evaluation research and proposes a future evidence ladder, not measured results. The [offline blinded listener template](listener-audit/README.md) is a metadata/response validator for future sessions; its bundled example is unfilled and synthetic, with no actual recordings or human labels.

## Rebuild and test

Requires Python standard library and Node for the offline test, no account or network service.

~~~sh
python tools/build.py
python tools/build.py --check
node tests/test_demo.cjs
node tests/test_properties.cjs
python -m unittest discover -s tests -p test_build.py -v
~~~

The separate property suite generates 66,920 constructed state checks across each minute of a day in supported clock spellings, deliberate value changes and ambiguity controls, plus all four-digit literal identifiers and digit/leading-zero/format perturbations. It checks arithmetic and notation within the narrow grammar only; it is not a speech benchmark, semantic generalization, or population accuracy result. See tests/property-qa.json for exact generated-case counts.

For an optional local browser check, install Playwright and axe-core in your own development environment and use `node tools/browser_qa.cjs` (set `CHROMIUM_PATH` if needed). The included browser report records checks of invented cases, responsive layout, keyboard and motion, and the input/CSP boundaries; it is not an accessibility certification. The source and HTML are independent and text-only. This is a teaching demo, not a measured benchmark or production service. A repository-wide license has not been selected.

## Optional public transcription

The separate [public transcription client](public-transcription/README.md) is an opt-in example using the documented public speech-to-text API. A caller can manually compare returned text with the fixed, authored Cue Lab examples. The integration has mock-only request/response tests and a local preflight check—not evidence of live-service success. Cue Lab remains a synthetic, text-only illustration with no measured results.

## Optional public fixed-fixture workflow

The browser’s Workflow navigation presents a local, interactive walkthrough with the public guides and a distinct review-only path; selecting a stage never makes a request. The separate [fixture tools](public-fixture-tools/README.md) use the same six invented examples: list the catalog, ask the documented Decisions API for a **separate advisory** on an authored pair, or request synthesis of one authored reference to a new local WAV. If the returned file meets the narrow local format check, the optional [transcription client](public-transcription/README.md) can transcribe it after a second explicit upload authorization; compare the returned written text manually in Cue Lab. These are opt-in local command-line examples with mock-only API tests. No fetched or synthesized model result is embedded, no live-service success is claimed, and the advisory never replaces the lab's deterministic field decision.

## Optional typed INR written-field lab

The separate [currency lab](currency-lab/README.md) extends the written-field idea with a narrow, exact Indian-rupee comparator in three fixed invented contexts. It compares integer paise from supported explicit currency notation, grouping and digit scripts, or abstains when the written form or context falls outside the policy. It includes local constructed arithmetic and fictional policy-control regression tests; no financial advice, exchange-rate calculations, speech/model results, credentials or external requests. The browser demo is unchanged.


## Optional INR number-word lab

The separate [number-word lab](currency-words/README.md) compares supported fully spelled Indian-rupee amounts, including lakh/crore and exact paise, under the same fixed invented contexts. Select a word/word comparison or an explicit numeric-reference/word bridge to the unchanged numeric parser. Unsupported notation stays unresolved; never guess a partial amount or switch modes. Its constructed development and separately authored visible reviewer regression sets are written-field policy checks, not speech, model or language-coverage results. No provider call or browser change.


## Optional Hindi tagged schedule-field lab

The separate [Hindi typed clock lab](hindi-clock/README.md) checks exact integer minutes under an explicitly declared machine h23/h12 mode, a stipulated reference value, fixed invented Hindi schedule labels, and uniform ASCII or Devanagari digits within each clock token. These tags are deliberately technical metadata, not official Hindi notation or expected speech/ASR wording. The lab abstains outside its narrow format; constructed development and visible reviewer checks do not establish Hindi natural-language or speech-quality coverage. The browser and optional API fixtures remain unchanged.

## Optional mixed typed-field batches

The separate [batch adapter](field-batch/README.md) accepts a closed in-memory collection of explicit numeric INR, INR word/word, INR numeric-reference/word or Hindi machine-tagged clock routes. It validates the complete batch before loading the needed exact pinned source modules, returns unchanged comparator traces in input order and separate decision counts per route, and refuses malformed input without partial results. This is a small offline engineering interface, not a new benchmark, type inference, cross-field comparison or new browser feature. No actual speech, expected labels, file-input/output path or network is required.
