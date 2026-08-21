from dataclasses import dataclass
from datetime import date as date_type
from datetime import datetime


@dataclass
class DailyMetrics:
    """Taegliche Garmin-Wellness-Werte (RHR + Schlaf), ein Eintrag pro Kalendertag -
    unabhaengig von Aktivitaeten, auch an trainingsfreien Tagen vorhanden. Felder
    bleiben None statt 0, wenn Garmin fuer den Tag keinen Wert liefert (Geraet nicht
    getragen o.ae.) - nie als "kein Schlaf" fehlinterpretieren.
    """

    date: date_type
    resting_hr: int | None = None
    total_sleep_s: int | None = None
    time_in_bed_s: int | None = None
    deep_sleep_s: int | None = None
    light_sleep_s: int | None = None
    rem_sleep_s: int | None = None
    awake_s: int | None = None
    nap_s: int | None = None
    avg_hr_sleep: float | None = None
    avg_respiration_sleep: float | None = None
    sleep_start: datetime | None = None
    sleep_end: datetime | None = None
    source: str = "garmin_connect"
