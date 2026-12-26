# Reuse the written gate in a local reminder draft store

The [fixed walkthrough](README-LOCAL-HANDOFF.md) demonstrates one invented task. This separate **in-process adapter** accepts independently stipulated amounts, start times and Gregorian enrollment dates within the same three-line workshop grammar. It inserts an actual private SQLite draft only when both the baseline **and** proposal pass every original written check, and the trusted caller independently authorizes precisely that captured draft. No send, booking, payment, scheduling or provider operation is implemented.

## Integration

Use Python 3.12+ with standard-library SQLite supporting STRICT tables, on a trusted POSIX checkout. The caller opens its own dedicated on-disk database, owns its permissions and lifetime, and initializes it once:

~~~python
import sqlite3
from reviewed_reminder_draft import SCHEMA_SQL, store_reviewed_reminder_draft

# conn is a caller-owned ordinary sqlite3.Connection, opened with
# isolation_level=None and autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL.
conn.execute("PRAGMA main.journal_mode=DELETE")
conn.execute("PRAGMA main.synchronous=FULL")
conn.execute("PRAGMA trusted_schema=OFF")
conn.execute("PRAGMA writable_schema=OFF")
conn.execute("PRAGMA ignore_check_constraints=OFF")
conn.execute(SCHEMA_SQL)  # Only on first initialization; exact literal DDL.
~~~

The module lives in field-batch; add that directory from the trusted checkout to the caller's import path. The adapter does not open or close a database, run DDL, change PRAGMAs or touch an existing caller transaction. It requires the exact legacy transaction profile above, row_factory=None, text_factory=str, and exactly its STRICT table with its primary-key autoindex. No views, triggers, extra indexes/tables, attached databases or nonempty temp schema. An initialized empty temp schema is allowed. The exported DDL ends with LF: both tested SQLite versions retained that exact LF in sqlite_schema.sql. Use the literal unchanged. Caller/interpreter/checkout and connection are trusted, no custom hooks or untrusted concurrent schema changes.

For the caller's independently captured intent, snapshot/span pins and separate consent assertion:

~~~python
result = store_reviewed_reminder_draft(
    connection=conn,
    intent=intent, expected_intent_sha256=expected_intent_sha256,
    baseline_utf8=baseline_utf8, baseline_sha256=baseline_sha256,
    proposed_utf8=proposed_utf8, proposed_sha256=proposed_sha256,
    baseline_spans=baseline_spans, proposed_spans=proposed_spans,
    consent=local_consent,  # None until independently authorized.
)
~~~

The [frozen synthetic controls](reusable-reminder-controls.json) give the exact closed schemas and independently authored A/B examples, with literal prior report hashes and hypothetical local consent. Both snapshots must be exactly three nonempty strict UTF-8 lines in fee, clock, date order, each terminated by LF. The supplied spans must cover the entire respective lines, independently pinned by whole snapshot and line digests: no search, correction, inferred offset or extra text. References and selected lines must have the exact role prefixes shown in the fixture, and the original traces must correspond to those roles. This uses the existing narrow numeric-to-words INR, tagged Hindi clock and tagged civil-date grammar only; it is not a general script parser. Tags are written metadata, not content to synthesize.

The intent has a bounded task ID, exact required IDs and ordered rows, the original reference/stipulation fields, and independent typed minor units, minute of day and date. Its independent SHA-256 pin is over compact sorted-key ASCII JSON (ensure_ascii=True, allow_nan=False, separators=(",", ":"), terminal LF). It is not proof of identity or authorization. The adapter calls the exact pinned original bound reviewer once and checks original decisions, contexts and typed reference/baseline/proposed values. Even an original accepted proposal is held if its baseline is not accepted. The caller may obtain the original bound report beforehand via the [existing API](README-BOUND-REVIEW.md) for prospective consent; the adapter regenerates it, never accepting a pasted report.

Consent is separate from the gate: schema cue-lab-local-reminder-consent/1, scope LOCAL_DRAFT_ONLY, matching task ID, independently pinned intent, baseline, proposed and full canonical original bound-report SHA-256. A changed artifact needs fresh independent consent even if its written meanings match. This does not issue approval tokens, authenticate a person or establish downstream action authority.

## What the result means

Result fields are fixed: schema, outcome, gate_status, baseline_states, proposed_states, row_delta. States are ordered fee/clock/date, or null if not reviewed (gate_status NOT_RUN). No ID, digest, text, parsed value, exception or path is returned. A hold/refusal leaves delta0; only a verified commit yields delta1; delta null means storage unconfirmed. Examples, using the frozen independently authored cases:

| Constructed case | Baseline / proposed | Local outcome |
|---|---|---|
| A and B separately retained, no local consent | A/A/A → A/A/A | HOLD_NO_LOCAL_CONSENT, 0 |
| A, then distinct B with matching consent | A/A/A → A/A/A | LOCAL_DRAFT_READY_ONLY, +1 each |
| Identical authorized A replay after reopen | A/A/A → A/A/A | ALREADY_QUEUED, 0 |
| Different equivalent A artifact, fresh consent | A/A/A → A/A/A | CONFLICT, 0 |
| Changed fee or date | A/A/A → R/A/A or A/A/R | HOLD_CORRECTION, 0 |
| Missing clock meridiem | A/A/A → A/U/A | HOLD_AMBIGUITY, 0 |
| Baseline fee differs, proposal accepted | R/A/A → A/A/A | HOLD_BASELINE, 0 |
| Stale or mismatching consent | A/A/A → A/A/A | HOLD_CONSENT_MISMATCH, 0 |
| Held-reader COMMIT busy, own rollback succeeds | A/A/A → A/A/A | LOCAL_FAILURE, 0 |
| Failed COMMIT and rollback denied | A/A/A → A/A/A | STORAGE_UNCONFIRMED, null |

A=ACCEPT, R=REJECT, U=ABSTAIN. Binding/layout/intent mismatches and unsupported connection/storage profiles also refuse before insertion. See the [module](reviewed_reminder_draft.py) for the closed fixed outcomes. Values and digests can be sensitive; the caller must keep the database private and apply its own access, retention and deletion controls. SQLite storage here is not encrypted by the adapter. Low-entropy hashes are not confidentiality protection.

One literal main-qualified BEGIN IMMEDIATE transaction reads the keyed record, inserts only if absent, checks exact persisted fields before COMMIT, or rolls back an exact replay/conflict without modification. It never replaces or deletes an existing row. The proposed bytes, typed values and necessary provenance pins are stored; raw baseline, reference and consent identity are not. A real SQLite COMMIT failure with active transaction gets one own rollback; failure or uncertain transaction state gives STORAGE_UNCONFIRMED, not a claim that nothing happened. No automatic retry. The caller independently investigates unknown storage; it must not treat a result as external-delivery authority. Replay/conflict protection is scoped to the same database, not exactly-once delivery.

The process-termination regression deliberately exits an isolated test child immediately before or after actual SQLite COMMIT, without delivering a normal application result. The parent independently reopens the fresh synthetic database, checks the exact recovered row set and integrity, then verifies no-consent hold and a separately authorized exact replay. Missing results require storage inspection, not automatic retry. This tests application process death with a live OS/filesystem, not OS crash, power loss, universal durability or exactly-once external delivery. SQLite [synchronous guidance](https://www.sqlite.org/pragma.html#pragma_synchronous) notes filesystem-dependent durability of rollback-journal FULL mode after power loss; EXTRA is a separate setting, not used or tested here.

## Reproduce the local evidence

~~~sh
python -S -B -E -m unittest discover -s field-batch -p test_reviewed_reminder_draft.py -v
~~~

Seventeen grouped methods verify seven frozen original full report pairs, both independent opt-ins and two exact rows persisted across close/reopen, stale intent and consent refusals, replay/conflict, caller-owned transaction protection, actual on-disk DELETE-journal reader/writer COMMIT SQLITE_BUSY rollback, a deliberately fault-injected rollback denial, and real child process termination immediately before/after COMMIT with independently inspected recovery and explicit consent-aware replay. The tests use their own temporary private database and remove it after verification. They do not operate on a real reminder database, speech, live provider, audio or user data. No model accuracy, human approval, linguistic validation, production security or external delivery is established.

