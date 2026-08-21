import math
import statistics

from tracking.analysis.session_comparison import interval_metrics
from tracking.analysis.unit_matching import matching_entries
from tracking.entries.models import ManualEntry

REFERENCE = (
    "Log-lineare Regression (Laktat = exp(a + b*HF)) aus Einheiten MIT echten Laktatwerten "
    "derselben Kategorie+Wiederholungsdistanz - kalibriert ausschliesslich mit tatsaechlichen "
    "Messwerten, nie mit anderen Schaetzungen. Physiologisch begruendet durch den "
    "exponentiellen Anstieg der Blutlaktatkonzentration mit der Belastungsintensitaet."
)

MIN_CALIBRATION_POINTS = 2


def _calibration_points(
    category: str, rep_distance_m: int, all_entries: list[ManualEntry],
    exclude: ManualEntry | None = None,
) -> list[tuple[float, float]]:
    """(Arbeits-HF, Laktatwert)-Paare aus frueheren Einheiten derselben Kategorie+Distanz,
    die tatsaechlich einen gemessenen Laktatwert eingetragen haben."""
    points = []
    for e in matching_entries(all_entries, category, rep_distance_m, exclude=exclude):
        if not e.lactate:
            continue
        metrics = interval_metrics(e)
        if not metrics or metrics["avg_hr"] is None:
            continue
        peak_lactate = max(l.value_mmol for l in e.lactate)
        points.append((metrics["avg_hr"], peak_lactate))
    return points


def fit_log_linear(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """ln(Laktat) = a + b*HF. Braucht mindestens 2 Kalibrierpunkte mit unterschiedlicher HF."""
    if len(points) < MIN_CALIBRATION_POINTS:
        return None
    xs = [p[0] for p in points]
    ys_log = [math.log(p[1]) for p in points if p[1] > 0]
    if len(ys_log) != len(points):
        return None
    mean_x, mean_y = statistics.mean(xs), statistics.mean(ys_log)
    var = sum((x - mean_x) ** 2 for x in xs)
    if var == 0:
        return None
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys_log))
    b = cov / var
    a = mean_y - b * mean_x
    return a, b


def estimate_for_entry(entry: ManualEntry, all_entries: list[ManualEntry]) -> dict:
    if entry.lactate:
        return {"available": False, "reason": "Echter Laktatwert bereits eingetragen - keine Schaetzung noetig."}
    if not entry.category or not entry.rep_distance_m:
        return {"available": False, "reason": "Keine Wiederholungsdistanz vorhanden - keine Schaetzung moeglich."}

    metrics = interval_metrics(entry)
    if not metrics or metrics["avg_hr"] is None:
        return {"available": False, "reason": "Keine HF-Daten fuer die Arbeits-Laps dieser Einheit."}

    points = _calibration_points(entry.category, entry.rep_distance_m, all_entries, exclude=entry)
    fit = fit_log_linear(points)
    if fit is None:
        return {
            "available": False,
            "reason": "Keine Schaetzung moeglich - noch keine Laktat-Referenzwerte fuer diese "
                      "Kategorie+Distanz vorhanden.",
        }

    a, b = fit
    estimated = math.exp(a + b * metrics["avg_hr"])
    hr_min, hr_max = min(p[0] for p in points), max(p[0] for p in points)
    extrapolated = not (hr_min <= metrics["avg_hr"] <= hr_max)

    return {
        "available": True,
        "estimated_mmol": round(estimated, 1),
        "n_calibration_points": len(points),
        "extrapolated": extrapolated,
        "reference": REFERENCE,
    }
