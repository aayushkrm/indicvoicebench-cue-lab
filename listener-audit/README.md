# Prospective blinded listener worksheet

**Independent offline template only.** The bundled files contain three fictional clip IDs, null audio metadata, no listener identity or code, and entirely unfilled response rows. No listening session has been conducted by this tool, no human labels or audio exist in the template, and the public Cue Lab interface remains a written-text illustration. This supports the proposed evidence ladder in [Methodology](../docs/METHODOLOGY.md); it is not a tool used to authenticate any claimed past study.

## Open the unfilled template

From this directory, use Python 3 and only its standard library. The example manifest has a pinned exact SHA-256:

~~~sh
python validate.py --manifest examples/template-manifest.json --manifest-sha 6b860fbaa7680b304e042ad021bac8d5c1d42de9ef21d35fe1d448cff5836f26 --observations examples/template-observations.json
~~~

The output must identify an **unfilled template structure**, with three unfilled rows and zero verified human observations. It does not output a correctness or quality score. The manifest and observation hashes bind the exact JSON bytes, not any audio file or listener identity.

## Future sessions (not executed here)

1. Independently choose authorized clips and the planned presentation order before listening. Use opaque clip codes and a pseudonymous session code. Retain the separate recording/condition/reference mapping and any consent or access records privately, outside the blinded manifest. Do not include a model, voice, expected field, answer key, filename, URL, participant name or contact details inside the blind worksheet.
2. For a new actual session, copy the example structures into your own private directory. Set mode to recorded in both files; enter the **declared** SHA-256 and duration in milliseconds of each already-authorized clip, opaque IDs and the presentation order. Independently seal the exact manifest bytes and retain the digest before listening. The validator does not read recordings, compute their hashes, verify their duration, randomize a session, prove blindness, create audio or send anything.
3. Only after a real consented session, record what the listener actually perceived. Keep the reference and recognizer output hidden. Use a pseudonymous listener code and record prior exposure (none_known, yes, or unsure). Preserve the original words, literal digits and explicit uncertainty rather than infer missing information. A skipped clip stays skipped. Do not make up observations. Complete exactly one response row for every clip in the original manifest order, and bind the record to the previously sealed manifest SHA-256.
4. Run the offline validator on your private JSON files and previously sealed manifest digest. A completed-record structure status only means every row is valid in the closed schema. It is not verification that a person listened, that their labels are correct, that a recording hash is authentic or that the session was genuinely blind. Seal the returned record-byte digest separately. Any later unblinding/adjudication belongs in a separately controlled process; keep original listener observations and unresolved cases unchanged.

## Closed schemas

The two versioned JSON structures are demonstrated in the examples. Unknown, missing or duplicate keys fail closed. Inputs are bounded regular JSON files (256 KiB each); direct symlinks, special files, directory-indicating syntax and detected identity changes are rejected. No arbitrary audio path or external URL is accepted.

| Manifest metadata | Rule |
|---|---|
| schema | cue-lab-listener-manifest/1 |
| mode | template, or recorded for a future independently collected session |
| session_code | Opaque uppercase code (3–40 letters/digits/underscore/hyphen), not a personal name |
| clips | 1–256 ordered unique clip IDs, each with field_kind clock/identifier, audio_sha256 and duration_ms. Template requires null audio metadata; recorded mode requires declared lowercase SHA-256 and 1–120,000 ms. The same declared digest may be a planned repeated clip but must have the same declared duration; repeats are not independent observations. |

| Observation record | Rule |
|---|---|
| schema | cue-lab-listener-observations/1 |
| mode, session_code, manifest_sha256 | Must match the independently sealed manifest; no unblinding values |
| listener_code and prior_exposure | Null in template mode; in recorded mode, opaque listener code distinct from session code and explicit exposure status |
| observations | Exactly one row per manifest clip in order, including explicit skips |

Each response row has clip_id, status, perceived_field, relation, uncertainty, perceived_words, and issue_interval_ms. In the template, status is unfilled and all response fields are null. Recorded-mode statuses:

- **reported:** listener reports complete typed components and a relation without flagging uncertainty. This is their report, not correctness or semantic resolution.
- **partial:** some field component, spoken phrase or relation was perceived, but at least one part remains uncertain. Preserve known components, leave unknowns null and select a primary uncertainty category.
- **not_heard:** no field reported; specify an appropriate audibility/uncertainty category without inventing a value. Optional issue interval may identify the perceived unclear segment.
- **skipped:** explicitly no response at all; all perceived fields null.

A clock perceived_field has hour (0–23 for 24h or undetermined basis; 1–12 for 12h), minute (0–59), basis (12h, 24h, undetermined), and a daypart if heard (am, pm, morning, afternoon, evening, night, noon, midnight or null). Unknown numeric parts are null. A reported clock requires hour, minute, specified basis and reported daypart in 12h notation; if any are missing, use partial rather than guess. The validator does not interpret coarse dayparts, convert time formats, or resolve contradictory heard surfaces. A literal identifier perceived_field has digits as a string of 1–32 ASCII digits, including leading zeros, or null if not recovered.

Relation options: at, before, after, by, until, identifier, other, uncertain, or null. Primary uncertainty options: unclear_audio, ambiguous_value, ambiguous_relation, ambiguous_daypart, language_mismatch, not_heard, other, or null. Perceived_words is optional short single-line Unicode text (up to 240 code points; no unsupported control characters; Indic joiners are allowed within text). A non-null string must contain something other than whitespace or the permitted joiners alone; this narrow guard prevents treating joiner-only text as a perceived detail. Text is preserved rather than normalized, and this is not a linguistic assessment. An optional issue_interval_ms is a two-integer start/end pair bounded by the declared clip duration. It is not a validation of what was heard or an acoustic error localization claim.

Never put direct identities, contact details, reference answers, provider/model metadata or private unblinding keys in these files. The closed schema prevents undeclared fields, not intentional identity leakage inside user-supplied opaque codes or perceived words. Keep the files private and permission-controlled.

## Test boundaries

~~~sh
python -m unittest discover -s tests -v
~~~

Tests use invented in-memory structures and the unfilled template only. Fake digest values and artificial field values test structure; they are not recordings or listener labels. The validator records no data, never writes session files, never sends a request and prints only structural counts and exact JSON hashes, not the response text or listener code. A completed structure can include skips or uncertainties and does not establish a valid research result. Listener correctness, confidence calibration, fluent listening quality, model attribution and population inference are separate questions.
