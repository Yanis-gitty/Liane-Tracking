"""Sanity checks for the calendar/scheduling rendering logic - pure functions only,
no DB involved (see scripts/verify_scheduling_db.py for a live DB round-trip check)."""
import sys
from datetime import date, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tracking.scheduling import render
from tracking.scheduling.models import ENTRY_TYPE_COLORS, ENTRY_TYPES, CalendarEntry


def make_entry(d, start, end, entry_type="training", id=1, **kwargs):
    return CalendarEntry(id=id, entry_type=entry_type, title="Test", date=d,
                          start_time=start, end_time=end, **kwargs)


def test_event_position_starts_at_grid_start():
    e = make_entry(date(2026, 8, 11), time(render.GRID_START_HOUR, 0), time(render.GRID_START_HOUR + 1, 0))
    top_pct, height_pct = render.event_position_pct(e)
    assert top_pct == 0.0, top_pct
    assert abs(height_pct - (60 / render.GRID_SPAN_MIN * 100)) < 0.01, height_pct
    print("OK: Termin am Rasterstart -> top=0%, height korrekt ->", top_pct, height_pct)


def test_event_position_ends_at_grid_end():
    e = make_entry(date(2026, 8, 11), time(render.GRID_END_HOUR - 1, 0), time(render.GRID_END_HOUR - 1, 59))
    top_pct, height_pct = render.event_position_pct(e)
    expected_top = (render.GRID_SPAN_MIN - 60) / render.GRID_SPAN_MIN * 100
    assert abs(top_pct - expected_top) < 0.1, (top_pct, expected_top)
    print("OK: Termin kurz vor Rasterende -> top ->", top_pct)


def test_event_position_safety_net_when_end_before_start():
    e = make_entry(date(2026, 8, 11), time(10, 0), time(9, 0))  # ungueltig, sollte nie gespeichert werden
    top_pct, height_pct = render.event_position_pct(e)
    assert height_pct >= render.MIN_EVENT_HEIGHT_PCT
    print("OK: Ende vor Start -> Sicherheitsnetz greift, keine negative Hoehe ->", height_pct)


def test_event_position_short_event_has_minimum_height():
    e = make_entry(date(2026, 8, 11), time(12, 0), time(12, 5))
    _, height_pct = render.event_position_pct(e)
    assert height_pct == render.MIN_EVENT_HEIGHT_PCT
    print("OK: sehr kurzer Termin (5min) -> Mindesthoehe greift ->", height_pct)


def test_event_before_grid_start_is_clamped():
    e = make_entry(date(2026, 8, 11), time(render.GRID_START_HOUR - 1, 30), time(render.GRID_START_HOUR, 30))
    top_pct, _ = render.event_position_pct(e)
    assert top_pct == 0.0, top_pct
    print("OK: Termin vor Rasterstart -> oben gekappt statt negativer Position ->", top_pct)


def test_grid_window_is_6_to_22():
    assert render.GRID_START_HOUR == 6, render.GRID_START_HOUR
    assert render.GRID_END_HOUR == 22, render.GRID_END_HOUR
    print("OK: Kalenderraster auf 06:00-22:00 begrenzt")


def test_entry_type_colors_cover_all_types():
    assert set(ENTRY_TYPE_COLORS.keys()) == set(ENTRY_TYPES)
    print("OK: jeder ENTRY_TYPE hat eine Farbe ->", ENTRY_TYPE_COLORS)


def test_build_week_grid_html_smoke():
    week_start = date(2026, 8, 10)  # ein Montag (verifiziert: date(2026,8,10).weekday() == 0)
    entries = [
        make_entry(date(2026, 8, 11), time(6, 30), time(8, 0), entry_type="training", id=1),
        make_entry(date(2026, 8, 12), time(12, 0), time(14, 0), entry_type="uni", id=2),
        make_entry(date(2026, 8, 16), time(9, 0), time(12, 0), entry_type="wettkampf", id=3),
    ]
    html = render.build_week_grid_html(entries, week_start)
    assert "Montag" in html and "Sonntag" in html
    assert "?edit_entry=1" in html and "?edit_entry=2" in html and "?edit_entry=3" in html
    assert ENTRY_TYPE_COLORS["training"] in html
    print("OK: Wochenraster-HTML enthaelt alle Wochentage und alle Termin-Links")


if __name__ == "__main__":
    tests = [obj for name, obj in list(globals().items()) if name.startswith("test_")]
    failures = 0
    for t in tests:
        try:
            t()
        except AssertionError as e:
            failures += 1
            print(f"FAIL: {t.__name__}: {e}")
    print(f"\n{len(tests) - failures}/{len(tests)} sanity checks passed")
    sys.exit(1 if failures else 0)
