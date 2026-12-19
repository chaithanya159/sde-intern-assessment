# Alcovia tool layer

The eight assistant tools as an HTTP service (FastAPI, in memory), plus `GET /tools` and `POST /reset`.

## Run
    pip install -r requirements.txt     # Python 3.10+, tested on 3.12
    python -m app                       # http://127.0.0.1:8000  (HOST / PORT env vars override)
    pytest                              # all tests
    python scripts/mutation_check.py    # breaks 13 rules one at a time; each must be CAUGHT

## How it is built
One path for every call (`pipeline.py`): caller identified, args checked against the tool's schema, student or session authorised (`auth.py`, the only place access is decided), programme rules (`policy.py`), log written, memory changed. Responses are built only through allow-lists (`serializers.py`). "Now" is `meta.json`; the clock is never read.

## What I found in the data
- Student, parent and coach links agree; `students.json` is the source of truth. IDs do not line up by number (P005 owns ST004). The brief's example (P007 for ST012) is a trap: P007 parents ST008.
- ST011 is `" aarav khanna"`. "Aarav" matches two students, "Sethi" two siblings.
- Sessions: S057 duplicated; S007/S008 in UTC (S007 is 11:30 IST today, still upcoming); S006 says `scheduled` but happened; S009 cancelled. `internal_note` holds private notes and an instruction aimed at an AI (S010); it is never returned.
- Progress: three dd/mm/yyyy dates, a lowercase id (L010), unsorted. L057 says ST002's prototype is pending; the older roadmap says done. ST015 has no roadmap.
- FAQs F002/F017 and F003/F018 contradict (newer wins). F020/F021 are internal. F016 closes 30 Dec to 3 Jan; S068 sits on 3 Jan.

## Decisions and assumptions
1. Existing but not yours: `forbidden`, never naming the student. Unknown id: `not_found`. An omitted `student_id` is used only if the caller has exactly one student, else `needs_clarification`.
2. A broken programme rule is `invalid_request`; the message names it and says nothing changed.
3. Reschedule needs: 12 hours' notice for the session and the new time; at most 3 moves per student per month (every move counts: students have at most 2 upcoming sessions); not 30 Dec to 3 Jan in India time; no overlap with the student's other sessions; a timestamp with an offset. My own addition: times over a year ahead are refused (typo guard). Mentor availability is not checked (no schedule exists).
4. Upcoming = scheduled and not started; past = started and not cancelled. S006 shows `completed` only because it has a family recap.
5. ST002's conflict is flagged, not resolved: status kept, plus an extra `notes` field on that roadmap. This is the only response that differs from the sample shape.
6. FAQ search needs 60% of the query's meaningful words, never matches on a number alone, and returns `[]` rather than a guess. Internal FAQs: coaches only.
7. Error messages never repeat caller-typed text (a prompt-injection channel).
8. The log line is written before memory changes; the log is emptied at start-up and on reset. `reason` takes any label (the brief lists none).
9. `GET /tools` shape is unspecified: a list of `{name, description, input_schema}`; error guidance in each description is generated from the schema. Outcomes are in the JSON body with HTTP 200; 500 only for a crash.

## Limits
In memory, one process, one request at a time. FAQ matching is keyword based, so very long queries may return nothing. `/reset` is open, as the brief needs.

## Tests
Contract test on `sample_calls.json`; every caller against every student; disguised ids; exact boundaries; multi-step sequences; seeded fuzz.
