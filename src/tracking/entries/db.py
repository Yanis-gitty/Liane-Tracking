import json
from dataclasses import asdict
from datetime import date as date_type

from tracking.db import connect
from tracking.entries.models import (
    InjuryLogEntry,
    LactateMeasurement,
    ManualEntry,
    MuscleSoreness,
    RepInterval,
    Weather,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id SERIAL PRIMARY KEY,
    date TEXT NOT NULL,
    duration_min REAL NOT NULL,
    training_type TEXT NOT NULL,
    rpe_legs INTEGER NOT NULL,
    rpe_cardio INTEGER NOT NULL,
    note TEXT NOT NULL,
    lactate_json TEXT NOT NULL DEFAULT '[]',
    sleep_hours REAL,
    sleep_quality INTEGER,
    stress_level INTEGER,
    muscle_soreness_json TEXT NOT NULL DEFAULT '[]',
    shoes TEXT,
    surface TEXT,
    injuries_json TEXT NOT NULL DEFAULT '[]',
    weather_json TEXT,
    garmin_activity_id TEXT,
    resting_hr INTEGER,
    category TEXT,
    rep_distance_m INTEGER,
    reps_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (now()::text)
);

CREATE INDEX IF NOT EXISTS idx_entries_date ON entries(date);
"""


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def insert_entry(conn, entry: ManualEntry) -> int:
    cur = conn.execute(
        """
        INSERT INTO entries (date, duration_min, training_type, rpe_legs, rpe_cardio, note,
                              lactate_json, sleep_hours, sleep_quality, stress_level,
                              muscle_soreness_json, shoes, surface, injuries_json,
                              weather_json, garmin_activity_id, resting_hr,
                              category, rep_distance_m, reps_json)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            entry.date.isoformat(),
            entry.duration_min,
            entry.training_type,
            entry.rpe_legs,
            entry.rpe_cardio,
            entry.note,
            json.dumps([asdict(l) for l in entry.lactate]),
            entry.sleep_hours,
            entry.sleep_quality,
            entry.stress_level,
            json.dumps([asdict(m) for m in entry.muscle_soreness]),
            entry.shoes,
            entry.surface,
            json.dumps([asdict(i) for i in entry.injuries]),
            json.dumps(asdict(entry.weather)) if entry.weather else None,
            entry.garmin_activity_id,
            entry.resting_hr,
            entry.category,
            entry.rep_distance_m,
            json.dumps([asdict(r) for r in entry.reps]),
        ),
    )
    return cur.fetchone()["id"]


def row_to_entry(row) -> ManualEntry:
    weather = None
    if row["weather_json"]:
        weather = Weather(**json.loads(row["weather_json"]))
    return ManualEntry(
        date=date_type.fromisoformat(row["date"]),
        duration_min=row["duration_min"],
        training_type=row["training_type"],
        rpe_legs=row["rpe_legs"],
        rpe_cardio=row["rpe_cardio"],
        note=row["note"],
        lactate=[LactateMeasurement(**d) for d in json.loads(row["lactate_json"])],
        sleep_hours=row["sleep_hours"],
        sleep_quality=row["sleep_quality"],
        stress_level=row["stress_level"],
        muscle_soreness=[MuscleSoreness(**d) for d in json.loads(row["muscle_soreness_json"])],
        shoes=row["shoes"],
        surface=row["surface"],
        injuries=[InjuryLogEntry(**d) for d in json.loads(row["injuries_json"])],
        weather=weather,
        garmin_activity_id=row["garmin_activity_id"],
        resting_hr=row["resting_hr"],
        category=row["category"],
        rep_distance_m=row["rep_distance_m"],
        reps=[RepInterval(**d) for d in json.loads(row["reps_json"] or "[]")],
    )


def get_entry_by_activity_id(garmin_activity_id: str) -> ManualEntry | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM entries WHERE garmin_activity_id = %s ORDER BY id DESC LIMIT 1",
            (garmin_activity_id,),
        ).fetchone()
    return row_to_entry(row) if row else None


def upsert_entry_for_activity(entry: ManualEntry) -> int:
    """Speichert einen Tagebuch-Eintrag, der an eine Garmin-Aktivitaet gekoppelt ist.
    Ersetzt einen bereits vorhandenen Eintrag fuer dieselbe Aktivitaet (Delete+Insert statt
    eines vollen UPDATE-Statements - unproblematisch fuer eine Single-User-App ohne
    Nebenlaeufigkeit).
    """
    with connect() as conn:
        if entry.garmin_activity_id:
            conn.execute(
                "DELETE FROM entries WHERE garmin_activity_id = %s", (entry.garmin_activity_id,)
            )
        return insert_entry(conn, entry)


def list_entries(
    start_date: date_type | None = None,
    end_date: date_type | None = None,
) -> list[ManualEntry]:
    query = "SELECT * FROM entries WHERE 1=1"
    params: list[str] = []
    if start_date:
        query += " AND date >= %s"
        params.append(start_date.isoformat())
    if end_date:
        query += " AND date <= %s"
        params.append(end_date.isoformat())
    query += " ORDER BY date ASC"

    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [row_to_entry(r) for r in rows]
