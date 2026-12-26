# Edit size is not field retention

**Retrospective audit of five existing written-control cohorts.** One small token edit can change the stipulated fee, time or identifier; a larger written rewrite can retain it. Here we ask whether one simple normalized edit-size screen separates the already-authored Accept and Reject decisions in Cue Lab's visible, narrow written policies. This is not a speech, model, language-coverage or real-world error benchmark.

## Method

The fixed public source basis is commit `76ec91938568c1ef82c0bd1d626c5de2f2ddfe05`. Use all 18 authored browser cases (six examples, three variants each) and all rows in the four existing reviewer-control cohorts linked below. No new or development examples, no outcome-based selection, no recordings or model outputs. The original, unchanged comparators are replayed first; their decisions must agree with the existing authored labels. Labels are checked *after* comparison, not supplied to the comparator.

For each pair with string reference and candidate and at least one reference token:

1. Split each side on default Python Unicode whitespace (`str.split()`), without case-folding, punctuation removal, normalization or repair.
2. Compute unit-cost Levenshtein distance on these exact tokens (insertion, deletion and substitution each cost one); cross-check rolling-row and full-matrix implementations.
3. Divide by the nonzero number of reference tokens using an exact rational number. Ratios may exceed one. For illustration, the **size screen passes** when the ratio is at most 1/2.

Huber and Waibel (2024), [Handling Numeric Expressions in Automatic Speech Recognition, §4](https://arxiv.org/html/2408.00004v1#S4), describe a 0.5 WER-based fallback for their ASR postprocessing setting. Our half-cutoff is analogous only. We do not replicate their tokenization, data, models or WER calculation, and do not assess their method's performance.

## What happens at the illustrative cutoff?

A, R and U denote the unchanged written comparator's Accept, Reject and Abstain. Each cell below is the number **passing the size screen / eligible controls with that written decision**, not an estimate of correctness or a speech error rate. The final column lists exact ratios observed for both an A and an R in that same cohort.

| Existing constructed cohort | All controls | A | R | U | Exact A/R ratio collisions |
|---|---:|---:|---:|---:|---|
| [Browser catalog](../data/examples.json) | 18 | 6/6 | 6/6 | 6/6 | 1/6, 1/3 |
| [Numeric INR](../currency-lab/reviewer-controls.json) | 60 | 9/16 | 11/16 | 25/28 | 1/3, 2/5, 3/5, 6/5 |
| [INR words](../currency-words/reviewer-controls.json) | 72 | 10/18 | 10/18 | 30/36 | 1/10, 3/2, 7/3 |
| [Tagged Hindi clock](../hindi-clock/reviewer-controls.json) | 72 | 18/18 | 18/18 | 32/35 | 1/6, 2/7, 3/8, 3/7, 1/2 |
| [Civil date](../civil-date/reviewer-controls.json) | 152 | 36/36 | 24/24 | 73/86 | 2/5 |

Inventory accounting only: 374 existing controls were replayed, 367 can be scored by this edit metric, and seven non-string input pairs (one clock U and six date U) are excluded from the edit calculation but remain in their original cohort totals. There are no empty-reference-token exclusions. The cohorts are reported separately, not pooled as a performance score.

**No single cutoff on this edit ratio can pass all eligible A and block all eligible R within any of these five cohorts:** each has an exact A/R ratio collision. The half-cutoff also passes many unresolved cases. A size-screen pass is therefore not a typed acceptance; an abstention remains its own outcome, not a presumed error. On these specific constructed controls, a typed written check supplies information the single edit-size measure cannot distinguish.

## Reproduce the audit

From a trusted POSIX checkout with Python 3.12+ and installed Node, verify the release first, then run the separate optional research command:

```sh
python -I -S -B tools/verify_release.py
python -I -S -B tools/edit_size_audit.py
```

The [optional script](../tools/edit_size_audit.py) accepts no input arguments. It checks eleven fixed fixture/comparator dependency byte hashes before and after the replay; Python compiles the checked comparator bytes and Node runs the checked Core bytes in a local VM, not a browser. The unchanged INR word comparator retains its own pinned numeric-reference loader. This is a fixed-source research tool for a trusted checkout, installed interpreters and OS, not a general untrusted-input or concurrent-adversary sandbox. It writes one compact JSON summary to stdout: separately reported cohort totals, eligible/excluded-by-reason counts, exact pass counts, zero/min/max ratios, collisions and whether a lower-is-better cutoff could separate all eligible A/R. It does not emit individual source fields, values, row identifiers, original comparator traces or arbitrary errors. No file writes inside the checkout, network, provider, audio or user data are needed. Keep any redirected report outside the verified source.

The audit is **retrospective on visible, authored policy controls**, not blind independent validation or a claim that the labels are independently correct in natural conversation. It motivates a complementary written-field gate with explicit uncertainty; it does not establish that WER is useless, that the selected controls represent a population, or that Cue Lab improves any ASR/TTS model or provider. See [the broader evaluation methodology](METHODOLOGY.md) for what independent spoken-reference and listener evidence would still be needed.

