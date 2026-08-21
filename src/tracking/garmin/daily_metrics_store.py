from datetime import date as date_type
from datetime import datetime

from tracking.db import connect
from tracking.garmin.daily_metrics import DailyMetrics

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_metrics (
    id SERIAL PRIMARY KEY,
    date TEXT UNIQUE NOT NULL,
    resting_hr INTEGER,
    total_sleep_s INTEGER,
    time_in_bed_s INTEGER,
    deep_sleep_s INTEGER,
    light_sleep_s INTEGER,
    rem_sleep_s INTEGER,
    awake_s INTEGER,
    nap_s INTEGER,
    avg_hr_sleep REAL,
    avg_respiration_sleep REAL,
    sleep_start TEXT,
    sleep_end TEXT,
    source TEXT NOT NULL DEFAULT 'garmin_connect',
    created_at TEXT NOT NULL DEFAULT (now()::text)
);

CREATE INDEX IF NOT EXISTS idx_daily_metrics_date ON daily_metrics(date);
"""


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def upsert_daily_metrics(m: DailyMetrics) -> int:
    """Ersetzt einen bestehenden Tag (Delete+Insert), gleiches Muster wie
    entries.db.upsert_entry_for_activity - unproblematisch fuer eine
    Single-User-App ohne Nebenlaeufigkeit."""
    with connect() as conn:
        conn.execute("DELETE FROM daily_metrics WHERE date = %s", (m.date.isoformat(),))
        cur = conn.execute(
            """
            INSERT INTO daily_metrics (date, resting_hr, total_sleep_s, time_in_bed_s,
                                        deep_sleep_s, light_sleep_s, rem_sleep_s, awake_s,
                                        nap_s, avg_hr_sleep, avg_respiration_sleep,
                                        sleep_start, sleep_end, source)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                m.date.isoformat(),
                m.resting_hr,
                m.total_sleep_s,
                m.time_in_bed_s,
                m.deep_sleep_s,
                m.light_sleep_s,
                m.rem_sleep_s,
                m.awake_s,
                m.nap_s,
                m.avg_hr_sleep,
                m.avg_respiration_sleep,
                m.sleep_start.isoformat() if m.sleep_start else None,
                m.sleep_end.isoformat() if m.sleep_end else None,
                m.source,
            ),
        )
        return cur.fetchone()["id"]


def row_to_daily_metrics(row) -> DailyMetrics:
    return DailyMetrics(
        date=date_type.fromisoformat(row["date"]),
        resting_hr=row["resting_hr"],
        total_sleep_s=row["total_sleep_s"],
        time_in_bed_s=row["time_in_bed_s"],
        deep_sleep_s=row["deep_sleep_s"],
        light_sleep_s=row["light_sleep_s"],
        rem_sleep_s=row["rem_sleep_s"],
        awake_s=row["awake_s"],
        nap_s=row["nap_s"],
        avg_hr_sleep=row["avg_hr_sleep"],
        avg_respiration_sleep=row["avg_respiration_sleep"],
        sleep_start=datetime.fromisoformat(row["sleep_start"]) if row["sleep_start"] else None,
        sleep_end=datetime.fromisoformat(row["sleep_end"]) if row["sleep_end"] else None,
        source=row["source"],
    )


def list_daily_metrics(
    start_date: date_type | None = None,
    end_date: date_type | None = None,
) -> list[DailyMetrics]:
    query = "SELECT * FROM daily_metrics WHERE 1=1"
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
    return [row_to_daily_metrics(r) for r in rows]


def latest_date() -> date_type | None:
    with connect() as conn:
        row = conn.execute("SELECT MAX(date) AS d FROM daily_metrics").fetchone()
    return date_type.fromisoformat(row["d"]) if row and row["d"] else None
