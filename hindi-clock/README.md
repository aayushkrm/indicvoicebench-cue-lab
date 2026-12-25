# Optional Hindi tagged schedule-field lab

An offline, narrowly typed written-field example. Compare the minute of day in two invented Hindi-labelled schedule records, each with an explicit **machine hour-cycle tag**, using a stipulated reference minute and an unchanged context label. The two supported digit sets (ASCII and Devanagari) must be uniform within each numeric clock token. The bracketed tags are artificial technical metadata: neither official Hindi time notation nor words that a speech recognizer is expected to produce.

~~~python
from hindi_clock import compare
from pprint import pprint

pprint(compare(
    "कार्यशाला का आरंभ समय [h23]: १०:१५।",
    "कार्यशाला का आरंभ समय [h12]: 10:15 am।",
    stipulated_minute=615,
))
~~~

Run from this directory with Python standard library only. Both explicitly tagged forms resolve to the exact minute 615 in the same invented context: **ACCEPT**. A supported different value is **REJECT**; invalid notation, missing/unknown machine tag, mixed/unsupported digits, uncertain or different context, invalid stipulation or reference mismatch produce **ABSTAIN**, not a guessed meaning. The parser never repairs text or infers a daypart from a bare hour. Supported side traces retain exact mode, digit script, minute-of-day, canonical clock, input hour/minute and meridiem; unsupported numeric values stay null.

The [precise policy](POLICY.md) specifies three exact Hindi labels (wording naturalness remains unverified by independent fluent reviewers), required literal h23/h12 tags, strict colon/width/day-period grammar and the exact two digit codepoint sets. It cites Unicode and CLDR release 47 for numeric characters and hour-cycle conventions. The grammar is an invented typed-field contract, not official locale notation, a complete CLDR parser, general Hindi language/ASR or speech evaluation. A tagged h23 token may resolve 10–12 hours without AM/PM precisely because its explicitly declared format is supplied; it does not make untagged natural text unambiguous. No guessed metadata, date, time zone, event relation, fuzzy normalization or automatic fallback. Comparison applies only inside its exact stipulated context.

The pure comparator and in-memory control evaluator require no network, credential, arbitrary input-file loader or CLI and do not touch a prior comparator. The existing browser page, six public tool fixtures, time/code checker and INR labs remain unchanged.

## Reproduce the visible constructed checks

From the repository root:

~~~sh
python -B -m unittest discover -s hindi-clock -p 'test_*.py' -v
~~~

- **Development controls:** 120/120 decision labels and 240/240 side-value/null labels matched, 30 Accept / 30 Reject / 60 Abstain; 60/120 decisive, no observed false decisive labels on this authored development set.
- **Separately authored reviewer controls:** 72/72 decisions and 144/144 side-value/null labels matched, 18 Accept / 18 Reject / 36 Abstain; 36/72 decisive, no observed false decisive labels. All 113 supported side traces passed component/canonical-minute arithmetic checks and the 31 unsupported side traces retained null numeric fields. The reviewer wrote controls from the policy before seeing the implementation. They are now a **visible fixed regression set**, not a new blind holdout or a native-language population sample.
- **Twelve regression methods:** all 1,440 minute values in the two allowed scripts under h23; h12 across both digit scripts and permitted width/meridiem-case generation choices; paired exact same/changed value comparisons for every minute; numeric-range rejection grids, mixed digit masks and unsupported Unicode/control/spacing/context boundaries; exact stipulation and abstention trace guards, strict in-memory evaluator, and both visible cohorts. These are deliberately finite constructed grammar/format checks, not independent observed language examples.

See [QA.json](QA.json) for exact scoped counts. Both visible cohorts preserve original invented inputs, stipulations, decisions and side labels; their outer fixture metadata and row IDs are neutral. Comparator function bodies and evaluator are unchanged from the reviewed implementation. No public browser change or actual model/human result is claimed. Do not pool the development and reviewer counts into an accuracy measure. Supported written formatting is not evidence of correctly spoken Hindi, recognizer quality, human comprehension or realistic language coverage.
