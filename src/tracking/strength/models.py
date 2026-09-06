"""Datenmodelle fuer das Kraft-Modul (Punkt 13 der Spezifikation: Exercise/Workout/
WorkoutExercise). Bewusst als eigenes Package neben garmin/entries/competitions, weil
Krafttraining eine komplett andere Datenform hat (Uebungsbibliothek + Satz-Struktur statt
Aktivitaets-/Tagebuch-Zeilen) und nichts mit dem COROS-Sync teilt.
"""

from dataclasses import dataclass, field
from datetime import date as date_type

# Reihenfolge bewusst wie in der Spezifikation (Punkt 3) - bestimmt auch die Legenden-
# Reihenfolge in der Koerperillustration.
MUSCLE_GROUPS: list[str] = ["Beine", "Gesäß", "Rücken", "Schultern", "Brust", "Arme", "Core"]

# Eine Farbe pro Muskelgruppe, konsistent zwischen Legende und Koerperillustration verwendet.
# Bewusst 7 gut unterscheidbare Farbtoene (keine sequenzielle Skala noetig, da es sich um
# kategoriale, nicht geordnete Gruppen handelt).
MUSCLE_GROUP_COLORS: dict[str, str] = {
    "Beine": "#22c55e",
    "Gesäß": "#a855f7",
    "Rücken": "#f43f5e",
    "Schultern": "#06b6d4",
    "Brust": "#84cc16",
    "Arme": "#eab308",
    "Core": "#f97316",
}

MUSCLE_GROUP_INACTIVE_COLOR = "#4b4358"

# Krafttraining findet laut Nutzerin planmaessig Montags und Freitags statt (Spezifikation
# Punkt 14) - Python-Wochentag-Indizes (Montag=0).
DEFAULT_STRENGTH_WEEKDAYS = {0, 4}

_WEEKDAY_NAMES_DE = [
    "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag",
]


def german_weekday_name(d: date_type) -> str:
    return _WEEKDAY_NAMES_DE[d.weekday()]


def is_default_strength_day(d: date_type) -> bool:
    return d.weekday() in DEFAULT_STRENGTH_WEEKDAYS


@dataclass
class Exercise:
    """Eintrag in der persoenlichen Uebungsbibliothek. last_* Felder sind eine denormalisierte
    Abkuerzung fuer die haeufigste Abfrage (Vorschlag beim erneuten Hinzufuegen derselben
    Uebung) - die eigentliche Historie steht in den WorkoutExercise-Zeilen, last_* wird bei
    jedem Speichern eines Workouts synchron mitgepflegt (siehe db.upsert_exercise_last_used).
    """

    id: int | None
    name: str
    muscle_groups: list[str] = field(default_factory=list)
    bodyweight: bool = False  # True = Gewicht ist Zusatzgewicht zum Koerpergewicht (z.B. Klimmzuege)
    created_at: str | None = None
    last_used_at: date_type | None = None
    last_sets: int | None = None
    last_reps: str | None = None
    last_weight_kg: float | None = None
    last_rpe: int | None = None


@dataclass
class SetDetail:
    """Einzelner Satz innerhalb der aufgeklappten Detailansicht (Spezifikation Punkt 6)."""

    reps: str
    weight_kg: float | None
    rpe: int | None


@dataclass
class WorkoutExercise:
    """Eine Uebungszeile innerhalb eines Trainings. exercise_id verweist auf die
    Uebungsbibliothek (Punkt 13: Referenz per ID, nicht nur Name), exercise_name ist ein
    Snapshot des Namens zum Zeitpunkt der Eintragung (bleibt stabil, falls die Uebung
    spaeter umbenannt wird)."""

    id: int | None
    exercise_id: int
    exercise_name: str
    sets: int
    reps: str  # Freitext, da sowohl Wiederholungen ("8", "12") als auch "max" oder Zeit ("45s") vorkommen
    weight_kg: float | None
    rpe: int | None
    sets_detail: list[SetDetail] = field(default_factory=list)


@dataclass
class Workout:
    """Ein Krafttraining = eine Seite im College-Block (Spezifikation Punkt 1)."""

    id: int | None
    date: date_type
    overall_rpe: int | None = None
    exercises: list[WorkoutExercise] = field(default_factory=list)

    @property
    def weekday(self) -> str:
        return german_weekday_name(self.date)
