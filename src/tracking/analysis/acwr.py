from collections import defaultdict
from datetime import date as date_type
from datetime import timedelta

from tracking.entries.models import ManualEntry

IMPELLIZZERI_CAVEAT = (
    "ACWR ist als Einzelkennzahl methodisch umstritten (Impellizzeri et al. 2020, 2021): "
    "mathematische Kopplung von akuter und chronischer Last, Ratio-Kennzahlen verschleiern "
    "absolute Belastungshoehen, kausale Evidenz fuer Verletzungspraevention schwach. "
    "Als Trend-Indikator neben absoluter Last und subjektiven Marken nutzen, nicht als "
    "harte Grenze."
)


def daily_loads(entries: list[ManualEntry]) -> dict[date_type, float]:
    totals: dict[date_type, float] = defaultdict(float)
    for entry in entries:
        totals[entry.date] += entry.load
    return dict(totals)


def calculate_acwr(entries: list[ManualEntry], as_of: date_type | None = None) -> dict:
    if not entries:
        return {"acute": 0.0, "chronic": 0.0, "acwr": None, "zone": "keine Daten",
                "caveat": IMPELLIZZERI_CAVEAT}

    as_of = as_of or max(e.date for e in entries)
    loads = daily_loads(entries)

    def mean_load(days: int) -> float:
        window = [loads.get(as_of - timedelta(days=d), 0.0) for d in range(days)]
        return sum(window) / days

    acute = mean_load(7)
    chronic = mean_load(28)
    acwr = (acute / chronic) if chronic > 0 else None

    zone = "keine Daten"
    if acwr is not None:
        if acwr < 0.8:
            zone = "unter Sweet-Spot (evtl. Trainingsreiz zu gering)"
        elif acwr <= 1.3:
            zone = "Sweet-Spot (0.8-1.3)"
        elif acwr <= 1.5:
            zone = "erhoehtes Risiko (1.3-1.5)"
        else:
            zone = "hohes Risiko (>1.5)"

    return {
        "as_of": as_of,
        "acute_avg_daily_load": round(acute, 1),
        "chronic_avg_daily_load": round(chronic, 1),
        "acwr": round(acwr, 2) if acwr is not None else None,
        "zone": zone,
        "caveat": IMPELLIZZERI_CAVEAT,
        "reference": "Session-RPE-Load nach Foster (2001); ACWR-Zonen nach Gabbett (2016)",
    }
