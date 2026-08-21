import statistics
from datetime import timedelta

from tracking.entries.models import ManualEntry

REFERENCE = (
    "RPE Beine/Kreislauf getrennt erfasst (CR-10), um muskulaere von "
    "kardiozirkulaerer Ermuedung zu unterscheiden - gleitender 7-Tage-Schnitt "
    "glaettet Session-zu-Session-Rauschen."
)

DIVERGENCE_THRESHOLD = 1.5
DIVERGENCE_SESSIONS = 5


def rolling_average(entries: list[ManualEntry], field: str, window_days: int = 7) -> list[dict]:
    """Zeitfensterbasierter (nicht sessionbasierter) gleitender Durchschnitt fuer
    rpe_legs/rpe_cardio - ein Punkt pro Eintrag, 'rolling' = Mittel der letzten
    window_days Tage bis zu diesem Eintrag."""
    sorted_entries = sorted(entries, key=lambda e: e.date)
    points = []
    for e in sorted_entries:
        window = [
            getattr(x, field) for x in sorted_entries
            if e.date - timedelta(days=window_days - 1) <= x.date <= e.date
        ]
        points.append({"date": e.date, "value": getattr(e, field), "rolling": round(statistics.mean(window), 2)})
    return points


def divergence_note(entries: list[ManualEntry]) -> str | None:
    """Ø(rpe_legs - rpe_cardio) ueber die letzten DIVERGENCE_SESSIONS Sessions -
    deutliche Divergenz kann auf muskulaere Ermuedung (Beine >> Kreislauf) oder
    kardiovaskulaere Limitierung (Kreislauf >> Beine) hindeuten. Feste Regel,
    kein generierter Text."""
    recent = sorted(entries, key=lambda e: e.date, reverse=True)[:DIVERGENCE_SESSIONS]
    if len(recent) < DIVERGENCE_SESSIONS:
        return None
    avg_diff = statistics.mean(e.rpe_legs - e.rpe_cardio for e in recent)
    if avg_diff > DIVERGENCE_THRESHOLD:
        return (f"Beine deutlich hoeher als Kreislauf (Ø +{avg_diff:.1f} ueber die letzten "
                f"{DIVERGENCE_SESSIONS} Einheiten) - moeglich muskulaere Ermuedung.")
    if avg_diff < -DIVERGENCE_THRESHOLD:
        return (f"Kreislauf deutlich hoeher als Beine (Ø {avg_diff:.1f} ueber die letzten "
                f"{DIVERGENCE_SESSIONS} Einheiten) - moeglich kardiovaskulaere Limitierung.")
    return None
