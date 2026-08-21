import json
from dataclasses import asdict
from datetime import date as date_type
from datetime import datetime

from tracking.db import connect
from tracking.garmin.models import Activity, HRSample, Lap

SCHEMA = """
CREATE TABLE IF NOT EXISTS activities (
    id SERIAL PRIMARY KEY,
    external_id TEXT UNIQUE NOT NULL,
    start_time TEXT NOT NULL,
    activity_type TEXT NOT NULL,
    distance_m REAL NOT NULL,
    duration_s REAL NOT NULL,
    name TEXT,
    avg_hr INTEGER,
    max_hr INTEGER,
    elevation_gain_m REAL,
    avg_hrv_ms REAL,
    training_effect_aerobic REAL,
    training_effect_anaerobic REAL,
    avg_run_cadence REAL,
    max_run_cadence REAL,
    avg_stride_length_mm REAL,
    source TEXT NOT NULL,
    laps_json TEXT NOT NULL DEFAULT '[]',
    samples_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (now()::text)
);

CREATE INDEX IF NOT EXISTS idx_activities_start_time ON activities(start_time);
"""


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def _sample_to_dict(s: HRSample) -> dict:
    d = asdict(s)
    d["timestamp"] = s.timestamp.isoformat()
    return d


def _sample_from_dict(d: dict) -> HRSample:
    d = dict(d)
    d["timestamp"] = datetime.fromisoformat(d["timestamp"])
    return HRSample(**d)


def upsert_activity(conn, activity: Activity) -> tuple[int, bool]:
    """Speichert eine Aktivitaet (Garmin-Sync oder .FIT-Import); bereits vorhandene
    external_ids werden aktualisiert statt dupliziert, damit wiederholtes Syncen
    keine Duplikate erzeugt. `name` wird bei einem Re-Sync bewusst NICHT ueberschrieben,
    damit ein manuelles Umbenennen nicht durch den naechsten Sync verloren geht - dafuer
    gibt es die dedizierte rename_activity()-Funktion.
    """
    existing = conn.execute(
        "SELECT id FROM activities WHERE external_id = %s", (activity.external_id,)
    ).fetchone()

    shared_params = (
        activity.start_time.isoformat(),
        activity.activity_type,
        activity.distance_m,
        activity.duration_s,
        activity.avg_hr,
        activity.max_hr,
        activity.elevation_gain_m,
        activity.avg_hrv_ms,
        activity.training_effect_aerobic,
        activity.training_effect_anaerobic,
        activity.avg_run_cadence,
        activity.max_run_cadence,
        activity.avg_stride_length_mm,
        activity.source,
        json.dumps([asdict(lap) for lap in activity.laps]),
        json.dumps([_sample_to_dict(s) for s in activity.samples]),
    )

    if existing:
        conn.execute(
            """
            UPDATE activities SET start_time=%s, activity_type=%s, distance_m=%s, duration_s=%s,
                                   avg_hr=%s, max_hr=%s, elevation_gain_m=%s, avg_hrv_ms=%s,
                                   training_effect_aerobic=%s, training_effect_anaerobic=%s,
                                   avg_run_cadence=%s, max_run_cadence=%s, avg_stride_length_mm=%s,
                                   source=%s, laps_json=%s, samples_json=%s
            WHERE external_id=%s
            """,
            shared_params + (activity.external_id,),
        )
        return existing["id"], False

    cur = conn.execute(
        """
        INSERT INTO activities (external_id, name, start_time, activity_type, distance_m,
                                 duration_s, avg_hr, max_hr, elevation_gain_m, avg_hrv_ms,
                                 training_effect_aerobic, training_effect_anaerobic,
                                 avg_run_cadence, max_run_cadence, avg_stride_length_mm,
                                 source, laps_json, samples_json)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (activity.external_id, activity.name) + shared_params,
    )
    return cur.fetchone()["id"], True


def rename_activity(external_id: str, name: str) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE activities SET name = %s WHERE external_id = %s", (name, external_id)
        )


def row_to_activity(row) -> Activity:
    return Activity(
        external_id=row["external_id"],
        start_time=datetime.fromisoformat(row["start_time"]),
        activity_type=row["activity_type"],
        distance_m=row["distance_m"],
        duration_s=row["duration_s"],
        name=row["name"],
        avg_hr=row["avg_hr"],
        max_hr=row["max_hr"],
        elevation_gain_m=row["elevation_gain_m"],
        avg_hrv_ms=row["avg_hrv_ms"],
        training_effect_aerobic=row["training_effect_aerobic"],
        training_effect_anaerobic=row["training_effect_anaerobic"],
        avg_run_cadence=row["avg_run_cadence"],
        max_run_cadence=row["max_run_cadence"],
        avg_stride_length_mm=row["avg_stride_length_mm"],
        laps=[Lap(**d) for d in json.loads(row["laps_json"])],
        samples=[_sample_from_dict(d) for d in json.loads(row["samples_json"])],
        source=row["source"],
    )


_ACTIVITY_COLUMNS = (
    "id, external_id, start_time, activity_type, distance_m, duration_s, name, avg_hr, "
    "max_hr, elevation_gain_m, avg_hrv_ms, training_effect_aerobic, training_effect_anaerobic, "
    "avg_run_cadence, max_run_cadence, avg_stride_length_mm, source, laps_json, created_at"
)


def list_activities(
    start_date: date_type | None = None,
    end_date: date_type | None = None,
    include_samples: bool = True,
) -> list[Activity]:
    """include_samples=False laesst die HF/GPS-Zeitreihe (samples_json) weg - macht >99% des
    Zeilenumfangs aus (Postgres/Supabase: ~67MB von ~67.3MB bei 502 Aktivitaeten), aber wird
    nur fuer TRIMP/TID (HF-Zeitreihen-Auswertung) tatsaechlich gebraucht. Fuer reine Listen-/
    Metadaten-Anzeige (Training Log) spart das den Grossteil der Netzwerk-Uebertragung.
    """
    samples_col = "samples_json" if include_samples else "'[]' AS samples_json"
    query = f"SELECT {_ACTIVITY_COLUMNS}, {samples_col} FROM activities WHERE 1=1"
    params: list[str] = []
    if start_date:
        query += " AND start_time::date >= %s"
        params.append(start_date.isoformat())
    if end_date:
        query += " AND start_time::date <= %s"
        params.append(end_date.isoformat())
    query += " ORDER BY start_time ASC"

    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [row_to_activity(r) for r in rows]


def count() -> int:
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) AS c FROM activities").fetchone()["c"]
