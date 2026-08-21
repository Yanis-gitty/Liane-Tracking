from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class HRSample:
    timestamp: datetime
    heart_rate: int | None
    pace_s_per_km: float | None
    altitude_m: float | None
    lat: float | None
    lon: float | None
    cadence_spm: float | None = None  # Schritte/Minute, aus directRunCadence


@dataclass
class Lap:
    index: int
    distance_m: float
    duration_s: float
    avg_hr: int | None
    avg_pace_s_per_km: float | None
    max_hr: int | None = None


@dataclass
class Activity:
    external_id: str  # Garmin activityId or FIT file checksum/name
    start_time: datetime
    activity_type: str
    distance_m: float
    duration_s: float
    name: str | None = None  # Garmins activityName, oder vom Nutzer umbenannt
    avg_hr: int | None = None
    max_hr: int | None = None
    elevation_gain_m: float | None = None
    avg_hrv_ms: float | None = None
    training_effect_aerobic: float | None = None    # Garmin/Firstbeat EPOC-basierter Score (0-5)
    training_effect_anaerobic: float | None = None
    # Lauftechnik-Rohdaten (siehe analysis/technique.py) - bewusst NICHT als "Laufoekonomie"
    # bezeichnet, da dafuer Sauerstoffkosten-Messung (Spiroergometrie) noetig waere.
    avg_run_cadence: float | None = None
    max_run_cadence: float | None = None
    avg_stride_length_mm: float | None = None
    laps: list[Lap] = field(default_factory=list)
    samples: list[HRSample] = field(default_factory=list)
    source: str = "garmin_connect"  # or "fit_file"

    def detect_intervals(self, pace_jump_threshold: float = 0.15) -> list[Lap]:
        """Flags laps whose pace differs from the activity's average pace by more
        than `pace_jump_threshold` (relative) as likely interval/recovery segments.
        Simple heuristic for the "Intervall-Erkennung aus Rohdaten" requirement;
        precise lap data from Garmin's own lap markers is preferred when present.
        """
        if not self.laps:
            return []
        avg_pace = self.duration_s / (self.distance_m / 1000) if self.distance_m else None
        if not avg_pace:
            return []
        return [
            lap for lap in self.laps
            if lap.avg_pace_s_per_km
            and abs(lap.avg_pace_s_per_km - avg_pace) / avg_pace > pace_jump_threshold
        ]
