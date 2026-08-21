"""Reine Funktionen fuer die 'Weekly Training'-Karte auf Home: Kategorisierung der
Garmin-Aktivitaeten in Laufen/Cross-Train/Kraft und Tages-Gruppierung - kein DB-Zugriff
(Testbarkeit), gleiches Prinzip wie scheduling/render.py. Kategorisierung beruht bewusst
nur auf Activity.activity_type (Garmin-Rohdaten), nicht auf der manuellen Tagebuch-
Kategorie (Dauerlauf/Schwelle/...), da fuer diese Karte explizit keine manuelle
Zusatzeingabe noetig sein soll.
"""

from datetime import date as date_type
from datetime import timedelta

from tracking.garmin.models import Activity

STRENGTH_ACTIVITY_TYPES = {"strength_training", "resistance_training"}


def activity_bucket(activity_type: str) -> str:
    """'running' | 'strength' | 'cross'."""
    t = (activity_type or "").lower()
    if "running" in t or t == "virtual_run":
        return "running"
    if t in STRENGTH_ACTIVITY_TYPES:
        return "strength"
    return "cross"


def week_bounds(today: date_type) -> tuple[date_type, date_type]:
    monday = today - timedelta(days=today.weekday())
    return monday, monday + timedelta(days=6)


def weekly_summary(activities: list[Activity]) -> dict:
    """Wochensummen fuer die drei Kopfzahlen: Laufkilometer, Cross-Train-Sekunden,
    Kraft-Sekunden."""
    running_km = sum(a.distance_m for a in activities if activity_bucket(a.activity_type) == "running") / 1000
    cross_s = sum(a.duration_s for a in activities if activity_bucket(a.activity_type) == "cross")
    strength_s = sum(a.duration_s for a in activities if activity_bucket(a.activity_type) == "strength")
    return {"running_km": running_km, "cross_s": cross_s, "strength_s": strength_s}


def group_by_day(activities: list[Activity], week_start: date_type) -> dict[date_type, list[Activity]]:
    by_day: dict[date_type, list[Activity]] = {week_start + timedelta(days=i): [] for i in range(7)}
    for a in activities:
        d = a.start_time.date()
        if d in by_day:
            by_day[d].append(a)
    for acts in by_day.values():
        acts.sort(key=lambda a: a.start_time)
    return by_day


def day_totals(by_day: dict[date_type, list[Activity]]) -> dict[date_type, dict]:
    """Pro Tag: Laufkilometer (fuer Hervorhebung + Anzeige an Lauftagen) und
    Gesamtdauer in Sekunden (fuer reine Cross-Train-/Kraft-Tage)."""
    totals = {}
    for d, acts in by_day.items():
        running_km = sum(a.distance_m for a in acts if activity_bucket(a.activity_type) == "running") / 1000
        total_s = sum(a.duration_s for a in acts)
        totals[d] = {"running_km": running_km, "total_s": total_s}
    return totals


def highlight_day(totals_by_day: dict[date_type, dict]) -> date_type | None:
    """Tag mit der hoechsten Laufkilometerzahl der Woche (analog Referenzbild) - None,
    wenn in der ganzen Woche gar nicht gelaufen wurde."""
    best_day, best_totals = max(totals_by_day.items(), key=lambda kv: kv[1]["running_km"], default=(None, None))
    if best_day is None or best_totals["running_km"] <= 0:
        return None
    return best_day


def format_duration(seconds: float) -> str:
    h, m = divmod(round(seconds / 60), 60)
    return f"{h}h {m:02d}m" if h else f"{m}min"


def format_activity_line(a: Activity) -> str:
    period = "AM" if a.start_time.hour < 14 else "PM"
    name = a.name or a.activity_type
    if activity_bucket(a.activity_type) == "running":
        detail = f"{a.distance_m / 1000:.1f} km"
    else:
        detail = format_duration(a.duration_s)
    return f"{period} · {name} - {detail}"


def format_day_total(totals: dict) -> str:
    if totals["running_km"] > 0:
        return f"{totals['running_km']:.1f} km"
    if totals["total_s"] > 0:
        return format_duration(totals["total_s"])
    return "Rest"
