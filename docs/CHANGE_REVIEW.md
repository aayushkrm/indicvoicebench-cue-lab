# Local clock/code change review

Compare a baseline and proposed **written** cue against the same explicit reference and stipulated cue using the unchanged browser comparator. Useful in a local JavaScript development workflow where losing a meridiem or a leading zero deserves review. This is a separate pure in-memory Node-compatible module; the browser page still compares one candidate at a time. It is not a browser feature, new grammar, automatic rewrite, speech claim or release authorization. The [Python script-change gate](../field-batch/README-GATE.md) continues to cover its own five different routes.

## Try the same intended cue before and after a change

From the trusted reviewed source root with Node:

~~~sh
node <<'JS'
const {compareChange}=require('./src/cue-change-review.js');
const report=compareChange({
  schema:'cue-lab-time-code-change-input/1',
  kind:'clock',
  reference:'The gallery shutters lock at 21:46.',
  stipulatedCue:'21:46',
  baseline:'The gallery shutters lock at 9:46 PM.',
  proposed:'The gallery shutters lock at 9:46.'
});
console.log(report.transition, report.proposal_status);
JS
~~~

Expected: the baseline accepts, the missing AM/PM in the proposal abstains, and the single-field written review is `REVIEW_PROPOSED_ABSTAIN`. A wrong supported value yields `BLOCK_PROPOSED_REJECT`; all proposed written checks accepted (here one field) yields `ALL_WRITTEN_CHECKS_ACCEPTED`, not permission to deploy or send a script. The report retains both complete original Core traces including reason/observed values, lowercase transitions, and three flags: `lost_accept`, `newly_rejected`, `newly_unresolved`. An unsafe baseline never excuses an unsafe proposal. It is not a pooled score.

## Boundaries

Exactly six own enumerable data fields in one same-realm ordinary record, with closed type `clock` or `identifier`. Capture all primitive string surfaces and cue before making exactly one original compare call per side. Separate 2,048 UTF-16-unit transport limit: strings above the original 480-unit comparator cap but within transport bounds still receive the original comparison and original abstention reason; no truncation, type inference, normalization, cue guessing or fallback. A malformed input produces a fixed `ChangeReviewError.code` with no partial report. The caller owns serialized JSON parsing and duplicate-key validation. Reports may contain original literal typed values such as a code; keep caller data appropriately private.

CommonJS loads only the fixed reviewed sibling. The optional global form expects the exact reviewed Core already loaded as `CueLab` and exports `CueLabChangeReview`; no existing HTML/build or browser/UI behavior changes. Trusted checkout, ordinary same-realm objects, loader/cache and runtime are required; no hostile Proxy/same-process or security certification claim. No DOM, arbitrary file paths, network, credential, provider call or new browser session. See [exact policy](CHANGE_REVIEW_POLICY.md).

## Verify offline

~~~sh
node tests/test_change_review.cjs
~~~

The separate scope checks 54 visible constructed pairs (all nine ordered transitions on each of six existing examples) and 24 additional invented technical boundary pairs, exact full output in CommonJS and isolated Node VM, 61 malformed JSON-compatible inputs in each, and 18 dependency/descriptor/fault boundary recipes. Direct existing Core expectations were fixed before adapter implementation. These are constructed regression checks, not independent linguistic validity, measured speech/model or human observations, or browser runtime QA. The unchanged 40 Core controls and 66,920 constructed properties remain separate in the [release verifier](RELEASE_VERIFICATION.md).
