"""Step 2: the loader cleans messy data without hiding or inventing anything."""
from app.data_store import Store, parse_date, parse_datetime
import pytest


def test_now_comes_from_meta_not_the_system_clock(ds):
    assert ds.now.isoformat() == "2026-12-21T10:00:00+05:30"


def test_counts_after_dedupe(ds):
    assert len(ds.students) == 15
    assert len(ds.sessions) == 68      # 69 rows, S057 appears twice
    assert len(ds.progress) == 57
    assert len(ds.faqs) == 22          # F002 and F003 are superseded


def test_student_name_is_tidied(ds):
    assert ds.students["ST011"]["name"] == "Aarav Khanna"
    assert ds.students["ST014"]["name"] == "Kiara D'Souza"  # untouched: already fine


def test_lowercase_student_id_in_log_is_fixed(ds):
    log = next(r for r in ds.progress if r["log_id"] == "L010")
    assert log["student_id"] == "ST003"


@pytest.mark.parametrize("log_id,expected", [("L006", "2026-12-17"), ("L023", "2026-12-07"), ("L042", "2026-11-09")])
def test_day_first_dates_become_iso(ds, log_id, expected):
    assert next(r for r in ds.progress if r["log_id"] == log_id)["date"] == expected


def test_progress_is_sorted_by_date(ds):
    dates = [r["date"] for r in ds.progress]
    assert dates == sorted(dates)


def test_utc_session_times_are_converted_to_ist(ds):
    # 06:00Z is 11:30 IST today, i.e. AFTER "now" (10:00 IST): the session is still upcoming.
    s7 = ds.sessions["S007"]
    assert s7["start"] == "2026-12-21T11:30:00+05:30"
    assert s7["start_dt"] > ds.now


def test_empty_strings_become_none_but_internal_note_is_kept(ds):
    assert ds.sessions["S001"]["summary_for_family"] is None
    assert ds.sessions["S012"]["internal_note"]  # the loader cleans; tools decide what to expose


def test_loader_does_not_rewrite_a_stale_status(ds):
    assert ds.sessions["S006"]["status"] == "scheduled"  # past + 'scheduled': a tool-level decision


def test_superseded_faqs_are_dropped_and_newest_kept(ds):
    ids = {f["faq_id"] for f in ds.faqs}
    assert not ({"F002", "F003"} & ids)
    assert {"F017", "F018"} <= ids


def test_students_parents_coaches_files_agree(store):
    assert [r for r in store.report if r.startswith("MISMATCH")] == []


def test_reset_restores_original_state(store):
    store.data.sessions["S001"]["start"] = "tampered"
    store.data.tasks.append({"task_id": "T-9999"})
    store.reset()
    assert store.data.sessions["S001"]["start"] == "2026-12-22T18:00:00+05:30"
    assert store.data.tasks == []


def test_parsers_reject_ambiguous_input():
    with pytest.raises(ValueError):
        parse_datetime("2026-12-28T17:30:00")      # no timezone: refuse to guess
    with pytest.raises(ValueError):
        parse_date("31/31/2026")
