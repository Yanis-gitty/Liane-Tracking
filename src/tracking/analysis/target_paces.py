import math
import re
import statistics

from tracking.config import PERSONAL_BESTS

REFERENCE_DISTANCES_M = [200, 300, 400, 600, 800, 1000, 1200, 1500, 2000, 3000, 5000]


def _distance_from_key(key: str) -> float:
    match = re.match(r"(\d+)", key)
    return float(match.group(1))


def fit_power_law(pbs: dict[str, float] = PERSONAL_BESTS) -> tuple[float, float]:
    """Fittet T = a * D^b (log-log-Regression) auf die vorhandenen Bestzeiten.
    Liefert eine individuelle Geschwindigkeits-Ausdauer-Kurve statt eines
    generischen Riegel-Exponenten (1.06) - genauer im Bereich der PBs,
    Extrapolation ausserhalb (z.B. 200m) ist entsprechend unsicherer.
    """
    points = [(_distance_from_key(k), t) for k, t in pbs.items()]
    log_d = [math.log(d) for d, _ in points]
    log_t = [math.log(t) for _, t in points]

    mean_d, mean_t = statistics.mean(log_d), statistics.mean(log_t)
    cov = sum((d - mean_d) * (t - mean_t) for d, t in zip(log_d, log_t))
    var = sum((d - mean_d) ** 2 for d in log_d)
    b = cov / var
    a = math.exp(mean_t - b * mean_d)
    return a, b


def predict_time_s(distance_m: float, a: float, b: float) -> float:
    return a * distance_m ** b


def format_time(seconds: float) -> str:
    minutes, secs = divmod(round(seconds), 60)
    return f"{minutes}:{secs:02d}"


def target_paces(pbs: dict[str, float] = PERSONAL_BESTS) -> dict:
    a, b = fit_power_law(pbs)
    known_distances = {_distance_from_key(k) for k in pbs}

    predictions = {}
    for distance in REFERENCE_DISTANCES_M:
        t = predict_time_s(distance, a, b)
        pace_per_km = t / (distance / 1000)
        predictions[f"{distance}m"] = {
            "predicted_time": format_time(t),
            "pace_per_km": format_time(pace_per_km),
            "extrapolated": distance not in known_distances and (
                distance < min(known_distances) or distance > max(known_distances)
            ),
        }

    pace_5k = predict_time_s(5000, a, b) / 5
    threshold_pace = pace_5k + 10  # Faustregel: T-Pace ~5-15s/km langsamer als 5k-Pace (Daniels-Heuristik)
    easy_pace_low = pace_5k + 60
    easy_pace_high = pace_5k + 90

    return {
        "model": f"T = {a:.4f} * D^{b:.4f} (log-log-Fit auf PBs)",
        "predictions": predictions,
        "threshold_pace_per_km": format_time(threshold_pace),
        "easy_pace_range_per_km": f"{format_time(easy_pace_low)}-{format_time(easy_pace_high)}",
        "reference": "Riegel (1981) Power-Law-Modell, individuell gefittet; "
                     "Schwellen-/Easy-Pace-Offsets als Faustregel (Daniels-Heuristik), nicht "
                     "aus einem Laktatstufentest abgeleitet.",
    }
