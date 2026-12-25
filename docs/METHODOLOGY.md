# Cue Lab: evidence that matters when evaluating spoken information

**Methodology note · 25 December 2026**

Scope: public literature and a proposed evaluation design. The interactive lab contains invented *written* examples only. This is a prospective design; no measured provider result or recording appears in this note.

## Why evaluate the field, not just word error?

A transcript can differ in spelling while retaining a clock time, yet changing an access code by one digit can invalidate the information. This motivates a typed, selective written-field comparator, with explicit uncertainty rather than a forced binary result. It is a narrow illustration of a larger speech-evaluation problem, not an acoustic measurement.

Sarvam’s [7 February 2026 Bulbul V3 report](https://www.sarvam.ai/blogs/bulbul-v3) describes a [robustness prompt benchmark](https://huggingface.co/datasets/sarvamai/tts-robustness-benchmark/blob/c61f8aaa61f59d401a5306a08f369bd25a1d7025/README.md) with minimum character error rate across alternative spoken forms and transcription candidates, alongside separate human assessment of missing words, mispronunciations and extra content. Cue Lab complements these assessments at a different boundary: it compares explicitly declared written values, abstains on unsupported forms, and can bind a comparison to exact selected source lines. These local checks neither reproduce Sarvam’s speech evaluation nor establish what a listener heard.

Recent public research gives four complementary reasons for separating the evidence:

| Source | What it establishes in its own setting | Implication for a future Cue Lab study |
|---|---|---|
| Tee et al., 2025, [SP-MCQA](https://arxiv.org/abs/2510.26190) (preprint) | Passage-level comprehension of important information can diverge from word error rate. | Ask listeners what information they perceived, rather than whether a machine transcript looks similar. Do not use WER alone as a task-level measure. |
| Pine et al., 2025, [Practical & Contextual Speech Synthesis Evaluation](https://www.isca-archive.org/ssw_2025/pine25_ssw.html) | Contextual, time-aligned error labels and severity can make listening assessments more useful than a naturalness score alone. | Retain an exact field, an optional error interval, use-case severity, and a reason annotation. Avoid a single omnibus score. |
| Borodin et al., 2026, [Measuring the Verifier's Floor](https://arxiv.org/abs/2610.31470) (preprint, submitted to ICASSP 2027) | Recognition error on independently spoken references and disagreement between recognizer families complicate attributing apparent rare-word errors to synthesis. | Establish a recognizer floor on independently annotated spoken references; use a second recognizer as evidence, not as ground truth. Do not selectively exclude hard items because recognizers fail on them. |
| Taylor & Richmond, 2021, [Confidence Intervals for ASR-Based TTS Evaluation](https://www.isca-archive.org/interspeech_2021/taylor21_interspeech.html) | In historical English Blizzard Challenge tasks, recognition-based comparisons can become more stable with many stimuli. | Retain paired observations, show sample sizes and uncertainty, and do not extrapolate a result from that setting to another language, domain or few prompts. |

These sources investigate different tasks, populations, and study designs. Their numerical findings should not be combined or treated as expectations for another service.

Task-sensitive ASR evaluation found ordinary WER was less closely associated with downstream named-entity detection performance than a task-specific metric in its ETAPE setting ([Ben Jannet et al., 2015](https://www.isca-archive.org/interspeech_2015/jannet15_interspeech.html)), motivating explicit checks of the intended written field. The selective-prediction distinction between deciding and abstaining motivates reporting decisive coverage separately from wrong decisions on fixed written controls ([Geifman and El-Yaniv, 2017](https://papers.nips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html)); these deterministic rules carry no calibrated risk guarantee. Research on Indic normalization errors and orthography-informed variants ([Manohar and Pillai, 2024](https://aclanthology.org/2024.emnlp-main.607/); [Bhogale et al., 2026](https://arxiv.org/abs/2603.00941v1)) motivates independently reviewed, predeclared permissible forms without erasing meaning-critical characters; the present invented Hindi written fields have not received independent fluent linguistic review and are not a speech benchmark or a validated Hindi-language evaluator.

## Proposed evidence ladder (not executed by this note)

1. **Lock the intended information.** Choose scenarios before evaluating. Specify field type, value, relation, surrounding event and permitted notation. Keep written-equivalence controls separate from acoustic items.
2. **Validate written decisions.** Run deterministic property checks over the limited grammar, then a separate fixed contrast set featuring plausible ambiguity and changed values. Report decisive coverage and false-decision counts, keeping unsupported cases unresolved. Passing constructed assertions is software verification, not a population accuracy estimate. The included generated property cases exercise only the current fixed written grammar.
3. **Measure recognizer behavior.** Use a separately consented or appropriately licensed, reference-annotated recording set in each language and domain to characterize errors of the same ASR pipeline. Maintain an independently chosen second recognizer if feasible. Do not train or select on the held-out examples.
4. **Evaluate speech with independent listeners.** Randomize condition labels and item order, withhold the intended text and recognizer output, and ask listeners to enter the exact perceived field, relation and uncertainty. For code-like fields preserve literal digits; for clock-like fields separately record hour, minute and daypart or "not heard". Optional error interval and severity annotations are distinct from naturalness preference. Ensure language-matched human review and note prior exposure. No human scores exist until real responses are collected and verified.
5. **Adjudicate, don't overwrite.** Compare machine transcript, second recognizer and human observations after sealing the initial labels. If evidence conflicts, preserve the unresolved state and original observations. Never silently change the matching rule on already scored material.
6. **Report the paired structure.** A prompt with several repeats is not several independent prompt types. Report per-case outcomes, replicate stability, errors by field and uncertainty causes; resample cases rather than treating all clips as independent. For small curated studies, call results conditional on those scenarios, not general performance.

## Claim boundary

Written comparator output answers only whether an authored field fits the narrow written rule. A transcribed field mismatch may arise from synthesis, recording, recognition, formatting, or scoring. Listener observations are required for a conclusion about what was heard. A public mock-tested API client establishes a software contract in a controlled test, not live service quality.

**Next engineering objective:** make audit decisions and their limits reproducible from the source while keeping any future separately collected evidence, identities, recordings and permissions outside the standalone public browser demonstration.

The optional [blinded listener audit template](../listener-audit/README.md) provides a future metadata/response structure and offline validator. Its bundled worksheet is entirely unfilled, with fictional clip IDs and no audio, listener identities, or observations. Structural validity is not proof of blindness, listening, or correctness. For independently randomized presentation orders, the separate [two-record concordance guide](../listener-audit/CONCORDANCE.md) explains why original records stay sealed and only separately aligned typed projections can be compared.
