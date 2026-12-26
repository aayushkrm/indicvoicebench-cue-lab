# Place the written gate in a voice workflow

A booking reminder can contain a plausible fee, a start time, and an enrollment date. One wrong required field can make the whole proposed script unsuitable for review even when the other two fields resolve. The existing gate checks rows supplied by the caller; it cannot know a required row was omitted.

**Run the fixed local recipe** from the verified trusted POSIX checkout's root, Python standard library only:

~~~sh
python -I -S -B field-batch/voice_pipeline_recipe.py
~~~

The recipe executes the actual [bounded stdin gate](README-GATE-STDIN.md) for three invented, manually projected records. It checks exact original report bytes and exits, then displays each task's required field count, decisions and reason codes in a concise summary. The recipe exits 0 only if its fixed checks pass and the complete local ASCII/LF summary write succeeds; that is different from the three underlying gate outcomes.

| Invented written task | Fee | Start clock | Enrollment date | Gate outcome |
|---|---|---|---|---|
| All retained | INR 86.07 unchanged in word notation | 17:42 → 5:42 pm | 2032-09-06 → explicit DMY 06/09/2032 | 3 accept; exit **0** |
| Changed + unresolved | INR 84.06 → 84.07 | 19:28 → bare 7:28 in h12 mode | explicit DMY 08/03/2034 → MDY 03/08/2034 | 1 accept, 1 reject, 1 abstain; exit **10** |
| Unresolved only | INR 51.09 unchanged in word notation | 08:17 → bare 8:17 in h12 mode | leap day 2036-02-29 → explicit DMY 29/02/2036 | 2 accept, 0 reject, 1 abstain; exit **11** |

The [exact invented input records](voice-pipeline-examples.json) contain all three field rows per completed case. The amounts are checked in integer paise; the schedule time and date use independent stipulated values and expressly supplied machine-format tags. These are **handwritten projections**, not extracted utterances, natural speech, actual transcripts or linguistic validation. Never insert technical tags into spoken text or guess a tag from an ambiguous transcript.

The recipe also demonstrates three holds *before* invoking the field gate: a missing enrollment-date row, no completed bound recognition final, and a final whose binding is unavailable. These are illustrative caller-side prerequisites, not observed provider events. A missing required field is not an abstained parser outcome. The gate intentionally cannot detect a task field that its caller never supplied. Per-task counts are distinct from actual speech quality or an aggregate success rate.

## Where to use it

1. **Before optional Bulbul synthesis:** independently stipulate required field IDs, values, context and route. Preserve the original proposed text and the exact post-formatter text. Have an authorized developer explicitly project each required field from both written surfaces into the existing supported grammar. Check required-ID completeness and binding *before* supplying the rows to the gate. A missing row or an uncertain projection holds the task for review. Do not automatically extract or rewrite fields. This checks only supplied field projections, never negation, relation, or the entire script.
2. **After separate Saaras recognition:** retain the unchanged recognition output and mode/transport/artifact provenance in the authorized application. If streaming, bind the completed final to the correct session, utterance and selected configuration using the application's recorded state. Never relabel an interim transcript or truncated turn without a final as a completed observation. The official [Realtime API](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-streaming) applies the selected mode to the final transcript, rather than the interim output. The [Pipecat production guide](https://docs.sarvam.ai/api/integration/pipecat-production-guide) distinguishes a cut-off utterance and a reconnect. This recipe does not implement streaming, events, recognition or prove any final's authenticity. A final is still recognition output, not proof of what a listener heard.
3. **Route the written review:** invoke the existing CLI once only after the complete required set is valid. Check successful delivery of the full JSON, its schema/row identities and matching exit code. Exact supplied field acceptance does not authorize a send, payment, booking, synthesis, tool call or deployment. Independently require any applicable consent, evidence and confirmation. Prism advisory, if separately requested, remains a review aid and cannot override the typed result.

Illustrative **application pseudocode** (the actual developer must establish these prerequisites independently; none of these actions are implemented here):

```text
lock intended field IDs and reference values before evaluating
if this is recognition review and no completed final bound to the intended artifact/turn/config:
    HOLD for review; preserve missing/partial/unbound state; do not call the gate
if manually reviewed projections do not cover exactly the required fields:
    HOLD for review; do not call the gate
run the unchanged written gate on the complete projected change set
if exit is 10 and complete matching report: HOLD for correction
if exit is 11 and complete matching report: HOLD for ambiguity review
if exit is 0 and complete matching report: all supplied written checks accepted only
otherwise: HOLD for local error; discard any partial report bytes
never treat any of these states as permission to execute the real task
```

The [original gate guide](README-GATE.md) describes the exact traces and reject precedence. Keep independently authorized real values, original text, audio and reports private; this repository contains only constructed examples and mock integrations. You can retain a local report for later inspection in an external private directory, not inside the checked source tree.

## Why this boundary matters

The upstream Pipecat [midnight formatter correction, merged 24 December 2026](https://github.com/pipecat-ai/pipecat/pull/7650) illustrates why a developer may want to inspect representation *before* synthesis, not automatically attribute all cue differences to the speech model. This is a deterministic formatter issue, not a claim about Sarvam's acoustic performance. [VoiceCodeBench v2, §§3,5 (2026 preprint)](https://arxiv.org/html/2608.28916v2) distinguishes recoverability of individual values from success of a complete English-workplace recording and evaluates only final transcripts in streaming. Its audio recordings, LLM verification and empirical results are not replicated by this constructed example. The narrow local gate is complementary: it reports typed written-field states and missing task coverage without making a speech/model claim.

## Local output boundary

The recipe writes the completed summary once to the actual CLI stdout (fd 1), with an exact byte-count check and no buffered-stream fallback. A missing, redirected Python stream or failed/short local write returns **3** with the fixed best-effort stderr diagnostic `recipe_output_failed`; recipe/check failure remains **1**, and unsupported arguments **2**. Diagnostics are attempted once on the actual stderr (fd 2) and cannot change the primary exit or trigger a retry. Discard partial or absent report bytes; bytes already written cannot be undone, and a complete local write is not proof of receipt by a separate reader. Preserve separate stdout/stderr captures if the caller needs to distinguish them. The recipe never reruns a gate call to recover output delivery.

## Reproduce the example check

The runner loads only the exact bundled example and checks its digest and the existing sibling CLI digest before the fixed executions. No arguments, custom paths, output files, model defaults, credential use, real API/network, playback or actual transaction. Trust the checkout, ancestors, interpreter, OS and absence of concurrent same-user modification; in this fixed example the subprocess captures small trusted output before comparing its exact length and digest and applies a 10-second child timeout. This is not a generic resource sandbox or a streaming output bound. The example does not accept caller input, and the original CLI and comparison policies are unchanged.

~~~sh
(cd field-batch && python -B -m unittest -q test_gate_stdin_recipe)
~~~

The [release verifier](../docs/RELEASE_VERIFICATION.md) runs the existing stdin transport methods plus three composed recipe methods, including actual descriptor and injected report/diagnostic-output failures. This is an offline regression, not real speech, human listening, model quality, browser validation or production readiness.
