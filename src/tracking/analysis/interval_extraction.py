from tracking.entries.models import RepInterval
from tracking.garmin.models import Activity

REFERENCE = (
    "Automatische Work/Rest-Klassifizierung ueber die groesste proportionale Pace-Luecke "
    "zwischen aufeinanderfolgenden Laps (Garmins Rohdaten haben kein explizites Lap-Typ-"
    "Flag - live verifiziert). Manuell korrigierbar, da Auto-Lap statt Rundenknopf-Druck "
    "die Grenzen verschieben kann."
)

MIN_GAP_RATIO = 1.3  # Mindestverhaeltnis schnell/langsam, um ueberhaupt eine Interval-Struktur anzunehmen


def extract_reps(activity: Activity) -> list[RepInterval]:
    """Klassifiziert die Laps einer Aktivitaet in Arbeitsintervalle vs. Pausen. Findet die
    groesste Luecke in den sortierten Lap-Geschwindigkeiten und nutzt sie als Trennwert -
    robuster als ein fixer Pace-Schwellenwert, weil "schnell" und "langsam" je nach Tag und
    Athlet stark variieren. Liefert eine leere Liste, wenn keine klare Zweiteilung erkennbar
    ist (z.B. bei einem gleichmaessigen Dauerlauf ohne Intervallstruktur).
    """
    laps = activity.laps
    if len(laps) < 2:
        return []

    speeds = [(lap.distance_m / lap.duration_s) if lap.duration_s else 0.0 for lap in laps]
    sorted_speeds = sorted(s for s in speeds if s > 0)
    if len(sorted_speeds) < 2:
        return []

    best_gap_ratio, split_speed = 1.0, None
    for lo, hi in zip(sorted_speeds, sorted_speeds[1:]):
        if lo <= 0:
            continue
        ratio = hi / lo
        if ratio > best_gap_ratio:
            best_gap_ratio, split_speed = ratio, (lo + hi) / 2

    if split_speed is None or best_gap_ratio < MIN_GAP_RATIO:
        return []

    reps = []
    for i, (lap, speed) in enumerate(zip(laps, speeds)):
        pace = (lap.duration_s / (lap.distance_m / 1000)) if lap.distance_m else None
        reps.append(RepInterval(
            index=i,
            distance_m=lap.distance_m,
            duration_s=lap.duration_s,
            avg_pace_s_per_km=pace,
            avg_hr=lap.avg_hr,
            max_hr=lap.max_hr,
            is_work=speed >= split_speed,
        ))
    return reps


def validate_rep_distances(reps: list[RepInterval], target_distance_m: int, tolerance: float = 0.15) -> list[str]:
    """Warnungen fuer Arbeitsintervalle, deren GPS-Distanz deutlich von der gewaehlten
    Zieldistanz abweicht (z.B. Rundenknopf zu frueh/spaet gedrueckt)."""
    warnings = []
    for rep in reps:
        if not rep.is_work or not target_distance_m:
            continue
        deviation = abs(rep.distance_m - target_distance_m) / target_distance_m
        if deviation > tolerance:
            warnings.append(
                f"Rep {rep.index + 1}: {rep.distance_m:.0f}m erfasst, {deviation*100:.0f}% "
                f"Abweichung von der Zieldistanz {target_distance_m}m"
            )
    return warnings
