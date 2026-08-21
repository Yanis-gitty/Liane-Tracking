import bisect
import math
import statistics
from datetime import date as date_type
from datetime import timedelta

from tracking.analysis.acwr import daily_loads
from tracking.entries.models import ManualEntry

DAILY_STRAIN_WINDOW_DAYS = 90
DAILY_STRAIN_MIN_DAYS = 10
DAILY_STRAIN_DEFAULT = 10.0


def daily_strain(loads_by_date: dict, target_date: date_type) -> float:
    """Tagesbelastung auf einer 0-21-Skala (WHOOP-artig), aus der bereits
    vorhandenen Session-RPE x Dauer-Taglast (acwr.daily_loads()) abgeleitet:
    Perzentilrang der Taglast unter den eigenen letzten 90 Tagen. Zentrale
    Implementierung - wird sowohl fuer die Belastungssteuerung-Anzeige als auch
    fuer das Sleep-Need-Strain-Mapping (analysis/sleep_need.py) genutzt, um
    zwei getrennte Implementierungen derselben Kennzahl zu vermeiden. Neutral
    (10.0) bei weniger als 10 Tagen mit Last > 0 in der Historie.
    """
    window = [loads_by_date.get(target_date - timedelta(days=d), 0.0) for d in range(DAILY_STRAIN_WINDOW_DAYS)]
    positive = sorted(v for v in window if v > 0)
    n = len(positive)
    if n < DAILY_STRAIN_MIN_DAYS:
        return DAILY_STRAIN_DEFAULT
    today_load = loads_by_date.get(target_date, 0.0)
    idx = bisect.bisect_left(positive, today_load)
    return round(21 * idx / n, 2)


def calculate_monotony_strain(entries: list[ManualEntry], as_of: date_type | None = None) -> dict:
    """Foster (1998): Monotony = mean(daily load)/SD(daily load) ueber 7 Tage;
    Strain = wochentotale Last * Monotony. Hohe Monotony (>2.0 als gaengige
    Faustregel) bei gleichzeitig hoher Last gilt als Risikomarker fuer
    Uebertraining/Krankheit/Verletzung.
    """
    if not entries:
        return {"monotony": None, "strain": None, "weekly_load": 0.0, "flag": "keine Daten"}

    as_of = as_of or max(e.date for e in entries)
    loads = daily_loads(entries)
    week = [loads.get(as_of - timedelta(days=d), 0.0) for d in range(7)]

    mean_load = statistics.mean(week)
    sd_load = statistics.pstdev(week)
    monotony = (mean_load / sd_load) if sd_load > 0 else None
    weekly_load = sum(week)
    strain = (weekly_load * monotony) if monotony is not None else None

    flag = "keine Daten"
    if monotony is not None:
        flag = "erhoeht (>2.0) - Belastung variieren" if monotony > 2.0 else "unauffaellig"

    return {
        "as_of": as_of,
        "weekly_load": round(weekly_load, 1),
        "mean_daily_load": round(mean_load, 1),
        "monotony": round(monotony, 2) if monotony is not None else None,
        "strain": round(strain, 1) if strain is not None else None,
        "flag": flag,
        "reference": "Foster (1998), Monitoring training in athletes",
    }
