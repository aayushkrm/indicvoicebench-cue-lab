# Keep a complete written variant atomic

**Retrospective audit of two existing constructed reviewer cohorts.** When two written variants represent the same stipulated value, a developer must not assume their individual formatting parts can be freely recombined. In Cue Lab, a declared order/hour-cycle tag and its **complete** written body form one unit. This audit intentionally constructs the unsafe cross-combination, using only our existing invented date and clock controls.

## Why this design boundary matters

Bhogale et al., [Towards Orthographically-Informed Evaluation of Speech Recognition Systems for Indian Languages](https://arxiv.org/html/2603.00941v1), distinguish legitimate written alternatives, transcription errors and context-dependent acoustic ambiguity (§3); discuss ITN alternatives such as numeric and date forms (§4.1); and construct context-aware variant groups with subsequent review (§4.2). Their §6.2 discusses remaining contextual ambiguity, and the [authors' public variant-generation prompt](https://github.com/AI4Bharat/OIWER-Orthographically-Informed-Benchmarking-for-ASR/blob/master/prompts.py) explicitly treats complete structured units atomically. One author lists a Sarvam AI affiliation; this is prior research, not a Sarvam evaluation or endorsement of this project.

[SCRIBE, §§3.1–3.3](https://arxiv.org/html/2605.20712v2), already distinguishes typed numeral and other error categories in transcript assessment, with error counts using a shared total-token denominator. Our selected fixed written-field pairs and their Accept/Reject/Abstain outcomes have a different denominator and purpose.

These motivate preserving correlated structured information. **We do not implement, run, compare against or find a defect in OIWER or SCRIBE.** The deliberately unsafe factoring below is an application anti-pattern constructed by us, not something attributed to either system. No third-party corpus, examples, implementation or model output is used.

## Method: compare the two intact forms, then cross only their bodies

The fixed public source basis is commit `ebc9a109cfc05d95c61dd53068667eba15b9fe2e`. Replay every row of the [civil-date reviewer controls](../civil-date/reviewer-controls.json) and the [tagged Hindi clock reviewer controls](../hindi-clock/reviewer-controls.json) through the corresponding unchanged comparator with the original independently stipulated value. The original decision must agree with the visible authored label; the label is not a comparator input.

Within each cohort separately, select **all** originally accepted pairs whose reference and candidate use distinct declared tags and have different complete written bodies. Same-tag pairs and distinct-tag identical-body pairs are counted separately and excluded. Do not select by the result of crossing.

For an eligible pair, let its two already intact variants be `prefix A + body A` and `prefix B + body B`. Each exact prefix includes its original context label, machine tag and separating syntax; each complete body includes all original characters through its terminal punctuation. Keep the original reference and stipulated value fixed in all comparisons:

| Candidate | Original body A | Original body B |
|---|---|---|
| Original prefix A | Intact reference | Constructed cross |
| Original prefix B | Constructed cross | Intact candidate |

The original candidate check already covers one diagonal; also compare the intact reference as candidate for each eligible pair. Evaluate each off-diagonal exactly once by swapping the complete bodies while retaining their destination prefixes. No retagging, trimming, normalization, inference or repair is performed. Both intact forms have the same exact context and a valid stipulated reference. The toy tags are technical metadata for this narrow written policy, not language labels or suggested speech forms.

Cross-check the selected intact forms and every crossed candidate using an independent limited oracle: exact declared date order/width and separator with standard-library proleptic Gregorian date validity, or explicit clock hour-cycle/daypart and independent minute-of-day arithmetic. The oracle decodes only uniform ASCII/Devanagari digits in its own computation; it does not change the original comparator inputs. Its scope is these fixed constructed bodies and stipulated values, not a general linguistic or date/time parser.

## What the actual written replay found

A, R and U are the original comparator's Accept, Reject and Abstain. Counts refer to these two separate cohorts, not speech error rates or pooled model performance.

| Existing cohort | Original A / R / U | Excluded same-tag / distinct-tag same-body A | Eligible pairs | Intact comparisons A / R / U | Crossed comparisons A / R / U | Pairs with both crosses non-A |
|---|---:|---:|---:|---:|---:|---:|
| Civil date (152 controls) | 36 / 24 / 92 | 12 / 0 | 24 | 48 / 0 / 0 | 0 / 16 / 32 | 24 / 24 |
| Tagged Hindi clock (72 controls) | 18 / 18 / 36 | 2 / 0 | 16 | 32 / 0 / 0 | 0 / 0 / 32 | 16 / 16 |

The constructed crossed-date decisions break down as follows: eight DMY/MDY pairs give 16 valid but different dates (R); eight DMY/YMD and eight MDY/YMD pairs give 32 unsupported order/width combinations (U). All 16 h12/h23 clock pairs give 32 unsupported cycle/body combinations (U). The independent oracle agrees with the unchanged comparator for the tested intact and crossed forms.

Every eligible pair in each cohort has **both crossed candidates non-A**, despite both intact candidates being A. This is a fixed, retrospective illustration of loss of correlation between metadata and body. A supported different field rejects; an unsupported combination abstains for review, not a guessed repair. It motivates preserving whole independently reviewed variants instead of combining their tags and bodies independently.

## Reproduce the local audit

From a trusted POSIX checkout with Python 3.12+ (and installed Node for the release verifier):

```sh
python -I -S -B tools/verify_release.py
python -I -S -B tools/atomic_variant_audit.py
```

The [optional research script](../tools/atomic_variant_audit.py) accepts no input arguments. It checks all four fixed fixture/comparator dependency hashes before and after the replay, compiles the checked comparator bytes, uses the independent calendar/clock oracle and emits only the aggregate cohort and tag-pair counts as compact JSON. No raw fields, typed values, row IDs, traces or arbitrary errors are returned. This is a fixed-source tool for a trusted checkout, ancestors, installed interpreter and OS, not a generic untrusted-input or concurrent-adversary sandbox. No network, provider, credentials, audio, user data or checkout writes are required. The report uses one checked stdout write; discard partial/absent output on failure rather than retrying automatically. Keep redirected reports outside the verified source.

This is a constructed, visible-control **retrospective written-policy** audit, not a blind independent test, evidence of language coverage or linguistic correctness, a claim about what anyone heard, an ASR/TTS model benchmark, a population error rate, or comparative metric superiority. The [broader methodology](METHODOLOGY.md) and [separate edit-size audit](EDIT-SIZE-AUDIT.md) explain complementary evidence boundaries.

