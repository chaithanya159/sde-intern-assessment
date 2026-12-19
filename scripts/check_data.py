"""Throwaway sanity check for Step 2: python scripts/check_data.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.data_store import Store  # noqa: E402

s = Store()
d = s.data
faq_ids = {f["faq_id"] for f in d.faqs}
log = {r["log_id"]: r for r in d.progress}
checks = [
    ("now", d.now.isoformat(), "2026-12-21T10:00:00+05:30"),
    ("students", len(d.students), 15),
    ("unique sessions", len(d.sessions), 68),
    ("progress logs", len(d.progress), 57),
    ("faqs", len(d.faqs), 22),
    ("F002/F003 removed", {"F002", "F003"} & faq_ids, set()),
    ("ST011 name", d.students["ST011"]["name"], "Aarav Khanna"),
    ("L010 student", log["L010"]["student_id"], "ST003"),
    ("L006 date", log["L006"]["date"], "2026-12-17"),
    ("L023 date", log["L023"]["date"], "2026-12-07"),
    ("L042 date", log["L042"]["date"], "2026-11-09"),
    ("S007 start", d.sessions["S007"]["start"], "2026-12-21T11:30:00+05:30"),
    ("S001 summary", d.sessions["S001"]["summary_for_family"], None),
    ("roadmaps", len(d.roadmaps), 14),
    ("link mismatches", [r for r in s.report if r.startswith("MISMATCH")], []),
]
bad = 0
for label, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {label}: {got!r}" + ("" if ok else f"  (expected {want!r})"))
print("\n--- load report ---")
print("\n".join(s.report))
sys.exit(1 if bad else 0)
