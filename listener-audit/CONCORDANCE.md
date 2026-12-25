# Two-record concordance (prospective)

**No listening session or human observations are included.** The separate offline concordance module works with the existing [blinded listener worksheet](README.md). For a future authorized, consented review, its limited purpose is to summarize two valid recorded-mode structures before unblinding. It preserves both records, incomplete reports and literal values. It neither selects a winner nor adjudicates speech.

## Reproduce the invented example

From `listener-audit/`, use the trusted local Python checkout. The bundled concordance fixtures are artificial technical structures (including fictional clip codes and non-audio digest strings), not recordings, participants or labels. The previously pinned exact example manifest SHA is shown in the command:

~~~sh
python -B concordance.py \
  --manifest concordance_tests/fixtures/mixed/manifest.json \
  --manifest-sha c5afabb3b20357f2d64780d97174dfcb9a3e1edf2d2b7a95bfc774830bb1f344 \
  --observations-a concordance_tests/fixtures/mixed/a.json \
  --observations-b concordance_tests/fixtures/mixed/b.json
~~~

The invented mixed fixture has 45 clip rows and 42 distinct declared digest strings (three extra repeated rows). There are 24 clock rows, of which eight have two complete reports; three equal and five differ literally. There are 21 identifier rows, of which four have two complete reports; two equal and two differ literally. The remaining rows appear in their field-specific status matrix, not the comparable denominator. These are stipulated test structures, **not empirical agreement or performance estimates**.

Run the separate concordance regression methods from this directory:
~~~sh
python -B -m unittest discover -s concordance_tests -q
~~~
The 18 methods cover seven previously specified exact reports across three invented scenarios (including A/B swap and a formatting-only change), 33 fixed refusal expectations, and additional type/size, path, ordering, literal comparison, output and executable CLI checks. The existing single-record template tests and historical QA receipt are unchanged.

## Use the count-only interface

For a future authorized, consented blinded session, seal each original presentation manifest before listening, following the single-record template. Retain verbatim free responses and any original typed records in each listener’s actual presentation order, and seal both original response records before any alignment. Keep free responses separately and privately.

Concordance requires two completed typed structures that independently pass the unchanged validator against the **same sealed recorded-mode manifest in its exact row order**. If both originals already bind that manifest, no alignment is needed. If presentation orders differ, only after both originals are locked may an authorized custodian prepare canonical aligned typed projections against a separately sealed analysis manifest. Document the row correspondence, original and derived manifest/record byte hashes, and derivation provenance separately. Never reorder or overwrite originals, normalize literal fields, or force unclear responses to reported; preserve every assigned clip and its uncertainty or skip. The tool does not automatically align records, convert free text or infer missing fields.

A and B must have different opaque listener codes, which does **not** prove they identify two distinct consenting people. The unfilled template cannot become concordance evidence. Never give this tool actual audio, a reference key, model/voice identity, personal name, or expected answer. Keep originals, projections and report private. This prospective procedure is not an executed listening study or permission to disclose.

The byte-oriented API, from the trusted directory:

~~~python
from concordance import compare_records

# Use exact bounded JSON bytes captured from explicitly chosen inputs and
# the independently sealed lowercase SHA-256 of the exact manifest bytes.
report = compare_records(
    manifest_bytes,
    manifest_sha256=previously_sealed_digest,
    observations_a_bytes=record_a_bytes,
    observations_b_bytes=record_b_bytes,
)
~~~

The four required arguments have exact built-in types (bytes for documents, str for SHA). Each JSON document is 1–262,144 bytes; the shared manifest is limited by the existing validator to 256 ordered unique clip IDs. All byte gates precede hashing/parsing, then validate the manifest including digest and mode, validate A, validate B, and reject equal opaque listener codes. Invalid inputs raise the existing sanitized `ValidationError` rather than returning a partial report.

Alternatively use the explicit CLI with your own private, already authorized JSON paths and sealed digest. It requires the four exact flags once each and rejects abbreviations or duplicates. The CLI uses the existing bounded regular-JSON reader, confirms manifest bytes/mode before reading either record and validates A before reading B. Direct symlinks, special files, unsafe terminal path syntax and detected identity changes are refused; a trusted checkout and trusted caller-selected directory remain prerequisites. Success prints one JSON report, validation/argument refusal exits 2 with safe error text and no stdout. No file is created or changed by this tool; redirect output only to a separately chosen private location.

## Report contract

Schema `cue-lab-listener-concordance/1`, success status `paired_record_structure_valid`. The report includes the actual bound manifest and record byte hashes (A/B order), the categorical prior-exposure pair, total clip rows, global distinct/repeated declared digest counts, and `human_observations_verified: false`. Record reformatting changes the byte hash but not the interpretation of an unchanged valid structure. Declared digest metadata is not verification of audio or a count of independent recordings.

Each of the two field kinds (`clock`, `identifier`) has its own 4×4 `status_pair_counts` matrix, using the report's order on **both axes**: reported, partial, not_heard, skipped. Rows represent A; columns B. Each manifest row contributes exactly once to its kind. Even an absent kind has a zero table. The `comparable` count is only the reported/reported cell, never the total clip rows or unique people.

Within comparable pairs, compare the exact typed field and relation:
- Clock: hour, minute, basis, daypart, relation. No hour-cycle conversion, inferred daypart or fuzzy equivalence.
- Identifier: literal ASCII digits and relation. Leading zeros are significant.
- Optional perceived words and issue interval are not part of this equality. Partial, not-heard and skipped never enter exact typed comparison, even if both contain the same or absent information.

`equal_exact_report + different_exact_report = comparable`. Zero comparable rows produce zero counts, not a score. Swapping A/B transposes matrices and swaps exposure and record hashes, but exact comparison counts are invariant. Repeated rows remain in the counts; they are not independent observations. No accuracy, semantic agreement, model ranking, pooled score, significance, rate or chance-corrected statistic is computed. Two equal written reports are not proof of correctness or shared perceived meaning; two different written reports may in fact describe equivalent values.

No perceived text/values, clip/session/listener code, individual audio digest, interval, reference key, model or file path appears in the report. Small aggregates, declared exposure and byte hashes may nevertheless be sensitive and linkable: this is not anonymization or disclosure approval. The tool cannot establish hearing, identities, consent, independence, genuine blindness, audio authenticity, validity of listener interpretation or speech/model quality.

Generic measurement-reporting context: [Kottner et al., GRRAS, 2011](https://pubmed.ncbi.nlm.nih.gov/21130355/) motivates explicit design and analysis reporting; [Feinstein and Cicchetti, 1990](https://pubmed.ncbi.nlm.nih.gov/2348207/) illustrates how marginal imbalance can affect binary chance-corrected concordance. Neither study validates this narrow written-report schema or speech evaluation. No GRRAS compliance or inter-rater reliability estimate is claimed.
