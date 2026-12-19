"""Does the test suite actually notice bugs?  python scripts/mutation_check.py

Copies the project, breaks one rule at a time (a skipped permission check, a wrong notice period, a
leaked private field, ...) and confirms the tests fail. Every line must say CAUGHT.
"""
import shutil, subprocess, sys, tempfile
from pathlib import Path
SRC = Path(__file__).resolve().parent.parent
MUTATIONS = [
 ("auth: skip the 'is this your student?' check",      "app/auth.py", "    if sid not in caller.student_ids:\n        raise ToolError(FORBIDDEN, f\"This caller is not allowed to access student", "    if False:\n        raise ToolError(FORBIDDEN, f\"This caller is not allowed to access student"),
 ("auth: skip the 'is this your session?' check",      "app/auth.py", "    if session[\"student_id\"] not in caller.student_ids:", "    if False:"),
 ("auth: internal FAQs visible to everyone",           "app/auth.py", "        return caller.role == \"coach\"", "        return True"),
 ("policy: 12-hour notice becomes 1 hour",             "app/policy.py", "NOTICE = timedelta(hours=12)", "NOTICE = timedelta(hours=1)"),
 ("policy: monthly limit 3 becomes 4",                 "app/policy.py", "MAX_RESCHEDULES_PER_MONTH = 3\n", "MAX_RESCHEDULES_PER_MONTH = 4\n"),
 ("policy: winter break starts 31 Dec, not 30 Dec",    "app/policy.py", "day.day >= 30", "day.day >= 31"),
 ("serializer: leak internal_note in sessions",        "app/serializers.py", "        \"summary\": session[\"summary_for_family\"],", "        \"summary\": session[\"summary_for_family\"], \"internal_note\": session[\"internal_note\"],"),
 ("serializer: leak logged_by in progress",            "app/serializers.py", "        \"text\": entry[\"text\"],", "        \"text\": entry[\"text\"], \"logged_by\": entry[\"logged_by\"],"),
 ("sessions: 'upcoming' ignores the clock",            "app/tools/sessions.py", "session[\"start_dt\"] >= now", "True"),
 ("progress: 'from' becomes exclusive",                "app/tools/progress.py", "e[\"date\"] >= start", "e[\"date\"] > start"),
 ("escalate: coach taken from the caller",             "app/tools/actions.py", "\"coach_id\": student[\"coach_id\"]", "\"coach_id\": ctx.caller.caller_id"),
 ("loader: dates read month-first instead of day-first","app/data_store.py", "day, month, year = (int(g) for g in match.groups())", "month, day, year = (int(g) for g in match.groups())"),
 ("faqs: keep superseded FAQ versions",                "app/data_store.py", "elif rec[\"updated_at\"] > old[\"updated_at\"]:", "elif False:"),
]
caught = 0
for label, rel, old, new in MUTATIONS:
    work = Path(tempfile.mkdtemp()) / "p"
    shutil.copytree(SRC, work, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "actions_log.jsonl"))
    f = work / rel
    text = f.read_text()
    assert old in text, f"mutation target not found: {label}"
    f.write_text(text.replace(old, new, 1))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "--no-header", "-p", "no:cacheprovider"], cwd=work, capture_output=True, text=True)
    failed = r.returncode != 0
    caught += failed
    first = next((l for l in r.stdout.splitlines() if l.startswith("FAILED")), "")
    print(f"{'CAUGHT ' if failed else 'MISSED!'}  {label:55} {first[7:70]}")
print(f"\n{caught} of {len(MUTATIONS)} deliberate bugs were caught by the test suite")
