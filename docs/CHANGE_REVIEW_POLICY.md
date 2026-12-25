# Cue Lab · local time/code change review /1

**Separate optional local adapter.** A real but deliberately small bridge between the existing public browser comparison and the developer change-review workflow: one original clock/identifier intent plus two written alternatives, with both exact original traces. The Python script-change gate's five different typed routes and the current browser's two types are not interchangeable. This adapter lets future genuinely browser-tested before/proposed UI and local Node callers share existing browser semantics; it is not new UI, another comparator, a batch interface, recognition measurement, speech truth, release/send authorization, or automatic rewriting.

## 1. Interface and dependency

Separate file `src/cue-change-review.js`, beside the exact current public `src/cue-check.js` (SHA-256 `afc81bd4b3fcac4e9249b748c956b446eeea3877dba9349f7326300a87f82b3d`). The original 57-line core, six authored examples, existing 40/66,920 controls, HTML/build, Python/API, and prior test scopes remain unchanged.

- CommonJS: load the reviewed fixed relative `require("./cue-check.js")` and export `module.exports` from the new sibling. No caller-supplied loader, arbitrary path, search by name, external dependency, filesystem reader beyond the normal fixed CommonJS module load, network, DOM, storage, credential, provider or subprocess API.
- Standalone JS VM/browser-global compatibility: the caller must already have loaded the exact reviewed core as `globalThis.CueLab`; the new file reads only that supplied library and exports `globalThis.CueLabChangeReview`; it does not load further scripts or alter CueLab. This compatibility is tested in an isolated Node VM, not by deploying to the public HTML or claiming browser/runtime/visual QA.
- Capture the dependency's `compare` function once at adapter initialization (unbound; existing core is pure). Require a non-null object of type object, a function-valued compare and exact numeric `MAX_TEXT_LENGTH === 480`; missing, thrown loading/access, or wrong interface refuses fixed `ChangeReviewError("dependency_unavailable")` with no adapter export. This is an interface check, not byte authentication; the separately reviewed exact source inventory pins dependency bytes. CommonJS loader/cache and browser-global script order, runtimes and source checkout remain trusted. Do not create or mutate the original library, require cache, loader, environment, or caller globals other than the new named export. Export an immutable (Object.freeze) API with exactly `compareChange`, `ChangeReviewError`, `MAX_TRANSPORT_UNITS` (=2048). No claims of hostile same-process JavaScript, cross-realm object, Proxy, tampered global, or dependency-substitution protection.

## 2. Closed single-intent input and refusal precedence

`compareChange(change)` takes one same-realm ordinary non-array record whose prototype is exactly the adapter realm's `Object.prototype` or null. Accept frozen/sealed ordinary objects and null-prototype own records; reject arrays, null, primitive, wrapper, class/custom prototype, cross-realm plain object passed directly, or missing/extra own keys (including symbols or nonenumerable additions). Ordinary data keys must all be own enumerable **data** descriptors (no getter/setter); writable/configurable flags are immaterial. Obtain own descriptors once, validate own keys including symbols and descriptor shape, and capture their primitive values without invoking property getters. This prevents accidental accessor/repeated-read behavior for ordinary records, not a sandbox: exclude hostile Proxies or mutated intrinsics from trusted use; proxy traps may execute during introspection. If ordinary introspection throws, use fixed `invalid_change`; do not echo original errors. There is no JSON parser or duplicate-key detection in this in-memory adapter; callers must validate duplicate serialized keys before constructing records.

Exact six string field names (case significant, order immaterial):

| Field | Meaning |
|---|---|
| schema | primitive string exactly `cue-lab-time-code-change-input/1` |
| kind | primitive string exactly `clock` or `identifier` |
| reference | shared original written field/context |
| baseline | existing candidate written field |
| proposed | new candidate written field |
| stipulatedCue | shared exact caller-supplied cue; string value, not a guessed canonical time or normalized digit string |

All four reference/baseline/proposed/stipulatedCue are exact primitive JavaScript strings (not String wrappers, numbers, null, boolean, objects, etc.), each **0 through 2,048 UTF-16 code units inclusive** using native JS `String.length`. No aggregate budget because only one fixed pair of comparisons. This is a separate transport bound, **not** a new field-grammar cap. Preserve exact strings and do not trim, normalize Unicode, substitute, truncate, parse a cue separately, or infer context/type. Even empty, malformed, ambiguous, surrogate/control-containing, invalid stipulated cue, or >480 but <=2048-unit surfaces are passed unchanged to original `CueLab.compare`; original reference and candidate limits and reasons are retained. Original 480 is UTF-16 units, not Unicode scalar count (supplementary scalar uses two). A >480 candidate yields original `text-too-long`; an overlong reference with an otherwise within-limit candidate yields original `invalid-text` according to existing precedence. The 2049th transport unit causes fixed refusal before any comparator call, not truncation or invented abstention. A wrong-but-string stipulated cue may lead to original reference-not-resolved or another existing earlier refusal; no re-adjudication.

Ordered refusal precedence, `ChangeReviewError extends Error`, name `ChangeReviewError`, own `code` and Error message equal one of these fixed codes (no raw input/path/exception or cause):
1. Ordinary-record/prototype, all exact own key names, enumerable data-descriptor checks/introspection failure → `invalid_change`.
2. Exact schema → `invalid_schema`.
3. Closed exact kind → `invalid_kind`.
4. Check all four primitive string types → `invalid_text`.
5. Check all four lengths → `text_transport_limit`.
6. Only then capture one shared intent and two immutable primitive candidate values. No input mutation or later input property access. All input refusals have zero comparator calls.

## 3. Exact existing comparison and result

Call the captured exact original function for baseline first:
`compare(kind, reference, baseline, stipulatedCue)`.
Then proposed:
`compare(kind, reference, proposed, stipulatedCue)`.
Exactly once per side on a successful call, no extra score, retries, repair or fallbacks. Check each returned envelope immediately before proceeding: exact same-realm ordinary non-array record (Object.prototype or null), exactly own enumerable data keys `state`, `reason`, `observed`, `detail`, state exact primitive string in `accept`, `reject`, `abstain`; reason and detail primitive strings; observed primitive string or null. Do not validate semantic relationships within this trace or reinterpret any reason/observed value. A comparator throw → `comparison_failed`; malformed returned envelope (including introspection failure) → `unexpected_comparison_result`. A failure on baseline does not call proposed; a failure on proposed returns no partial report. No exception stringification. Existing trusted comparator never needs to throw for valid supported transport; these are separate fault-injection boundaries, not alternative core behavior.

Return a **fresh** ordinary JSON-compatible record, exact ordered keys `schema`, `kind`, `proposal_status`, `baseline_comparison`, `proposed_comparison`, `transition`, `flags`. Schema `cue-lab-time-code-change-result/1`. Kind unchanged closed string. Retain original baseline/proposed trace objects exactly, with no added/removed/reordered fields or copies; no alias to caller input text record, no cached or shared output between normal subsequent calls with the exact original comparator. Comparator results can expose literal code/time in observed; no anonymity or disclosure guarantee. No added raw full reference/baseline/proposed strings. No serialization or arbitrary file I/O.

Transition exactly `{baseline: baseline.state, proposed: proposed.state}` in this order (lowercase existing states). Flags exactly `{lost_accept: baseline.state === "accept" && proposed.state !== "accept", newly_rejected: baseline.state !== "reject" && proposed.state === "reject", newly_unresolved: baseline.state !== "abstain" && proposed.state === "abstain"}`, ordered as shown and exact booleans. Same meanings as separate Python gate but no shared schema or pooled results.

Proposal status (one proposed field only):
* proposed reject → `BLOCK_PROPOSED_REJECT`;
* proposed abstain → `REVIEW_PROPOSED_ABSTAIN`;
* proposed accept → `ALL_WRITTEN_CHECKS_ACCEPTED`.

An already unsafe baseline cannot excuse an unsafe proposal. An unresolved baseline becoming accepted only means the proposed written check accepted, not corrected speech, permission to send or actual production reliability. No inference of spoken time, natural-language semantics, real model error, confidence or population accuracy. No per-route matrix/aggregate or invented cross-route comparisons; this is only one clock **or** one identifier pair, suitable for a future browser strip using genuine runtime QA.

## 4. Constructed regression scope

The visible six authored examples supply all nine ordered transitions per example (54 pairs). Twenty-four additional invented technical boundary pairs, 61 malformed JSON-compatible inputs and 18 separate boundary recipes exercise the exact original Core traces, fixed refusals and mock dependency behavior in CommonJS and isolated Node VM. Direct original Core trace and result expectations were fixed before adapter implementation. Existing Core controls remain separate. This is not implementation of new grammar, live browser/runtime/visual testing, model quality or actual speech evaluation. See [local usage](CHANGE_REVIEW.md).
