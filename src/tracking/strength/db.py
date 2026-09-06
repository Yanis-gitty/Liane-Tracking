"""Persistenzschicht fuer das Kraft-Modul, gleiches Muster wie entries/db.py: eigenes
SCHEMA + init_db() in Postgres (siehe db.py-Docstring - Streamlit Community Cloud haelt
kein Dateisystem zuverlaessig ueber Redeploys, daher zusammen mit activities/entries/
competitions in Supabase statt lokalem SQLite).
"""

import json
from datetime import date as date_type

from tracking.db import connect
from tracking.strength.models import Exercise, SetDetail, Workout, WorkoutExercise

SCHEMA = """
CREATE TABLE IF NOT EXISTS exercises (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    muscle_groups_json TEXT NOT NULL DEFAULT '[]',
    bodyweight BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TEXT NOT NULL DEFAULT (now()::text),
    last_used_at TEXT,
    last_sets INTEGER,
    last_reps TEXT,
    last_weight_kg REAL,
    last_rpe INTEGER
);

CREATE TABLE IF NOT EXISTS workouts (
    id SERIAL PRIMARY KEY,
    date TEXT NOT NULL,
    overall_rpe INTEGER,
    created_at TEXT NOT NULL DEFAULT (now()::text)
);

CREATE INDEX IF NOT EXISTS idx_workouts_date ON workouts(date);

CREATE TABLE IF NOT EXISTS workout_exercises (
    id SERIAL PRIMARY KEY,
    workout_id INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
    exercise_id INTEGER NOT NULL REFERENCES exercises(id),
    exercise_name TEXT NOT NULL,
    order_index INTEGER NOT NULL DEFAULT 0,
    sets INTEGER NOT NULL,
    reps TEXT NOT NULL,
    weight_kg REAL,
    rpe INTEGER,
    sets_detail_json TEXT NOT NULL DEFAULT '[]'
);

CREATE INDEX IF NOT EXISTS idx_workout_exercises_workout ON workout_exercises(workout_id);
CREATE INDEX IF NOT EXISTS idx_workout_exercises_exercise ON workout_exercises(exercise_id);
"""


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


# --- Exercises ---------------------------------------------------------------------

def _row_to_exercise(row) -> Exercise:
    return Exercise(
        id=row["id"],
        name=row["name"],
        muscle_groups=json.loads(row["muscle_groups_json"]),
        bodyweight=row["bodyweight"],
        created_at=row["created_at"],
        last_used_at=date_type.fromisoformat(row["last_used_at"]) if row["last_used_at"] else None,
        last_sets=row["last_sets"],
        last_reps=row["last_reps"],
        last_weight_kg=row["last_weight_kg"],
        last_rpe=row["last_rpe"],
    )


def list_exercises() -> list[Exercise]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM exercises ORDER BY name ASC").fetchall()
    return [_row_to_exercise(r) for r in rows]


def find_exercise_by_name(name: str) -> Exercise | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM exercises WHERE lower(name) = lower(%s)", (name,)
        ).fetchone()
    return _row_to_exercise(row) if row else None


def search_exercises(query: str, limit: int = 8) -> list[Exercise]:
    """Substring-Suche fuer die Autocomplete-Vorschlaege (Spezifikation Punkt 4, Fall B) -
    ohne eigenes JS-Autocomplete-Widget, daher rerun-basiert (idiomatisches Streamlit-Muster)."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM exercises WHERE name ILIKE %s ORDER BY last_used_at DESC NULLS LAST, name ASC LIMIT %s",
            (f"%{query}%", limit),
        ).fetchall()
    return [_row_to_exercise(r) for r in rows]


def list_recent_exercises(limit: int = 6) -> list[Exercise]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM exercises WHERE last_used_at IS NOT NULL "
            "ORDER BY last_used_at DESC LIMIT %s",
            (limit,),
        ).fetchall()
    return [_row_to_exercise(r) for r in rows]


def create_exercise(name: str, muscle_groups: list[str], bodyweight: bool = False) -> Exercise:
    with connect() as conn:
        row = conn.execute(
            """
            INSERT INTO exercises (name, muscle_groups_json, bodyweight)
            VALUES (%s, %s, %s)
            RETURNING *
            """,
            (name, json.dumps(muscle_groups), bodyweight),
        ).fetchone()
    return _row_to_exercise(row)


def upsert_exercise_last_used(
    exercise_id: int, used_at: date_type, sets: int, reps: str, weight_kg: float | None, rpe: int | None
) -> None:
    """Haelt die last_*-Kurzfassung auf der Uebung aktuell - nur wenn used_at nicht vor dem
    bisher gespeicherten last_used_at liegt, damit das Bearbeiten eines AELTEREN Trainings
    (Punkt 9) nicht faelschlich die "Letztes Mal"-Anzeige eines neueren Trainings ueberschreibt."""
    with connect() as conn:
        row = conn.execute(
            "SELECT last_used_at FROM exercises WHERE id = %s", (exercise_id,)
        ).fetchone()
        current_last = row["last_used_at"] if row else None
        if current_last and date_type.fromisoformat(current_last) > used_at:
            return
        conn.execute(
            """
            UPDATE exercises
            SET last_used_at = %s, last_sets = %s, last_reps = %s, last_weight_kg = %s, last_rpe = %s
            WHERE id = %s
            """,
            (used_at.isoformat(), sets, reps, weight_kg, rpe, exercise_id),
        )


def previous_value(exercise_id: int, before_date: date_type, exclude_workout_id: int | None = None) -> WorkoutExercise | None:
    """Letzter dokumentierter Wert fuer diese Uebung VOR dem angegebenen Datum (Spezifikation
    Punkt 12: "Letztes Mal") - exclude_workout_id noetig, damit beim Bearbeiten eines
    bestehenden Trainings nicht dessen eigene Zeile als "letztes Mal" gegen sich selbst
    angezeigt wird."""
    query = """
        SELECT we.* FROM workout_exercises we
        JOIN workouts w ON w.id = we.workout_id
        WHERE we.exercise_id = %s AND w.date < %s
    """
    params: list = [exercise_id, before_date.isoformat()]
    if exclude_workout_id is not None:
        query += " AND we.workout_id != %s"
        params.append(exclude_workout_id)
    query += " ORDER BY w.date DESC, we.id DESC LIMIT 1"

    with connect() as conn:
        row = conn.execute(query, params).fetchone()
    return _row_to_workout_exercise(row) if row else None


# --- Workouts ------------------------------------------------------------------------

def _row_to_workout_exercise(row) -> WorkoutExercise:
    return WorkoutExercise(
        id=row["id"],
        exercise_id=row["exercise_id"],
        exercise_name=row["exercise_name"],
        sets=row["sets"],
        reps=row["reps"],
        weight_kg=row["weight_kg"],
        rpe=row["rpe"],
        sets_detail=[SetDetail(**d) for d in json.loads(row["sets_detail_json"])],
    )


def get_workout(workout_id: int) -> Workout | None:
    with connect() as conn:
        wrow = conn.execute("SELECT * FROM workouts WHERE id = %s", (workout_id,)).fetchone()
        if not wrow:
            return None
        erows = conn.execute(
            "SELECT * FROM workout_exercises WHERE workout_id = %s ORDER BY order_index ASC, id ASC",
            (workout_id,),
        ).fetchall()
    return Workout(
        id=wrow["id"],
        date=date_type.fromisoformat(wrow["date"]),
        overall_rpe=wrow["overall_rpe"],
        exercises=[_row_to_workout_exercise(r) for r in erows],
    )


def list_workouts() -> list[Workout]:
    """Alle Trainings (ohne Uebungszeilen, fuer Training-Log-Tabelle und Seiten-Navigation) -
    chronologisch aufsteigend, damit "Training X von Y" und die Swipe-Reihenfolge (aeltestes
    zuerst, neuestes zuletzt = letzte Seite im Block) konsistent sind."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, date, overall_rpe FROM workouts ORDER BY date ASC, id ASC"
        ).fetchall()
    return [Workout(id=r["id"], date=date_type.fromisoformat(r["date"]), overall_rpe=r["overall_rpe"]) for r in rows]


def create_workout(date: date_type, overall_rpe: int | None = None) -> int:
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO workouts (date, overall_rpe) VALUES (%s, %s) RETURNING id",
            (date.isoformat(), overall_rpe),
        ).fetchone()
    return row["id"]


def update_workout(workout_id: int, date: date_type, overall_rpe: int | None) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE workouts SET date = %s, overall_rpe = %s WHERE id = %s",
            (date.isoformat(), overall_rpe, workout_id),
        )


def delete_workout(workout_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM workouts WHERE id = %s", (workout_id,))


def add_workout_exercise(
    workout_id: int,
    exercise_id: int,
    exercise_name: str,
    sets: int,
    reps: str,
    weight_kg: float | None,
    rpe: int | None,
    sets_detail: list[SetDetail] | None = None,
    order_index: int = 0,
) -> int:
    with connect() as conn:
        row = conn.execute(
            """
            INSERT INTO workout_exercises
                (workout_id, exercise_id, exercise_name, order_index, sets, reps, weight_kg, rpe, sets_detail_json)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                workout_id, exercise_id, exercise_name, order_index, sets, reps, weight_kg, rpe,
                json.dumps([d.__dict__ for d in (sets_detail or [])]),
            ),
        ).fetchone()
    return row["id"]


def update_workout_exercise(
    workout_exercise_id: int,
    sets: int,
    reps: str,
    weight_kg: float | None,
    rpe: int | None,
    sets_detail: list[SetDetail] | None = None,
) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE workout_exercises
            SET sets = %s, reps = %s, weight_kg = %s, rpe = %s, sets_detail_json = %s
            WHERE id = %s
            """,
            (sets, reps, weight_kg, rpe, json.dumps([d.__dict__ for d in (sets_detail or [])]), workout_exercise_id),
        )


def delete_workout_exercise(workout_exercise_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM workout_exercises WHERE id = %s", (workout_exercise_id,))


def weight_history_for_exercise(exercise_id: int) -> list[tuple[date_type, int, str, float | None, int | None]]:
    """(Datum, Saetze, Wiederholungen, Gewicht, RPE) je Vorkommen dieser Uebung, chronologisch -
    Grundlage fuer die Entwicklungsgraphen (Spezifikation Punkt 10/11), Saetze zusaetzlich
    fuer die Volumen-Messgroesse (Saetze x Wdh x Gewicht)."""
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT w.date AS date, we.sets AS sets, we.reps AS reps, we.weight_kg AS weight_kg, we.rpe AS rpe
            FROM workout_exercises we
            JOIN workouts w ON w.id = we.workout_id
            WHERE we.exercise_id = %s
            ORDER BY w.date ASC
            """,
            (exercise_id,),
        ).fetchall()
    return [
        (date_type.fromisoformat(r["date"]), r["sets"], r["reps"], r["weight_kg"], r["rpe"])
        for r in rows
    ]
