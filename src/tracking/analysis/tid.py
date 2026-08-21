from collections import defaultdict

from tracking.garmin.models import Activity

# Seiler's 3-Zonen-Modell: Z1 < erste (ventilatorische/laktate) Schwelle,
# Z2 zwischen Schwelle 1 und 2, Z3 oberhalb Schwelle 2.
POLARIZED_TARGET = {"Z1": 80.0, "Z2": 5.0, "Z3": 15.0}


def calculate_tid(activities: list[Activity], hr_threshold_1: int, hr_threshold_2: int) -> dict:
    """Zeit-in-Zone ueber alle HF-Samples der uebergebenen Aktivitaeten, verglichen
    mit dem 80/20-Polarized-Zielmodell (Seiler 2010). hr_threshold_1/2 sind die
    individuellen Schwellen-Herzfrequenzen (z.B. aus einem Laktatstufentest) -
    ohne diese ist keine sinnvolle Zonenzuordnung moeglich.
    """
    seconds = {"Z1": 0.0, "Z2": 0.0, "Z3": 0.0}

    for activity in activities:
        samples = sorted(activity.samples, key=lambda s: s.timestamp)
        for prev, curr in zip(samples, samples[1:]):
            dt = (curr.timestamp - prev.timestamp).total_seconds()
            if dt <= 0 or dt > 30 or prev.heart_rate is None:
                continue
            if prev.heart_rate < hr_threshold_1:
                seconds["Z1"] += dt
            elif prev.heart_rate < hr_threshold_2:
                seconds["Z2"] += dt
            else:
                seconds["Z3"] += dt

    total = sum(seconds.values())
    if total == 0:
        return {"zone_pct": None, "deviation": None,
                "reference": "Seiler (2010), 3-Zonen-Modell / 80-20-Polarized"}

    zone_pct = {zone: round(sec / total * 100, 1) for zone, sec in seconds.items()}
    deviation = {zone: round(zone_pct[zone] - target, 1) for zone, target in POLARIZED_TARGET.items()}

    return {
        "total_hours": round(total / 3600, 1),
        "zone_pct": zone_pct,
        "target_pct": POLARIZED_TARGET,
        "deviation_pct_points": deviation,
        "reference": "Seiler (2010), 3-Zonen-Modell; Zielverteilung nach Polarized-80/20-Modell",
    }


def calculate_tid_weekly(activities: list[Activity], hr_threshold_1: int, hr_threshold_2: int) -> list[dict]:
    """TID-Trend: eine Zeile pro ISO-Woche, damit sich die Zonenverteilung ueber die
    Zeit als Graph darstellen laesst statt nur als Momentaufnahme."""
    by_week: dict[tuple[int, int], list[Activity]] = defaultdict(list)
    for activity in activities:
        iso = activity.start_time.isocalendar()
        by_week[(iso[0], iso[1])].append(activity)

    weekly = []
    for (year, week), week_activities in sorted(by_week.items()):
        result = calculate_tid(week_activities, hr_threshold_1, hr_threshold_2)
        if result.get("zone_pct"):
            weekly.append({"year": year, "week": week, "label": f"{year}-W{week:02d}", **result})
    return weekly
