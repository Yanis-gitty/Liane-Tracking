"""Einmaliges Migrationsskript: kopiert die bestehenden Trainingsdaten aus der lokalen
SQLite-Datei (data/training.db) in die neue Postgres-Datenbank (Supabase, Zugangsdaten
ueber tracking.config/st.secrets). Die SQLite-Datei wird nur gelesen, nicht veraendert.

Aufruf: .venv\\Scripts\\python.exe scripts\\migrate_to_postgres.py
"""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tracking import db as pg
from tracking.competitions import db as competitions_db
from tracking.config import TRAINING_DB_PATH
from tracking.entries import db as entries_db
from tracking.garmin import store as activity_store

def _sqlite_rows(table: str) -> list[sqlite3.Row]:
    conn = sqlite3.connect(TRAINING_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(f"SELECT * FROM {table}").fetchall()
    finally:
        conn.close()


def _migrate_table(table: str, columns: list[str]) -> tuple[int, int]:
    rows = _sqlite_rows(table)
    col_list = ", ".join(columns)
    placeholders = ", ".join("%s" for _ in columns)
    with pg.connect() as conn:
        for row in rows:
            values = tuple(row[c] for c in columns)
            conn.execute(
                f"INSERT INTO {table} ({col_list}) VALUES ({placeholders}) "
                f"ON CONFLICT (id) DO NOTHING",
                values,
            )
        max_id_row = conn.execute(f"SELECT COALESCE(MAX(id), 0) AS m FROM {table}").fetchone()
        max_id = max_id_row["m"]
        if max_id:
            conn.execute(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), %s)", (max_id,)
            )
        pg_count = conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
    return len(rows), pg_count


def main() -> None:
    if not TRAINING_DB_PATH.exists():
        print(f"Keine lokale SQLite-Datei gefunden unter {TRAINING_DB_PATH} - nichts zu migrieren.")
        return

    print("Erzeuge Postgres-Schema (activities, entries, competitions)...")
    activity_store.init_db()
    entries_db.init_db()
    competitions_db.init_db()

    activities_cols = [
        "id", "external_id", "start_time", "activity_type", "distance_m", "duration_s",
        "name", "avg_hr", "max_hr", "elevation_gain_m", "avg_hrv_ms",
        "training_effect_aerobic", "training_effect_anaerobic", "avg_run_cadence",
        "max_run_cadence", "avg_stride_length_mm", "source", "laps_json", "samples_json",
        "created_at",
    ]
    entries_cols = [
        "id", "date", "duration_min", "training_type", "rpe_legs", "rpe_cardio", "note",
        "lactate_json", "sleep_hours", "sleep_quality", "stress_level",
        "muscle_soreness_json", "shoes", "surface", "injuries_json", "weather_json",
        "garmin_activity_id", "resting_hr", "category", "rep_distance_m", "reps_json",
        "created_at",
    ]
    competitions_cols = [
        "id", "date", "distance_label", "distance_m", "time_s", "note", "splits_json",
        "weather_json", "surface", "placement", "field_size", "garmin_activity_id",
        "created_at",
    ]

    print("Migriere activities...")
    src_n, dst_n = _migrate_table("activities", activities_cols)
    print(f"  SQLite: {src_n} Zeilen -> Postgres: {dst_n} Zeilen")

    print("Migriere entries...")
    src_n, dst_n = _migrate_table("entries", entries_cols)
    print(f"  SQLite: {src_n} Zeilen -> Postgres: {dst_n} Zeilen")

    print("Migriere competitions...")
    src_n, dst_n = _migrate_table("competitions", competitions_cols)
    print(f"  SQLite: {src_n} Zeilen -> Postgres: {dst_n} Zeilen")

    print("Fertig. Lokale SQLite-Datei bleibt unveraendert als Backup erhalten.")


if __name__ == "__main__":
    main()
