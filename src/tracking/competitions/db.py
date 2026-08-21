import json
from dataclasses import asdict
from datetime import date as date_type

from tracking.competitions.models import Competition, Split
from tracking.db import connect
from tracking.entries.models import Weather

SCHEMA = """
CREATE TABLE IF NOT EXISTS competitions (
    id SERIAL PRIMARY KEY,
    date TEXT NOT NULL,
    distance_label TEXT NOT NULL,
    distance_m REAL,
    time_s REAL NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    splits_json TEXT NOT NULL DEFAULT '[]',
    weather_json TEXT,
    surface TEXT,
    placement TEXT,
    field_size INTEGER,
    garmin_activity_id TEXT,
    created_at TEXT NOT NULL DEFAULT (now()::text)
);

CREATE INDEX IF NOT EXISTS idx_competitions_date ON competitions(date);
CREATE INDEX IF NOT EXISTS idx_competitions_distance ON competitions(distance_label);
"""


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def insert_competition(conn, comp: Competition) -> int:
    cur = conn.execute(
        """
        INSERT INTO competitions (date, distance_label, distance_m, time_s, note, splits_json,
                                   weather_json, surface, placement, field_size, garmin_activity_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            comp.date.isoformat(),
            comp.distance_label,
            comp.distance_m,
            comp.time_s,
            comp.note,
            json.dumps([asdict(s) for s in comp.splits]),
            json.dumps(asdict(comp.weather)) if comp.weather else None,
            comp.surface,
            comp.placement,
            comp.field_size,
            comp.garmin_activity_id,
        ),
    )
    return cur.fetchone()["id"]


def row_to_competition(row) -> Competition:
    weather = Weather(**json.loads(row["weather_json"])) if row["weather_json"] else None
    return Competition(
        date=date_type.fromisoformat(row["date"]),
        distance_label=row["distance_label"],
        distance_m=row["distance_m"],
        time_s=row["time_s"],
        note=row["note"],
        splits=[Split(**d) for d in json.loads(row["splits_json"])],
        weather=weather,
        surface=row["surface"],
        placement=row["placement"],
        field_size=row["field_size"],
        garmin_activity_id=row["garmin_activity_id"],
    )


def list_competitions(distance_labels: list[str] | None = None) -> list[Competition]:
    query = "SELECT * FROM competitions WHERE 1=1"
    params: list[str] = []
    if distance_labels:
        placeholders = ",".join("%s" for _ in distance_labels)
        query += f" AND distance_label IN ({placeholders})"
        params.extend(distance_labels)
    query += " ORDER BY date ASC"

    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [row_to_competition(r) for r in rows]
