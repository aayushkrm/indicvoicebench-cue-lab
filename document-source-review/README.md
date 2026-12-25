# Document source boundary before voice QA

An extraction can look correct while the service's reported source location is missing or points somewhere else. Cue Lab's existing deterministic field review needs an independently stipulated reference, not a reference copied from OCR. This optional **offline, fixed-fixture reviewer** checks one synthetic one-page document before any written voice review. It does not call Document AI, process arbitrary documents, recover text from source boxes, synthesize or recognize speech, or automatically generate a script or authorize an action.

## Five-case offline walkthrough

From the trusted repository root with installed Python and stable Node:

~~~sh
python -I -S -B document-source-review/source_walkthrough.py
~~~

The recipe executes the existing reviewer five times against the exact bundled invented pickup slip. It uses no arguments, custom document, credentials, provider request or automatic downstream synthesis. The declared confidence of 0.97 and authored threshold of 0.90 are constructed metadata, not calibration or an actual observed provider score.

| Constructed case | A / R / U row checks | Underlying reviewer exit / outcome |
|---|---:|---|
| Complete matching declared metadata and values | 5 / 0 / 0 | 0 / all written source checks accepted |
| Full result with annotations removed | 0 / 0 / 5 | 11 / unresolved source evidence; no typed comparisons |
| Caller-visible exact fields only | 5 / 0 / 0 | 11 / missing annotations despite matching typed rows |
| Correct code, wrong declared region | 4 / 0 / 1 | 11 / unresolved source; no pickup-code typed comparison |
| Code changed from `0017` to `17`, same eligible annotated metadata | 4 / 1 / 0 | 10 / block written mismatch |

These are five designed alternatives, not a document benchmark, provider responses, independent observations or accuracy estimates. The printed report shows row decisions, pickup-code literal and source status, whether a typed comparison ran, underlying exit, and exact constructed input/report hashes. The outer recipe exits 0 only if all five fixed local report byte fingerprints and expected checks match; it intentionally demonstrates underlying refusal-to-proceed exits 10 and 11. Invalid recipe arguments exit 2, local/integrity/child/output failure exits 3 with a fixed diagnostic; disregard incomplete output. All original comparator/reviewer rules remain unchanged. High declared confidence cannot override a decisive mismatch **after** eligibility; unsupported or insufficient metadata may instead hold. Never supply invented annotations to a real response.

The recipe pins the small fixed fixture and reviewer bytes before invocation, uses only the fixed local CLI and absolute trusted PATH entries, with a timeout and post-capture size/fingerprint check. It requires a trusted checkout/runtimes and unchanged source, not a sandbox, streaming cap or authenticity attestation. No results are persisted by the recipe. A matching constructed check is not permission to synthesize, send or act.

## Frozen synthetic source

- [Invented pickup order PDF](fixture/synthetic-pickup-order.pdf), one A4 page. The distractor reservation reference `R-712` is not the pickup code.
- [Exact extraction schema](fixture/schema.json): five string fields, with the backup code absent and reported as null when not found. The fixture's source and schema were frozen independently of the extraction.
- [Predeclared value regions](fixture/expected-regions.json): exact unique text-layer value boxes and independent 12-point padded regions, expressed in normalized top-left page coordinates. No region was learned from provider output. These are local source-text layout references, not verified provider coordinates or crop pixels.
- [Constructed mock Extract JSON](fixture/constructed-mock-extract.json): deliberately invented annotations, confidence and source IDs solely for testing the full-response boundary. This is **not** an API or UI result, measured model output, or evidence that a provider emitted source annotations.

| Fixed field | Independently printed value | Existing written comparator |
|---|---|---|
| pickup_code | `0017` | Exact ASCII literal code using unchanged time/code Core |
| collection_date | `2027-01-08` | Explicit YMD civil-date route |
| collection_time | `21:46` | Exact written clock using unchanged time/code Core |
| service_fee | `INR 42.01` | Existing INR numeric route (integer minor units) |
| backup_code | absent | Separately stipulated null control; no typed comparator |

The narrow original field modules have fixed text contexts. The adapter deliberately inserts the stipulated scalar into an existing artificial comparison template only after checking its exact supported token shape. The resulting technical tagged date, clock or INR text is not the original PDF sentence, recognized speech, or a recommendation to insert tags into spoken text. No automatic extraction, context inference, normalization, number-to-string coercion or conversion of the code to an integer occurs.

## Why source and value checks are separate

The public [Extract response guide](https://docs.sarvam.ai/doc-ai/extract/response-format) distinguishes extracted fields, per-field confidence and source locations. The [API result reference](https://docs.sarvam.ai/api-reference/doc-ai/job/results) describes the completed job response, while [the Extract guide](https://docs.sarvam.ai/doc-ai/extract/overview) documents the [official playground](https://indus.sarvam.ai/akshar/playground/extract). Product docs describe JSON as downloadable, but a visible-only output is not necessarily a complete API result and may be editable; never invent missing annotations or certify an untouched response. The [configuration guide](https://docs.sarvam.ai/doc-ai/extract/configuration) documents automatic orientation, so a normalized source box does not itself establish original document pixels or coordinates.

Research on [document key-value grounding](https://aclanthology.org/2026.emnlp-industry.184.pdf) and [schema-variable extraction](https://aclanthology.org/2026.eacl-long.265.pdf) separates text recovery from field localization in the authors' studies. [Confidence calibration research](https://aclanthology.org/2026.docinsights-1.17.pdf) likewise treats calibration as a measured question. These motivate distinct written-value, location and confidence-policy states here. They are **not** empirical results about Sarvam, this synthetic fixture, or the reliability of the locally selected confidence threshold.

## A. Full result with explicit independent source references

Use only a full, successfully retained original JSON result from this exact synthetic source and schema. Independently know the original document, schema and pre-frozen regions digests. The reviewer checks its own exact bundled artifacts and equality of the caller's **declarations**, not whether the service really received those bytes or whether a reported box covers a value. A model's returned file name, document ID, score and box remain untrusted claims. No job IDs, provider paths, raw JSON values or arbitrary provider messages are echoed; the original local typed traces can expose typed values, which are synthetic here.

From the trusted repository root, after running [release verification](../docs/RELEASE_VERIFICATION.md), the following creates a complete local envelope for the **constructed** mock result, not a provider request. Choose a prospective confidence policy explicitly as a decimal string in (0, 1], up to six fractional digits; 0.90 below is just an authored threshold. If a policy was selected after seeing output, disclose that fact; the reviewer cannot verify chronology. The threshold is not a calibrated probability or error bound. Work outside the verified source tree and require each producer to succeed before continuing.

~~~sh
review_dir=$(mktemp -d /tmp/cue-lab-doc-review.XXXXXX) &&
python -I -S -B - <<'PY' > "$review_dir/envelope.json"
from pathlib import Path
import json
p = Path("document-source-review/fixture/constructed-mock-extract.json")
with p.open("rb") as f:
    data = f.read(131073)
if not 0 < len(data) <= 131072:
    raise SystemExit("local result size refused")
print(json.dumps({
    "schema": "cue-lab-docai-extract-source-input/1",
    "declared_document_sha256": "812cfeb0bd62cd09d6eb43a7a7b044353e2b21f7cb7625f629c6fba9924a59ea",
    "declared_schema_sha256": "726196e6ad3ed72cc191131c39bea43dd62d030775e763b83ed1b1d45a84cfa5",
    "declared_regions_sha256": "b80f4f33e30438fdf3d6a922b48798222b41f71048e432c5c2c9661071b7bc0c",
    "minimum_confidence": "0.90",
    "extract_json_utf8": data.decode("utf-8", "strict")
}))
PY
~~~

Only if that complete envelope capture succeeded, run:

~~~sh
python -I -S -B document-source-review/review_extract.py < "$review_dir/envelope.json"
~~~

The constructed mock returns five accepted written rows and exit 0 only because its **invented** metadata was also authored to satisfy the frozen policy. It is not a provider performance result. For a separately retained actual full result of this same fixture, preserve its original UTF-8 bytes as the string `extract_json_utf8`; do not pre-parse/reformat away duplicate JSON keys or read an intermediate/incomplete result. The inner original byte fingerprint is retained. The wrapper and reader are local only and do not read credentials or call an API. A finite stdin consumer cannot independently determine whether an upstream producer succeeded or whether the document was actually uploaded. Keep complete capture and the independent source record separately, check the producing process/file before running the reviewer, and never rely on unchecked concatenation or a fabricated metadata envelope.

### Full-result policy

- Require `type=extract`, terminal `completed`, a nonempty bounded job ID, positive integer `version` (shape only, not a schema provenance claim), and exact one-page usage 1/1/1/0. Require one completed document with the exact synthetic filename and one page, no declared partial/warnings. A non-null job or document error conflicts with completion and holds (see [job status](https://docs.sarvam.ai/api-reference/doc-ai/job/status)); absent or null error is compatible. Require one source-map entry whose exact key is either the declared document ID or that ID with `:1` (the prose and examples show those distinct forms); its value must name the same document ID and fixed filename. No prefix inference, missing/extra/conflicting source map, multiple files or partial-completion shortcut. The suffix is not a page-count field. The documented example has no extra document IDs or map-page members; this local profile does not make them required or use them as aliases. But when explicitly supplied, optional document IDs, map page numbers or a non-null document language conflicting with the sole matched document/page or en-IN fixture are a hold, not silently ignored.
- Require the exact five expected keys in both `result` and `annotations`. A missing/incomplete row or missing global source metadata holds before typed comparison. Confidence must be a finite JSON number exactly in [0,1] and meet the explicit minimum (no string, Boolean, null, floating rounding or underflow). JSON numbers/structure/inputs are strictly bounded.
- Each required non-null field must have exactly one source with the mapped document ID, page 1, exact fixed filename and one normal `bbox_norm` rectangle [x1,y1,x2,y2] of strictly positive finite area within [0,1]. It must be wholly contained in that field's independently frozen padded value region **and cover the center of the exact source text-layer value box**. These two explicit geometric checks conservatively refuse even a tiny box located only in the padding. A wider `region_norm` without `bbox_norm` does not qualify; we do not normalize, guess, crop, OCR or assume a source box demonstrates the corresponding text. Optional extra metadata is not interpreted; in particular a date annotation's `normalized_value` never replaces the raw result value.
- Absent backup accepts as an expected written null only if the result is null **and** its declared confidence is numeric zero and sources exactly empty, given complete global source metadata. Null with nonzero confidence or sources is an inconsistent hold. A present backup value with sufficiently supported metadata and exact supported code shape rejects the independently expected absence; uncertain or unsupported metadata holds. A null required field is always missing. A null assertion never establishes absence for a real document not independently known.
- With eligible source metadata and exact supported string shape only, run the unchanged typed written comparator. Different supported values reject; invalid or unresolved forms abstain. A typed match in a non-identical literal surface still holds, because the frozen extraction asks for printed text as shown. No numeric coercion, autocomplete or field selection. Source failures do not get a typed comparison; an independently stipulated value match cannot repair missing source evidence.

The report schema is `cue-lab-docai-extract-source-review/1` with independent declared fixture digests matched, exact inner result fingerprint, selected threshold, per-field literal match, reason, reported-source-check disposition and original written comparison trace when eligible. Status has reject precedence for completed decisive rows; any unresolved required row holds.

| Full status | Exit | Scope |
|---|---:|---|
| `ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED` | 0 | All five synthetic written checks and declared metadata checks passed. Not actual document/source authentication. |
| `BLOCK_DOCUMENT_FIELD_REJECT` | 10 | At least one supported written mismatch or unexpected backup with coherent declared metadata. |
| `HOLD_UNRESOLVED_SOURCE_REVIEW` | 11 | At least one missing/ambiguous/unsupported source or written field; no successful source claim. |
| Refusal or operational error | 2 / 3 | Malformed/bounded JSON/invocation or local failure; disregard any incomplete output. |

## B. Visible fields only (separate schema, always hold)

If the interface exposes only the five visible field values and **no full response annotations/source map**, do not reconstruct confidences, boxes, terminal status or upload provenance. Explicitly record only the independently retained visible fields. The following **invented** example uses the fixed printed values to exercise this branch. It does not represent an actual UI or service response.

~~~sh
python -I -S -B document-source-review/review_extract.py <<'JSON'
{"schema":"cue-lab-docai-visible-fields-input/1","declared_document_sha256":"812cfeb0bd62cd09d6eb43a7a7b044353e2b21f7cb7625f629c6fba9924a59ea","declared_schema_sha256":"726196e6ad3ed72cc191131c39bea43dd62d030775e763b83ed1b1d45a84cfa5","visible_fields_json_utf8":"{\"pickup_code\":\"0017\",\"collection_date\":\"2027-01-08\",\"collection_time\":\"21:46\",\"service_fee\":\"INR 42.01\",\"backup_code\":null}"}
JSON
~~~

This separate result uses `cue-lab-docai-visible-fields-review/1`, exact caller-record fingerprint and scope `caller_visible_written_checks_only`. It may display individual literal/typed matches against the independent source fixture; the absence check is only on the supplied null. **Overall every visible-only record returns `HOLD_MISSING_ANNOTATIONS`, exit 11**, even if every written row matches. It reports no source-map check, confidence policy, geometry match or captured response evidence. No automatic migration to full schema, no fabricated provenance and no actual audio claims.

## Evidence and bounds

This is a fixed local document-before-voice decision boundary: it shows where a missing or inconsistent extraction should block reliance on model-provided text as the source for downstream speech. The independently stipulated intended values stay unchanged. No source check, accepted written sequence, or matching declared digest authorizes synthesis, a transaction, a user communication, recording, or a real-world action. These checks do not determine actual text pixels, authenticate the provider, classify a real document, inspect an uploaded file, or establish a model's language coverage or accuracy.

The reviewer accepts only one finite noninteractive UTF-8 envelope, max 512 KiB, inner UTF-8 JSON string max 128 KiB, exact fields and declared digests. Duplicate keys at outer/inner levels, non-scalar UTF-8 or Unicode, nonfinite/oversized numbers or exponent, oversized input and excessively nested structure are refused. Numeric score/coordinates are exact bounded Decimal or integers, never float-coerced. The output cap is 16 KiB, no arbitrary path arguments, API/network calls, key access, file creation, audio or logging. Fixed fixture bytes and the original source entry modules are captured through bounded, regular, single-link no-follow reads and exact SHA/size checks; the reused comparators independently pin their own required source. Trusted checkout ancestors, interpreter, Node, OS and process environment remain prerequisites, not a sandbox against malicious local software. All public-safe controls are constructed, with real provider and human observations excluded.

~~~sh
python -S -B -E -m unittest discover -s document-source-review -p test_review_extract.py -q
~~~

Ten grouped methods exercise actual CLI, exact original typed traces, source shape/coordinates/score controls, missing/partial/duplicate/invalid cases, visible-only mandatory hold, exact input bounds and pinned local-source refusal.
