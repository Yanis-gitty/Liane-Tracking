from dataclasses import dataclass
from datetime import date as date_type
from datetime import time as time_type

ENTRY_TYPES = ["training", "wettkampf", "uni", "termin"]
ENTRY_TYPE_LABELS = {"training": "Training", "wettkampf": "Wettkampf", "uni": "Uni", "termin": "Termin"}
ENTRY_TYPE_ICONS = {"training": "🏃", "wettkampf": "🏆", "uni": "🎓", "termin": "📌"}

# Wiederverwendung bestehender App-Palette-Farbtoken (Kategorie-/Status-Farben aus
# analysis/categories.py bzw. dem Readiness-Score) statt einer neuen, eigenen Farbwelt.
ENTRY_TYPE_COLORS = {
    "training": "#008300",   # gruen, wie Dauerlauf-Kategorie
    "wettkampf": "#d03b3b",  # rot, wie Status "critical"
    "uni": "#9085e9",        # lila, wie VO2max-Kategorie
    "termin": "#fab219",     # orange/gelb, wie Status "warning"
}

# Nur bei entry_type in ("training", "wettkampf") relevant.
SPORT_OPTIONS = ["laufen", "rad", "kraft", "langlauf", "sonstige"]
SPORT_LABELS = {"laufen": "Laufen", "rad": "Rad", "kraft": "Kraft", "langlauf": "Langlauf", "sonstige": "Sonstige"}
SPORT_ICONS = {"laufen": "🏃", "rad": "🚴", "kraft": "🏋", "langlauf": "🎿", "sonstige": "⛹"}

# Sportarten, fuer die eine Kilometerangabe sinnvoll ist (Kraft bewusst ausgenommen).
SPORTS_WITH_DISTANCE = {"laufen", "rad", "langlauf", "sonstige"}


@dataclass
class CalendarEntry:
    id: int | None
    entry_type: str  # ENTRY_TYPES
    title: str
    date: date_type
    start_time: time_type
    end_time: time_type
    sport: str | None = None                     # nur bei training/wettkampf
    expected_duration_min: float | None = None    # nur bei training/wettkampf
    expected_km: float | None = None               # nur bei training/wettkampf, sport != "kraft"
    notes: str = ""
