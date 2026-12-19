"""Data layer: load the JSON files once, clean them, keep them in memory.

Nothing else in the project reads the raw files. Rules enforced here:
  * "now" comes from meta.json, never the system clock.
  * IDs are trimmed and upper-cased, names tidied, dates become ISO (dd/mm/yyyy is
    read day-first), session times become timezone-aware and are shown in IST.
  * Exact duplicate sessions are dropped; superseded FAQs are dropped.
  * Private fields (internal_note, phone, ...) are KEPT here. Each tool decides what
    it may return; the loader only cleans.
Every fix is written to `report`, which feeds the README's "what I found" section.
"""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Optional

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_LOG_PATH = Path(__file__).resolve().parent.parent / "actions_log.jsonl"


# --------------------------------------------------------------------------- cleaners
def clean_id(value: Any) -> Any:
    """' st003 ' -> 'ST003'. Non-strings are returned untouched (callers validate type)."""
    return value.strip().upper() if isinstance(value, str) else value


def clean_name(value: Any) -> Any:
    """Collapse whitespace; title-case only if the name is all lower or all upper."""
    if not isinstance(value, str):
        return value
    name = " ".join(value.split())
    if name == name.lower() or name == name.upper():
        name = name.title()
    return name


def empty_to_none(value: Any) -> Any:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return value


_DMY = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def parse_date(value: Any) -> date:
    """Accept 'YYYY-MM-DD' or day-first 'DD/MM/YYYY'. Raises ValueError otherwise."""
    if not isinstance(value, str):
        raise ValueError(f"not a date: {value!r}")
    text = value.strip()
    match = _DMY.match(text)
    if match:
        day, month, year = (int(g) for g in match.groups())
        return date(year, month, day)
    return date.fromisoformat(text)


def parse_datetime(value: Any) -> datetime:
    """Parse an ISO timestamp that carries an offset (or 'Z'); return it in IST."""
    if not isinstance(value, str):
        raise ValueError(f"not a datetime: {value!r}")
    text = value.strip()
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError(f"datetime has no timezone: {value!r}")
    try:
        return parsed.astimezone(IST)
    except OverflowError:  # e.g. year 9999 in a far-west offset: report it like any other bad date
        raise ValueError(f"datetime out of range: {value!r}")


# --------------------------------------------------------------------------- dataset
@dataclass
class Dataset:
    now: datetime
    students: dict[str, dict]
    parents: dict[str, dict]
    coaches: dict[str, dict]
    roadmaps: dict[str, dict]
    sessions: dict[str, dict]
    progress: list[dict]
    faqs: list[dict]
    # State created by the action tools (cleared by reset).
    tasks: list[dict] = field(default_factory=list)
    feedback: list[dict] = field(default_factory=list)
    reschedules: list[dict] = field(default_factory=list)


def _read(data_dir: Path, name: str) -> Any:
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


def _add_unique(table: dict, key: str, record: dict, label: str, note: Callable[[str], None]) -> None:
    if key in table:
        note(f"duplicate {label} {key}: kept the first")
    else:
        table[key] = record


def _norm_question(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", "", text.lower()).split())


def load_dataset(data_dir: Path) -> tuple[Dataset, list[str]]:
    report: list[str] = []
    note = report.append

    now = parse_datetime(_read(data_dir, "meta.json")["now"])

    # ---- students (source of truth for who may see whom)
    students: dict[str, dict] = {}
    for raw in _read(data_dir, "students.json"):
        rec = dict(raw)
        rec["student_id"] = clean_id(raw["student_id"])
        rec["name"] = clean_name(raw["name"])
        if rec["name"] != raw["name"]:
            note(f"student {rec['student_id']}: name {raw['name']!r} -> {rec['name']!r}")
        rec["coach_id"] = clean_id(raw.get("coach_id"))
        rec["parent_ids"] = [clean_id(p) for p in raw.get("parent_ids", [])]
        rec["status"] = str(raw.get("status", "")).strip().lower()
        _add_unique(students, rec["student_id"], rec, "student", note)

    # ---- parents and coaches
    parents: dict[str, dict] = {}
    for raw in _read(data_dir, "parents.json"):
        rec = dict(raw, parent_id=clean_id(raw["parent_id"]), name=clean_name(raw["name"]),
                   student_ids=[clean_id(s) for s in raw.get("student_ids", [])])
        _add_unique(parents, rec["parent_id"], rec, "parent", note)

    coaches: dict[str, dict] = {}
    for raw in _read(data_dir, "coaches.json"):
        rec = dict(raw, coach_id=clean_id(raw["coach_id"]), name=clean_name(raw["name"]),
                   student_ids=[clean_id(s) for s in raw.get("student_ids", [])])
        _add_unique(coaches, rec["coach_id"], rec, "coach", note)

    # ---- do the three files agree about who is linked to whom?
    for sid, s in students.items():
        for pid in s["parent_ids"]:
            if pid not in parents or sid not in parents[pid]["student_ids"]:
                note(f"MISMATCH: student {sid} lists parent {pid} but parents.json does not link back")
        if s["coach_id"] not in coaches or sid not in coaches[s["coach_id"]]["student_ids"]:
            note(f"MISMATCH: student {sid} lists coach {s['coach_id']} but coaches.json does not link back")
    for pid, p in parents.items():
        for sid in p["student_ids"]:
            if sid not in students or pid not in students[sid]["parent_ids"]:
                note(f"MISMATCH: parent {pid} lists student {sid} but students.json does not link back")
    for cid, c in coaches.items():
        for sid in c["student_ids"]:
            if sid not in students or students[sid]["coach_id"] != cid:
                note(f"MISMATCH: coach {cid} lists student {sid} but students.json does not link back")

    # ---- roadmaps
    roadmaps: dict[str, dict] = {}
    for raw in _read(data_dir, "roadmaps.json"):
        rec = copy.deepcopy(raw)
        rec["student_id"] = clean_id(raw["student_id"])
        if rec["student_id"] not in students:
            note(f"roadmap for unknown student {rec['student_id']}: dropped")
            continue
        for goal in rec.get("goals", []):
            for ms in goal.get("milestones", []):
                ms["status"] = str(ms.get("status", "")).strip().lower()
        _add_unique(roadmaps, rec["student_id"], rec, "roadmap", note)
    for sid in students:
        if sid not in roadmaps:
            note(f"student {sid} has no roadmap")

    # ---- sessions
    sessions: dict[str, dict] = {}
    for raw in _read(data_dir, "sessions.json"):
        rec = dict(raw)
        rec["session_id"] = clean_id(raw["session_id"])
        rec["student_id"] = clean_id(raw["student_id"])
        rec["status"] = str(raw.get("status", "")).strip().lower()
        rec["summary_for_family"] = empty_to_none(raw.get("summary_for_family"))
        rec["internal_note"] = empty_to_none(raw.get("internal_note"))
        try:
            start = parse_datetime(raw["start"])
        except (ValueError, KeyError, TypeError):
            note(f"session {rec['session_id']}: unreadable start {raw.get('start')!r}: dropped")
            continue
        rec["start_dt"] = start
        rec["start"] = start.isoformat()
        if rec["start"] != raw["start"]:
            note(f"session {rec['session_id']}: start {raw['start']!r} -> {rec['start']!r}")
        if rec["student_id"] not in students:
            note(f"session {rec['session_id']}: unknown student {rec['student_id']}: dropped")
            continue
        if rec["session_id"] in sessions:
            same = sessions[rec["session_id"]] == rec
            note(f"duplicate session {rec['session_id']} ({'identical' if same else 'DIFFERENT'}): kept the first")
            continue
        sessions[rec["session_id"]] = rec
    sessions = dict(sorted(sessions.items()))

    # ---- progress logs
    progress: list[dict] = []
    for raw in _read(data_dir, "progress_logs.json"):
        rec = dict(raw)
        rec["log_id"] = clean_id(raw["log_id"])
        rec["student_id"] = clean_id(raw["student_id"])
        if rec["student_id"] != raw["student_id"]:
            note(f"log {rec['log_id']}: student_id {raw['student_id']!r} -> {rec['student_id']!r}")
        try:
            rec["date"] = parse_date(raw["date"]).isoformat()
        except (ValueError, KeyError, TypeError):
            note(f"log {rec['log_id']}: unreadable date {raw.get('date')!r}: dropped")
            continue
        if rec["date"] != raw["date"]:
            note(f"log {rec['log_id']}: date {raw['date']!r} -> {rec['date']!r}")
        if rec["student_id"] not in students:
            note(f"log {rec['log_id']}: unknown student {rec['student_id']}: dropped")
            continue
        progress.append(rec)
    progress.sort(key=lambda r: (r["date"], r["log_id"]))

    # ---- FAQs: keep only the newest entry for each question
    faqs_by_question: dict[str, dict] = {}
    for raw in _read(data_dir, "faqs.json"):
        rec = dict(raw)
        rec["faq_id"] = clean_id(raw["faq_id"])
        rec["audience"] = str(raw.get("audience", "all")).strip().lower()
        rec["updated_at"] = parse_date(raw["updated_at"]).isoformat()
        key = _norm_question(rec["question"])
        old = faqs_by_question.get(key)
        if old is None:
            faqs_by_question[key] = rec
        elif rec["updated_at"] > old["updated_at"]:
            note(f"faq {old['faq_id']} superseded by newer {rec['faq_id']} ({rec['question']!r})")
            faqs_by_question[key] = rec
        else:
            note(f"faq {rec['faq_id']} superseded by newer {old['faq_id']} ({rec['question']!r})")
    faqs = sorted(faqs_by_question.values(), key=lambda f: f["faq_id"])

    dataset = Dataset(now=now, students=dict(sorted(students.items())), parents=parents, coaches=coaches,
                      roadmaps=roadmaps, sessions=sessions, progress=progress, faqs=faqs)
    return dataset, report


class Store:
    """Holds the working dataset plus a pristine copy that /reset restores, and the action log.

    Always read `store.data` at call time (never keep your own reference to it):
    reset() swaps in a fresh copy. The action log is emptied at start-up and on reset, so the
    file always describes exactly the changes present in memory.
    """

    def __init__(self, data_dir: Optional[Path] = None, log_path: Optional[Path] = None):
        self.data_dir = Path(data_dir) if data_dir else DEFAULT_DATA_DIR
        self.log_path = Path(log_path) if log_path else DEFAULT_LOG_PATH
        self.data, self.report = load_dataset(self.data_dir)
        self._pristine = copy.deepcopy(self.data)
        self._clear_log()

    def append_action(self, record: dict) -> None:
        """Append one JSON line. Callers write the log BEFORE changing memory: if this raises,
        nothing has changed."""
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _clear_log(self) -> None:
        self.log_path.write_text("", encoding="utf-8")

    def reset(self) -> None:
        self.data = copy.deepcopy(self._pristine)
        self._clear_log()


@lru_cache(maxsize=1)
def get_store() -> Store:
    return Store()
