import math
from collections import defaultdict
from datetime import date as date_type

from tracking.config import PHYSIO_PROFILE
from tracking.garmin.models import Activity

REFERENCE = (
    "Banister TRIMP (exponentieller HF-Reserve-Ansatz), siehe Akubat et al. (2012) und "
    "Foster, Rodriguez-Marroyo & de Koning (2017) 'Monitoring Training Loads: The Past, "
    "the Present, and the Future' - objektives, HF-basiertes Pendant zur subjektiven "
    "Session-RPE-Last aus dem Training Log."
)


def trimp_for_activity(activity: Activity) -> float | None:
    """Banister-TRIMP fuer eine einzelne Aktivitaet aus Dauer + Durchschnitts-HF.
    Braucht avg_hr - Aktivitaeten ohne HF-Daten (z.B. Krafttraining ohne Brustgurt)
    liefern None statt eines falschen Werts.
    """
    if not activity.avg_hr or not activity.duration_s:
        return None

    rest = PHYSIO_PROFILE["resting_hr_bpm"]
    hr_max = PHYSIO_PROFILE["max_hr_bpm"]
    hr_reserve = hr_max - rest
    if hr_reserve <= 0:
        return None

    hrr = max(0.0, min(1.0, (activity.avg_hr - rest) / hr_reserve))
    duration_min = activity.duration_s / 60
    if PHYSIO_PROFILE.get("sex", "m") == "f":
        weight = 0.86 * math.exp(1.67 * hrr)
    else:
        weight = 0.64 * math.exp(1.92 * hrr)
    return duration_min * hrr * weight


def daily_trimp(activities: list[Activity]) -> dict[date_type, float]:
    totals: dict[date_type, float] = defaultdict(float)
    for activity in activities:
        trimp = trimp_for_activity(activity)
        if trimp is not None:
            totals[activity.start_time.date()] += trimp
    return dict(totals)
