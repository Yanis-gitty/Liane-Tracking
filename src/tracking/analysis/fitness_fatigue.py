import math
from datetime import date as date_type
from datetime import timedelta

REFERENCE = (
    "Banister Impulse-Response-Modell (Fitness-Fatigue), operationalisiert als "
    "Performance-Management-Chart (CTL/ATL/TSB) - siehe Foster, Rodriguez-Marroyo & "
    "de Koning (2017) 'Monitoring Training Loads: The Past, the Present, and the Future'. "
    "CTL = chronische Last ('Fitness', ~42-Tage-Zeitkonstante), ATL = akute Last "
    "('Fatigue', ~7-Tage-Zeitkonstante), TSB = CTL-ATL ('Form'/Frische)."
)


def compute_ctl_atl_tsb(
    daily_loads: dict[date_type, float],
    start_date: date_type,
    end_date: date_type,
    ctl_days: float = 42,
    atl_days: float = 7,
) -> dict:
    """EWMA-Fitness-Fatigue-Form-Serie ueber [start_date, end_date]. CTL/ATL starten
    bei 0 am ersten Tag der uebergebenen Historie - bei kurzer Datenhistorie (wie den
    ersten Wochen nach Garmin-Sync-Start) ist die CTL entsprechend noch nicht
    eingeschwungen und unterschaetzt die tatsaechliche chronische Last.
    """
    ctl_decay = math.exp(-1 / ctl_days)
    atl_decay = math.exp(-1 / atl_days)

    dates: list[date_type] = []
    ctl_series: list[float] = []
    atl_series: list[float] = []
    tsb_series: list[float] = []

    ctl, atl = 0.0, 0.0
    d = start_date
    while d <= end_date:
        tsb_series.append(ctl - atl)  # Form zu Beginn des Tages, vor der heutigen Belastung
        load = daily_loads.get(d, 0.0)
        ctl = ctl * ctl_decay + load * (1 - ctl_decay)
        atl = atl * atl_decay + load * (1 - atl_decay)
        dates.append(d)
        ctl_series.append(ctl)
        atl_series.append(atl)
        d += timedelta(days=1)

    return {
        "dates": dates,
        "ctl": ctl_series,
        "atl": atl_series,
        "tsb": tsb_series,
        "reference": REFERENCE,
    }
