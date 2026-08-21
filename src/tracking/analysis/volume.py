from collections import defaultdict

from tracking.garmin.models import Activity

REFERENCE = (
    "Wochenvolumen (km/Minuten) nach Aktivitaetstyp - Basisgroesse fuer die "
    "Trainingsvolumen-/Periodisierungsliteratur (u.a. Haugen et al. 2021)."
)


def weekly_volume(activities: list[Activity]) -> list[dict]:
    by_week: dict[tuple[int, int], dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for activity in activities:
        iso = activity.start_time.isocalendar()
        key = (iso[0], iso[1])
        by_week[key]["km"] += activity.distance_m / 1000
        by_week[key]["min"] += activity.duration_s / 60
        by_week[key][f"km_{activity.activity_type}"] += activity.distance_m / 1000

    weekly = []
    for (year, week), values in sorted(by_week.items()):
        weekly.append({"year": year, "week": week, "label": f"{year}-W{week:02d}", **values})
    return weekly
