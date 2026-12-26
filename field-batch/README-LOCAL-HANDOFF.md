# From a written review to a local draft handoff

The fixed invented workshop reminder has three critical fields: **INR 86.07**, **17:42**, **6 September 2032**. A representation change may retain all three; one paise or a missing meridiem must not create a draft action. Unlike the earlier read-only [voice-workflow recipe](README-VOICE-PIPELINE.md), this exercise writes a **real, private temporary SQLite outbox row** only after the existing [bound written review](README-BOUND-REVIEW.md) accepts the exact fixed lines and the caller separately opts in to this local demonstration.

## Try it

From a trusted, clean verified checkout on POSIX Python with its standard-library SQLite support:

~~~sh
# Default preview: no outbox action row.
python -I -S -B field-batch/local_reminder_handoff.py

# Authorize only this fixed invented local draft demonstration.
python -I -S -B field-batch/local_reminder_handoff.py --commit-demo-local-draft
~~~

Both commands create their own private temporary SQLite file under the system `/tmp` directory and remove it after the demonstration. Schema creation is not a draft action. No existing database, arbitrary data, paths, URLs, credentials, services, audio, browser state or external actions are involved. No output file is retained.

| Same invented task, proposed change | Original written review | Local outbox rows in the opt-in demonstration |
|---|---|---|
| One paise changes | Reject | 0 → 0 |
| Meridiem disappears | Abstain | 0 → 0 |
| Stale snapshot/span, missing required field, wrong intent metadata | Hold before original gate | 0 → 0 |
| All fields retained, no local consent | Accept | 0 → 0 |
| All fields retained, exact local opt-in | Accept | 0 → 1 |
| Identical authorized replay | Accept | 1 → 1, same row |
| Equivalent but different written artifact under the same task ID | Accept | 1 → 1, conflict |
| Rejected change after the accepted draft | Reject | 1 → 1 |

The program shows original per-field decisions, explicit local consent, actual SQL row counts, and each disposition. The accepted row stores the exact captured UTF-8 bytes with source and bound-report digests, independently stipulated typed values and the fixed state `LOCAL_DRAFT_READY_ONLY`. It closes and reopens the database, verifies the same row and prints the exact stored payload byte count and SHA-256. These are actual SQLite state changes **within this run**, not a mock action, a durable deployed outbox, or an external delivery. Each new invocation starts a new empty isolated database; replay/conflict prevention is scoped to one database lifetime.

## Design and limits

The [frozen invented controls](local-reminder-controls.json) retain exact literal snapshots, complete-line offsets and digests, field IDs, relations and independently stipulated values, fixed before the handoff implementation. They reuse one existing authored written task with two single-line changes and a distinct equivalent proposal. The fixture records the earlier reviewed source from which the original report oracle was frozen; the currently verified source must contain the same pinned bound wrapper and comparator dependencies. The program does not infer a field, update a mismatched pin, rewrite text, or accept a caller-provided report. It executes the original exact bound reviewer, checks returned source/row identity and canonical original-report digest, and uses actual original decisions and typed values before considering the separate local opt-in. The technical format tags are written review metadata only, not text to synthesize.

The fixed SQL table uses the task ID as a primary key. One parameterized transaction verifies the exact inserted row before commit. An exact existing row is replayed without any write; other data under that task ID is refused rather than replaced or ignored. A local failure inside an active transaction triggers rollback; a later commit/reopen/report failure is unconfirmed, not evidence that no action occurred. There is no automatic retry. See SQLite's [transactions](https://www.sqlite.org/lang_transaction.html) and [conflict handling](https://www.sqlite.org/lang_conflict.html). A real transactional outbox needs its own authorized delivery system and consumer idempotency; this exercise implements neither and does not establish exactly-once external delivery.

The demo accepts no parameters except the exact opt-in flag and `--help`. Code 0 means the fixed local walkthrough completed, not an external action or permission to send; expected holds are displayed as such. Code 2 is invalid invocation, and code 3 is local failure (including unavailable or incomplete report output). Discard incomplete reports or reports from nonzero runs. Storage or output faults must not be used as evidence of a successful workflow or guaranteed rollback without independently observed database state. Only the demo's own scratch directory is removed.

Run the seven separate qualification methods:

~~~sh
python -I -S -B tools/verify_release.py
# Or this focused local test from the source root:
python -S -B -E -m unittest discover -s field-batch -p test_local_reminder_handoff.py -q
~~~

These check frozen original full report equality, real zero-action holds and consent, exact persistence/replay/conflict, actual SQLite rollback under a test-only trigger, fixed CLI/cleanup and checked reports. No speech, independent linguistic validation, human observations, production security or live Sarvam model use is asserted. The separate optional public API clients remain independently opt-in and mock-tested; this demo does not connect to them.
