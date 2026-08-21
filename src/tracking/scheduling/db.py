from datetime import date as date_type
from datetime import time as time_type

from tracking.db import connect
from tracking.scheduling.models import CalendarEntry

SCHEMA = """
CREATE TABLE IF NOT EXISTS calendar_entries (
    id SERIAL PRIMARY KEY,
    entry_type TEXT NOT NULL,
    title TEXT NOT NULL,
    date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    sport TEXT,
    expected_duration_min REAL,
    expected_km REAL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (now()::text)
);

CREATE INDEX IF NOT EXISTS idx_calendar_entries_date ON calendar_entries(date);
"""


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def insert_calendar_entry(e: CalendarEntry) -> int:
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO calendar_entries (entry_type, title, date, start_time, end_time,
                                           sport, expected_duration_min, expected_km, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                e.entry_type, e.title, e.date.isoformat(), e.start_time.isoformat(),
                e.end_time.isoformat(), e.sport, e.expected_duration_min, e.expected_km, e.notes,
            ),
        )
        return cur.fetchone()["id"]


def update_calendar_entry(e: CalendarEntry) -> None:
    if e.id is None:
        raise ValueError("update_calendar_entry braucht eine gesetzte id")
    with connect() as conn:
        conn.execute(
            """
            UPDATE calendar_entries
            SET entry_type=%s, title=%s, date=%s, start_time=%s, end_time=%s,
                sport=%s, expected_duration_min=%s, expected_km=%s, notes=%s
            WHERE id=%s
            """,
            (
                e.entry_type, e.title, e.date.isoformat(), e.start_time.isoformat(),
                e.end_time.isoformat(), e.sport, e.expected_duration_min, e.expected_km, e.notes,
                e.id,
            ),
        )


def delete_calendar_entry(entry_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM calendar_entries WHERE id = %s", (entry_id,))


def row_to_calendar_entry(row) -> CalendarEntry:
    return CalendarEntry(
        id=row["id"],
        entry_type=row["entry_type"],
        title=row["title"],
        date=date_type.fromisoformat(row["date"]),
        start_time=time_type.fromisoformat(row["start_time"]),
        end_time=time_type.fromisoformat(row["end_time"]),
        sport=row["sport"],
        expected_duration_min=row["expected_duration_min"],
        expected_km=row["expected_km"],
        notes=row["notes"] or "",
    )


def get_calendar_entry(entry_id: int) -> CalendarEntry | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM calendar_entries WHERE id = %s", (entry_id,)).fetchone()
    return row_to_calendar_entry(row) if row else None


def list_calendar_entries(start_date: date_type, end_date: date_type) -> list[CalendarEntry]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM calendar_entries WHERE date >= %s AND date <= %s ORDER BY date ASC, start_time ASC",
            (start_date.isoformat(), end_date.isoformat()),
        ).fetchall()
    return [row_to_calendar_entry(r) for r in rows]
