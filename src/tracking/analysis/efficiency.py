from collections import defaultdict

from tracking.garmin.models import Activity

REFERENCE = (
    "Aerober Effizienzfaktor (Pace/HF-Verhaeltnis) - gaengige Praxis-Kennzahl fuer "
    "aerobe Fitnessentwicklung unabhaengig von RPE (vgl. Laktatschwellen-/Ausdauer-"
    "literatur in der DB); steigender EF bei aehnlicher Anstrengung deutet auf "
    "verbesserte aerobe Kapazitaet hin, kein Ersatz fuer einen Laktatstufentest."
)


def efficiency_factor(activity: Activity) -> float | None:
    if activity.activity_type != "running" or not activity.avg_hr or not activity.duration_s or not activity.distance_m:
        return None
    avg_speed_m_s = activity.distance_m / activity.duration_s
    return round(avg_speed_m_s / activity.avg_hr * 1000, 2)


def efficiency_weekly(activities: list[Activity]) -> list[dict]:
    by_week: dict[tuple[int, int], list[float]] = defaultdict(list)
    for activity in activities:
        ef = efficiency_factor(activity)
        if ef is not None:
            iso = activity.start_time.isocalendar()
            by_week[(iso[0], iso[1])].append(ef)

    weekly = []
    for (year, week), values in sorted(by_week.items()):
        weekly.append({
            "year": year,
            "week": week,
            "label": f"{year}-W{week:02d}",
            "avg_ef": round(sum(values) / len(values), 2),
            "n_runs": len(values),
        })
    return weekly
