"""Sleep-Need/Performance-Modell nach der Formel-Struktur aus 'Cycle-based workout
coaching' (Whoop-Patent, USPTO): SleepNeed = Baseline + Strain-Zuschlag(Sigmoid) +
Schlafdefizit-Uebertrag - Naps. Das Patent legt die Sigmoid-Formel fuer den Strain-
Zuschlag offen, formalisiert Baseline-Anpassung, Strain-Skala-Mapping und Debt-
Daempfung aber nicht vollstaendig - die hier gewaehlten Parameter (Perzentilrang-
Mapping auf 0-21, 14-Tage-Debt mit exponentieller Gewichtung, 2h-Debt-Deckel) sind
eigene, dokumentierte Konkretisierungen (siehe REFERENCE), keine Patent-Zitate.
"""

import math
import statistics
from datetime import date as date_type
from datetime import datetime, timedelta

from tracking.analysis.acwr import daily_loads
from tracking.analysis.monotony_strain import daily_strain
from tracking.entries.models import ManualEntry
from tracking.garmin.daily_metrics import DailyMetrics

BASELINE_DEFAULT_S = 7.5 * 3600
MIN_HISTORY_DAYS_FOR_ADAPTIVE_BASELINE = 14
BASELINE_WINDOW_DAYS = 42
DEBT_WINDOW_DAYS = 14
DEBT_DECAY = 0.85
DEBT_CAP_S = 2 * 3600

REFERENCE = (
    "Sleep-Need-Modell nach der Formel-Struktur aus 'Cycle-based workout coaching' "
    "(Whoop-Patent, USPTO): Baseline + Strain-Zuschlag (Sigmoid, patentseitig "
    "spezifiziert) + Schlafdefizit-Uebertrag - Naps. Strain-Mapping (eigene Taglast "
    "-> 0-21 Skala via Perzentilrang der letzten 90 Tage) und Debt-Daempfung "
    "(14 Tage exponentiell gewichtet, bei 2h gedeckelt) sind eigene, dokumentierte "
    "Konkretisierungen, da das Patent diese Details nicht vollstaendig formalisiert."
)


def _strain_contribution_s(strain: float) -> float:
    f1_hours = 1.71 / (1 + math.exp((17 - strain) / 3.5))
    return f1_hours * 3600


def _adaptive_baseline_s(daily_metrics: list[DailyMetrics], loads_by_date: dict, as_of: date_type) -> float | None:
    """Baseline aus 'ruhigen' Naechten (Strain <= Median) der letzten BASELINE_WINDOW_DAYS
    Tage, statt dem statischen Default - wird von compute_daily_needs() nur bei genug
    Sync-Historie versucht (siehe MIN_HISTORY_DAYS_FOR_ADAPTIVE_BASELINE). None (statt
    Exception) bei jedem unerwarteten Datenproblem in den Garmin-Sync-Rohdaten (z.B.
    unvollstaendige/korrupte Naechte) - das ist eine optionale Verfeinerung ueber dem
    statischen Default, kein Grund die gesamte Sleep-Need-Berechnung abzubrechen; der
    Aufrufer faellt dann auf BASELINE_DEFAULT_S zurueck."""
    try:
        window_metrics = [
            m for m in daily_metrics
            if m.total_sleep_s is not None and as_of - timedelta(days=BASELINE_WINDOW_DAYS) <= m.date <= as_of
        ]
        if not window_metrics:
            return None
        strains = {m.date: daily_strain(loads_by_date, m.date) for m in window_metrics}
        median_strain = statistics.median(strains.values())
        calm_tst = [m.total_sleep_s for m in window_metrics if strains[m.date] <= median_strain]
        if not calm_tst:
            return None
        return statistics.mean(calm_tst)
    except (TypeError, ValueError, AttributeError, statistics.StatisticsError):
        return None


def compute_daily_needs(
    entries: list[ManualEntry],
    daily_metrics: list[DailyMetrics],
    as_of: date_type,
    lookback_days: int = DEBT_WINDOW_DAYS + 5,
) -> dict[date_type, dict]:
    """Berechnet Sleep Need + Debt iterativ (aeltester -> neuester Tag im Fenster),
    da der Debt-Term die Need-Werte der Vortage braucht. Liefert pro Tag ein dict
    mit need_s/debt_s/baseline_s/strain. lookback_days bestimmt, wie weit vor as_of
    das Ergebnis-Fenster beginnt - Default deckt gerade genug ab, damit der Debt-Term
    fuer as_of eingeschwungen ist; fuer Verlaufscharts (z.B. 30-Tage-Performance-Trend)
    kann ein groesserer Wert uebergeben werden."""
    loads_by_date = daily_loads(entries)
    metrics_by_date = {m.date: m for m in daily_metrics}

    nights_with_data = {m.date for m in daily_metrics if m.total_sleep_s is not None}
    baseline_s = BASELINE_DEFAULT_S
    if len(nights_with_data) >= MIN_HISTORY_DAYS_FOR_ADAPTIVE_BASELINE:
        adaptive_baseline_s = _adaptive_baseline_s(daily_metrics, loads_by_date, as_of)
        if adaptive_baseline_s is not None:
            baseline_s = adaptive_baseline_s

    results: dict[date_type, dict] = {}
    start = as_of - timedelta(days=lookback_days)
    d = start
    while d <= as_of:
        strain_yesterday = daily_strain(loads_by_date, d - timedelta(days=1))
        f1_s = _strain_contribution_s(strain_yesterday)

        debt_s = 0.0
        for k in range(DEBT_WINDOW_DAYS):
            day_k = d - timedelta(days=1 + k)
            prev = results.get(day_k)
            m_k = metrics_by_date.get(day_k)
            if prev is None or m_k is None or m_k.total_sleep_s is None:
                continue
            deficit = max(0.0, prev["need_s"] - m_k.total_sleep_s)
            debt_s += deficit * (DEBT_DECAY ** k)
        debt_s = min(debt_s, DEBT_CAP_S)

        m_today = metrics_by_date.get(d)
        nap_s = (m_today.nap_s or 0) if m_today else 0
        need_s = baseline_s + f1_s + debt_s - nap_s

        results[d] = {"need_s": need_s, "debt_s": debt_s, "baseline_s": baseline_s, "strain": strain_yesterday}
        d += timedelta(days=1)

    return results


def performance_category(pct: float) -> str:
    if pct >= 95:
        return "Bedarf voll gedeckt"
    if pct >= 70:
        return "Ausreichend"
    return "Regeneration erschwert"


def sleep_performance_pct(total_sleep_s: int | None, need_s: float | None) -> float | None:
    if total_sleep_s is None or not need_s or need_s <= 0:
        return None
    return round(min(100.0, total_sleep_s / need_s * 100), 1)


def sleep_efficiency_pct(m: DailyMetrics | None) -> float | None:
    if not m or m.total_sleep_s is None or not m.time_in_bed_s:
        return None
    return round(m.total_sleep_s / m.time_in_bed_s * 100, 1)


def sleep_consistency_pct(daily_metrics: list[DailyMetrics], as_of: date_type, nights: int = 4) -> float | None:
    """Stabilitaet der Einschlafzeit: Schlafstart als Minuten nach 18:00 Uhr des
    Vortages normalisiert (vermeidet Mitternacht-Sprung-Artefakte bei roher
    Uhrzeit-Subtraktion), Stdev ueber die letzten `nights` Naechte, auf 0-100%
    gemappt (0min Streuung=100%, >=120min Streuung=0%)."""
    recent = [
        m for m in daily_metrics
        if m.sleep_start is not None and as_of - timedelta(days=nights) < m.date <= as_of
    ]
    if len(recent) < 2:
        return None
    anchors = []
    for m in recent:
        anchor = datetime.combine(m.date - timedelta(days=1), datetime.min.time()) + timedelta(hours=18)
        anchors.append((m.sleep_start - anchor).total_seconds() / 60)
    stdev_min = statistics.pstdev(anchors)
    return round(max(0.0, 100 - min(100.0, stdev_min / 120 * 100)), 1)


def performance_series(daily_metrics: list[DailyMetrics], needs_by_date: dict) -> list[dict]:
    """Sleep-Performance-% pro Nacht mit vorhandener TST - Grundlage fuer Verlaufscharts
    (z.B. 30-Tage-Trend im Analyse Dashboard). needs_by_date kommt aus compute_daily_needs()."""
    points = []
    for m in sorted(daily_metrics, key=lambda x: x.date):
        if m.total_sleep_s is None:
            continue
        need_s = needs_by_date.get(m.date, {}).get("need_s")
        pct = sleep_performance_pct(m.total_sleep_s, need_s)
        if pct is not None:
            points.append({"date": m.date, "performance": pct})
    return points


def sleep_phase_seconds(m: DailyMetrics | None) -> dict[str, int] | None:
    if not m or m.deep_sleep_s is None or m.light_sleep_s is None or m.rem_sleep_s is None:
        return None
    return {
        "Tief": m.deep_sleep_s,
        "Leicht": m.light_sleep_s,
        "REM": m.rem_sleep_s,
        "Wach": m.awake_s or 0,
    }
