from dataclasses import dataclass, field
from datetime import date as date_type

# Feste Regionen-Liste fuer den Verletzungs-Dropdown; "Sonstige" erlaubt Freitext in der UI.
INJURY_REGIONS = [
    "Achillessehne", "Knie", "Wade", "Oberschenkel", "Fuss", "Huefte", "Schienbein", "Sonstige",
]

# 5-stufige Schmerzskala (1=sehr leicht .. 5=sehr stark). Dark-Theme-Werte: Schweregrad laeuft
# ueber STEIGENDE Helligkeit/Vividness (nicht wie bei hellem Hintergrund abnehmend) - auf
# dunklem Grund wuerde ein dunkles Rot fuer Level 5 sonst im Hintergrund verschwinden statt
# als staerkstes Signal herauszustechen.
PAIN_LEVEL_COLORS = {
    1: "#7f1d1d",
    2: "#b91c1c",
    3: "#dc2626",
    4: "#ef4444",
    5: "#f87171",
}


@dataclass
class LactateMeasurement:
    label: str  # e.g. "nach Serie 3", "nach 10km"
    value_mmol: float


@dataclass
class MuscleSoreness:
    location: str
    intensity: int  # 0-10


@dataclass
class InjuryLogEntry:
    body_part: str  # Wert aus INJURY_REGIONS, oder Freitext bei "Sonstige"
    pain_level: int  # 1-5 (siehe PAIN_LEVEL_COLORS)
    note: str = ""

    @property
    def is_achilles(self) -> bool:
        return "achill" in self.body_part.lower()

    @property
    def color(self) -> str:
        return PAIN_LEVEL_COLORS.get(self.pain_level, PAIN_LEVEL_COLORS[3])


@dataclass
class Weather:
    temp_c: float | None = None
    humidity_pct: float | None = None
    wind_kmh: float | None = None
    conditions: str | None = None


@dataclass
class RepInterval:
    """Eine Wiederholung innerhalb einer Intervall-Einheit (Schwelle/VO2max/Laktatbildung),
    per Auto-Extraktion aus Garmin-Lap-Daten befuellt (Phase 2), hier manuell korrigierbar."""
    index: int
    distance_m: float
    duration_s: float
    avg_pace_s_per_km: float | None
    avg_hr: int | None
    max_hr: int | None
    is_work: bool  # False = erkannte Pause/Erholung zwischen den Wiederholungen


@dataclass
class ManualEntry:
    date: date_type
    duration_min: float
    training_type: str

    # Pflichtfelder
    rpe_legs: int  # 1-10 (CR-10), muskulaer/orthopaedisch
    rpe_cardio: int  # 1-10 (CR-10), kardiozirkulatorisch
    note: str

    # Optionale Felder
    lactate: list[LactateMeasurement] = field(default_factory=list)
    sleep_hours: float | None = None
    sleep_quality: int | None = None  # 1-5
    stress_level: int | None = None  # 1-10
    muscle_soreness: list[MuscleSoreness] = field(default_factory=list)
    shoes: str | None = None
    surface: str | None = None
    injuries: list[InjuryLogEntry] = field(default_factory=list)

    # Intensitaetskategorie (zusaetzlich zu training_type, siehe analysis/categories.py) -
    # nur bei Lauf-Einheiten gesetzt; rep_distance_m/reps nur bei den drei Intervall-
    # Kategorien (Schwelle/VO2max/Laktatbildung) relevant.
    category: str | None = None
    rep_distance_m: int | None = None
    reps: list[RepInterval] = field(default_factory=list)

    # Automatisch befuellt
    weather: Weather | None = None
    garmin_activity_id: str | None = None
    resting_hr: int | None = None

    @property
    def session_rpe(self) -> float:
        """Kombinierter RPE fuer die Session-RPE-Load-Formel (Foster 2001).
        Mittelwert aus Beine/Kreislauf-RPE, da Foster's Modell einen einzelnen
        CR-10-Wert je Einheit erwartet, wir aber beide Komponenten separat
        erfassen (nuetzlich fuer die Unterscheidung muskulaerer vs.
        kardiozirkulatorischer Ermuedung).
        """
        return (self.rpe_legs + self.rpe_cardio) / 2

    @property
    def load(self) -> float:
        return self.session_rpe * self.duration_min

    @property
    def has_achilles_flag(self) -> bool:
        return any(i.is_achilles for i in self.injuries)
