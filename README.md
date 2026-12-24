# IndicVoiceBench · Cue Lab

A small standalone research illustration about meaning-critical written fields. A clock time can have equivalent written forms; a literal access code cannot safely lose leading zeroes. The interactive lab exposes three outcomes—Accept, Reject, Abstain—and a compact reason trace.

## Open it

Open **index.html** in an ordinary browser. Choose one of six invented examples, compare a candidate surface and inspect the typed field decision. Everything runs locally. The examples are authored to illustrate the rule, not collected from any real service, and contain no recorded audio, model response or measured model quality.

## Method and limitations

The illustration uses only its fixed affirmative, authored reference contexts. The narrow rule distinguishes a clock from a literal digit string. It requires a single supported exact clock-time relation or typed code field, valid range, explicit disambiguation when needed, and unchanged surrounding event context. Different values reject; unsupported notation and ambiguous context abstain. It does not adjudicate arbitrary reference contexts, modality, contradiction, general sentence meaning or acoustic fidelity, and its invented test cases do not establish error rates on real data. Human listening and full sentence entailment would be different research questions.

## Rebuild and test

Requires Python standard library and Node for the offline test, no account or network service.

~~~sh
python tools/build.py
python tools/build.py --check
node tests/test_demo.cjs
~~~

The source and HTML are independent and text-only. This is a teaching demo, not a measured benchmark or production service. A repository-wide license has not been selected.

## Optional public transcription

The separate [public transcription client](public-transcription/README.md) is an opt-in example using the documented public speech-to-text API. A caller can manually compare returned text with the fixed, authored Cue Lab examples. The integration has mock-only request/response tests and a local preflight check—not evidence of live-service success. Cue Lab remains a synthetic, text-only illustration with no measured results.
