import statistics

from tracking.analysis.categories import REP_DISTANCE_CATEGORIES
from tracking.analysis.unit_matching import matching_entries
from tracking.entries.models import ManualEntry
from tracking.garmin.models import Activity

REFERENCE = (
    "Leistungsvergleich zur letzten/letzten 1-3 gleichartigen Einheit(en) - Dauerlauf: "
    "Gesamtschnitt der Aktivitaet; Schwelle/VO2max/Laktatbildung: nur Arbeits-Laps, "
    "Zeit auf die Zieldistanz normiert, Vergleichsgruppe ueber Kategorie+Wiederholungs-"
    "distanz (siehe unit_matching), Wiederholungsanzahl kein Matching-Kriterium."
)

PACE_DEADZONE_S = 1.0  # s/km, unterhalb dessen ein Pace-Delta als "gleich" gilt
HR_DEADZONE_BPM = 1.0

_LABELS = {
    ("faster", "lower"): "Niedrigpulsiger & schneller",
    ("faster", "same"): "Schneller bei gleichem Puls",
    ("same", "lower"): "Gleiche Pace bei niedrigerem Puls",
    ("slower", "higher"): "Hoeherpulsiger & langsamer",
    ("slower", "same"): "Langsamer bei gleichem Puls",
    ("same", "higher"): "Gleiche Pace bei hoeherem Puls",
    ("faster", "higher"): "Schneller, aber hoeherpulsig",
    ("slower", "lower"): "Langsamer, aber niedrigpulsiger",
    ("same", "same"): "Unveraendert zur Vergleichsgruppe",
}

_GREEN = {("faster", "lower"), ("faster", "same"), ("same", "lower")}
_RED = {("slower", "higher"), ("slower", "same"), ("same", "higher")}


def _state(delta: float, deadzone: float, low_word: str, high_word: str) -> str:
    if delta <= -deadzone:
        return low_word
    if delta >= deadzone:
        return high_word
    return "same"


def classify_delta(pace_delta_s_per_km: float, hr_delta_bpm: float) -> tuple[str, str]:
    """Feste Label+Ampel-Zuordnung aus Pace-Delta (negativ=schneller) und HF-Delta
    (negativ=niedriger) - kein generierter Text, reine Tabellen-Auswahl."""
    pace_state = _state(pace_delta_s_per_km, PACE_DEADZONE_S, "faster", "slower")
    hr_state = _state(hr_delta_bpm, HR_DEADZONE_BPM, "lower", "higher")
    key = (pace_state, hr_state)
    label = _LABELS[key]
    if key in _GREEN:
        light = "gruen"
    elif key in _RED:
        light = "rot"
    else:
        light = "gelb"
    return label, light


def format_mmss(seconds: float) -> str:
    minutes, secs = divmod(round(seconds), 60)
    return f"{minutes}:{secs:02d}"


def _mean_or_none(values: list[float | None]) -> float | None:
    clean = [v for v in values if v is not None]
    return statistics.mean(clean) if clean else None


def dauerlauf_metrics(entry: ManualEntry, activities_by_id: dict[str, Activity]) -> dict | None:
    activity = activities_by_id.get(entry.garmin_activity_id) if entry.garmin_activity_id else None
    if not activity or not activity.distance_m or not activity.duration_s:
        return None
    pace = activity.duration_s / (activity.distance_m / 1000)
    return {
        "avg_pace_s_per_km": pace, "avg_hr": activity.avg_hr, "max_hr": activity.max_hr,
        "rep_time_s": None, "date": entry.date,
    }


def interval_metrics(entry: ManualEntry) -> dict | None:
    work_reps = [r for r in entry.reps if r.is_work]
    if not work_reps or not entry.rep_distance_m:
        return None
    normalized_times = [
        r.duration_s * (entry.rep_distance_m / r.distance_m) for r in work_reps if r.distance_m
    ]
    if not normalized_times:
        return None
    avg_normalized_time_s = statistics.mean(normalized_times)
    pace = avg_normalized_time_s / (entry.rep_distance_m / 1000)
    avg_hr = _mean_or_none([r.avg_hr for r in work_reps])
    max_hr = max((r.max_hr for r in work_reps if r.max_hr is not None), default=None)
    return {
        "avg_pace_s_per_km": pace, "avg_hr": avg_hr, "max_hr": max_hr,
        "rep_time_s": avg_normalized_time_s, "date": entry.date,
    }


DAUERLAUF_HISTORY = 5
INTERVAL_HISTORY = 3


def compare_entry(
    entry: ManualEntry, all_entries: list[ManualEntry], activities_by_id: dict[str, Activity],
) -> dict:
    if not entry.category:
        return {"available": False, "reason": "Keine Kategorie fuer diese Einheit ausgewaehlt."}

    if entry.category == "dauerlauf":
        current = dauerlauf_metrics(entry, activities_by_id)
        history_entries = [e for e in all_entries if e.category == "dauerlauf" and e is not entry]
        history_entries.sort(key=lambda e: e.date, reverse=True)
        history_entries = history_entries[:DAUERLAUF_HISTORY]
        history = [m for m in (dauerlauf_metrics(e, activities_by_id) for e in history_entries) if m]
    elif entry.category in {c.value for c in REP_DISTANCE_CATEGORIES} and entry.rep_distance_m:
        current = interval_metrics(entry)
        history_entries = matching_entries(all_entries, entry.category, entry.rep_distance_m, exclude=entry)
        history_entries = history_entries[:INTERVAL_HISTORY]
        history = [m for m in (interval_metrics(e) for e in history_entries) if m]
    else:
        return {"available": False, "reason": "Kategorie unterstuetzt aktuell keinen Vergleich."}

    if current is None:
        return {"available": False, "reason": "Fuer diese Einheit fehlen die noetigen Pace/Puls-Daten."}
    if not history:
        return {"available": False, "reason": "Noch keine vergleichbare fruehere Einheit gefunden."}

    hist_pace = _mean_or_none([h["avg_pace_s_per_km"] for h in history])
    hist_hr = _mean_or_none([h["avg_hr"] for h in history])
    hist_max_hr = _mean_or_none([h["max_hr"] for h in history])
    hist_rep_time = _mean_or_none([h["rep_time_s"] for h in history])
    if hist_pace is None:
        return {"available": False, "reason": "Vergleichs-Einheiten haben keine Pace-Daten."}

    pace_delta = current["avg_pace_s_per_km"] - hist_pace
    hr_delta = (current["avg_hr"] - hist_hr) if (current["avg_hr"] is not None and hist_hr is not None) else None
    max_hr_delta = (
        current["max_hr"] - hist_max_hr if (current["max_hr"] is not None and hist_max_hr is not None) else None
    )
    label, light = classify_delta(pace_delta, hr_delta if hr_delta is not None else 0.0)
    if hr_delta is None:
        light = "gelb"
        label = "Puls-Vergleich nicht moeglich (HF fehlt)"

    return {
        "available": True,
        "label": label,
        "traffic_light": light,
        "pace_delta_s_per_km": round(pace_delta, 1),
        "hr_delta_bpm": round(hr_delta, 1) if hr_delta is not None else None,
        "max_hr_delta_bpm": round(max_hr_delta, 1) if max_hr_delta is not None else None,
        "current_pace_s_per_km": round(current["avg_pace_s_per_km"], 1),
        "current_hr": round(current["avg_hr"], 1) if current["avg_hr"] is not None else None,
        "current_max_hr": round(current["max_hr"], 1) if current["max_hr"] is not None else None,
        "current_rep_time_s": round(current["rep_time_s"], 1) if current["rep_time_s"] is not None else None,
        "comparison_pace_s_per_km": round(hist_pace, 1),
        "comparison_hr": round(hist_hr, 1) if hist_hr is not None else None,
        "comparison_max_hr": round(hist_max_hr, 1) if hist_max_hr is not None else None,
        "comparison_rep_time_s": round(hist_rep_time, 1) if hist_rep_time is not None else None,
        "n_comparison_sessions": len(history),
        "reference": REFERENCE,
    }
