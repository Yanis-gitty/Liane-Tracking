import statistics
from datetime import date as date_type
from datetime import timedelta

from tracking.analysis import sleep_need
from tracking.analysis.acwr import calculate_acwr
from tracking.analysis.monotony_strain import calculate_monotony_strain
from tracking.entries.models import ManualEntry
from tracking.garmin.daily_metrics import DailyMetrics
from tracking.garmin.models import Activity

ACHILLES_PAIN_THRESHOLD = 3  # ab diesem Pain-Level (1-5) wird die Achillessehne explizit rot markiert

SCORE_CATEGORIES = [
    (80, 101, "Sehr gut", "#0ca30c"),
    (60, 80, "Gut", "#5ab30c"),
    (40, 60, "Mittel", "#fab219"),
    (20, 40, "Niedrig", "#ec835a"),
    (0, 20, "Sehr niedrig", "#d03b3b"),
]


def _category_for_score(score: float) -> tuple[str, str]:
    for low, high, label, color in SCORE_CATEGORIES:
        if low <= score < high:
            return label, color
    return SCORE_CATEGORIES[-1][2], SCORE_CATEGORIES[-1][3]


def calculate_readiness(entries: list[ManualEntry], as_of: date_type | None = None) -> dict:
    if not entries:
        return {"light": "keine Daten", "reasons": []}

    as_of = as_of or max(e.date for e in entries)
    reasons: list[str] = []

    recent = [e for e in entries if as_of - timedelta(days=3) <= e.date <= as_of]
    baseline = [e for e in entries if as_of - timedelta(days=28) <= e.date <= as_of]

    # Verletzungsstatus (dominiert die Ampel) - Achillessehne explizit im Blick
    achilles_hits = [
        i for e in recent for i in e.injuries
        if i.is_achilles and i.pain_level >= ACHILLES_PAIN_THRESHOLD
    ]
    if achilles_hits:
        reasons.append(
            f"Achillessehne: Schmerzlevel {max(i.pain_level for i in achilles_hits)}/5 "
            f"in den letzten 3 Tagen - hat Prioritaet vor allen anderen Markern."
        )
        return {"light": "rot", "reasons": reasons, "as_of": as_of}

    other_injuries = [i for e in recent for i in e.injuries if not i.is_achilles and i.pain_level >= ACHILLES_PAIN_THRESHOLD]
    if other_injuries:
        reasons.append(f"Schmerzen ({other_injuries[0].body_part}): {other_injuries[0].pain_level}/5")

    # Ruhepuls-Trend
    recent_rhr = [e.resting_hr for e in recent if e.resting_hr is not None]
    baseline_rhr = [e.resting_hr for e in baseline if e.resting_hr is not None]
    if recent_rhr and baseline_rhr:
        delta = statistics.mean(recent_rhr) - statistics.mean(baseline_rhr)
        if delta > 5:
            reasons.append(f"Ruhepuls +{delta:.1f} bpm ueber 28-Tage-Baseline")

    # RPE-Trend
    recent_rpe = [e.session_rpe for e in recent]
    baseline_rpe = [e.session_rpe for e in baseline]
    if recent_rpe and baseline_rpe and len(baseline_rpe) >= 3:
        delta_rpe = statistics.mean(recent_rpe) - statistics.mean(baseline_rpe)
        if delta_rpe > 1.5:
            reasons.append(f"RPE-Trend +{delta_rpe:.1f} ueber 28-Tage-Schnitt")

    # Schlaf
    recent_sleep_hours = [e.sleep_hours for e in recent if e.sleep_hours is not None]
    recent_sleep_quality = [e.sleep_quality for e in recent if e.sleep_quality is not None]
    if recent_sleep_hours and statistics.mean(recent_sleep_hours) < 6:
        reasons.append(f"Schlaf im Schnitt nur {statistics.mean(recent_sleep_hours):.1f}h (letzte 3 Tage)")
    if recent_sleep_quality and statistics.mean(recent_sleep_quality) < 2.5:
        reasons.append("Schlafqualitaet niedrig (letzte 3 Tage)")

    # Stress
    recent_stress = [e.stress_level for e in recent if e.stress_level is not None]
    if recent_stress and statistics.mean(recent_stress) >= 7:
        reasons.append(f"Stresslevel hoch ({statistics.mean(recent_stress):.1f}/10, letzte 3 Tage)")

    flag_count = len(reasons)
    if flag_count == 0:
        light = "gruen"
    elif flag_count <= 2:
        light = "gelb"
    else:
        light = "rot"

    return {
        "light": light,
        "reasons": reasons,
        "as_of": as_of,
        "reference": "Kombinierte Ampel aus Ruhepuls-Trend, RPE-Trend, Schlaf, Stress, "
                     "Verletzungsstatus - orientiert an ECSS/ACSM-Overreaching-Konsensusmarkern",
    }


def calculate_readiness_score(
    entries: list[ManualEntry],
    activities: list[Activity] | None = None,
    daily_metrics: list[DailyMetrics] | None = None,
    as_of: date_type | None = None,
) -> dict:
    """Punktbasierte 0-100-Zusammenfassung derselben Signale wie calculate_readiness()
    (plus ACWR/Monotony aus acwr.py/monotony_strain.py und optional HRV-Trend aus Garmin-
    Aktivitaeten) - keine neue Bewertungslogik, nur dieselben bereits vorhandenen Deltas/
    Zonen/Flags als kontinuierlicher Punktabzug statt binaerer Schwellenwert-Flag. Jeder
    Abzug ist im 'breakdown' auf seinen Ausloeser rueckfuehrbar.
    """
    if not entries:
        return {"score": None, "category": "keine Daten", "color": "#898781", "breakdown": []}

    activities = activities or []
    daily_metrics = daily_metrics or []
    as_of = as_of or max(e.date for e in entries)
    recent = [e for e in entries if as_of - timedelta(days=3) <= e.date <= as_of]
    baseline = [e for e in entries if as_of - timedelta(days=28) <= e.date <= as_of]
    daily_metrics_by_date = {m.date: m for m in daily_metrics}

    achilles_hits = [
        i for e in recent for i in e.injuries
        if i.is_achilles and i.pain_level >= ACHILLES_PAIN_THRESHOLD
    ]
    if achilles_hits:
        pain = max(i.pain_level for i in achilles_hits)
        score = {3: 19, 4: 10, 5: 2}.get(pain, 2)
        category, color = _category_for_score(score)
        return {
            "score": score,
            "category": category,
            "color": color,
            "as_of": as_of,
            "breakdown": [{
                "factor": "Achillessehne",
                "detail": f"Schmerzlevel {pain}/5 in den letzten 3 Tagen - hat Prioritaet "
                          "vor allen anderen Markern, alle anderen Faktoren werden ignoriert.",
                "points": score - 100,
            }],
            "reference": "Achillessehnen-Schmerz dominiert den Score (Short-Circuit, wie in "
                         "der Ampel-Logik) - siehe calculate_readiness().",
        }

    breakdown: list[dict] = []

    other_injuries = [
        i for e in recent for i in e.injuries
        if not i.is_achilles and i.pain_level >= ACHILLES_PAIN_THRESHOLD
    ]
    if other_injuries:
        pain = max(i.pain_level for i in other_injuries)
        points = min(25, pain * 5)
        breakdown.append({
            "factor": "Verletzung",
            "detail": f"Schmerzen ({other_injuries[0].body_part}): {pain}/5",
            "points": -points,
        })

    acwr_result = calculate_acwr(entries, as_of)
    acwr_zone_points = {
        "unter Sweet-Spot (evtl. Trainingsreiz zu gering)": 5,
        "Sweet-Spot (0.8-1.3)": 0,
        "erhoehtes Risiko (1.3-1.5)": 12,
        "hohes Risiko (>1.5)": 22,
    }
    if acwr_result.get("zone") in acwr_zone_points:
        points = acwr_zone_points[acwr_result["zone"]]
        if points:
            breakdown.append({
                "factor": "ACWR",
                "detail": f"ACWR {acwr_result['acwr']} - {acwr_result['zone']}",
                "points": -points,
            })

    monotony_result = calculate_monotony_strain(entries, as_of)
    if monotony_result.get("monotony") is not None and monotony_result["monotony"] > 2.0:
        breakdown.append({
            "factor": "Monotony",
            "detail": f"Monotony {monotony_result['monotony']} (>2.0) - Belastung variieren",
            "points": -10,
        })

    # Ruhepuls: taeglicher Sync-Wert hat Vorrang (auch an trainingsfreien Tagen
    # vorhanden), manuelles Feld je Eintrag als Fallback fuer Tage ohne Sync.
    entries_rhr_by_date: dict[date_type, int] = {}
    for e in entries:
        if e.resting_hr is not None and e.date not in entries_rhr_by_date:
            entries_rhr_by_date[e.date] = e.resting_hr

    def _rhr_for_day(d: date_type) -> int | None:
        dm = daily_metrics_by_date.get(d)
        if dm and dm.resting_hr is not None:
            return dm.resting_hr
        return entries_rhr_by_date.get(d)

    recent_dates = [as_of - timedelta(days=d) for d in range(3, -1, -1)]
    baseline_dates = [as_of - timedelta(days=d) for d in range(28, -1, -1)]
    recent_rhr = [v for v in (_rhr_for_day(d) for d in recent_dates) if v is not None]
    baseline_rhr = [v for v in (_rhr_for_day(d) for d in baseline_dates) if v is not None]
    if recent_rhr and baseline_rhr:
        delta = statistics.mean(recent_rhr) - statistics.mean(baseline_rhr)
        points = min(15, max(0, (delta - 2) * 2))
        if points:
            breakdown.append({
                "factor": "Ruhepuls-Trend",
                "detail": f"Ruhepuls +{delta:.1f} bpm ueber 28-Tage-Baseline "
                          f"({'Sync' if daily_metrics_by_date else 'manuell'})",
                "points": -round(points, 1),
            })

    recent_hrv = [
        a.avg_hrv_ms for a in activities
        if a.avg_hrv_ms is not None and as_of - timedelta(days=3) <= a.start_time.date() <= as_of
    ]
    baseline_hrv = [
        a.avg_hrv_ms for a in activities
        if a.avg_hrv_ms is not None and as_of - timedelta(days=28) <= a.start_time.date() <= as_of
    ]
    if recent_hrv and baseline_hrv:
        delta_hrv = statistics.mean(baseline_hrv) - statistics.mean(recent_hrv)
        points = min(15, max(0, (delta_hrv - 2) * 1.5))
        if points:
            breakdown.append({
                "factor": "HRV-Trend",
                "detail": f"HRV -{delta_hrv:.1f}ms unter 28-Tage-Baseline",
                "points": -round(points, 1),
            })

    recent_rpe = [e.session_rpe for e in recent]
    baseline_rpe = [e.session_rpe for e in baseline]
    if recent_rpe and baseline_rpe and len(baseline_rpe) >= 3:
        delta_rpe = statistics.mean(recent_rpe) - statistics.mean(baseline_rpe)
        points = min(15, max(0, (delta_rpe - 0.5) * 6))
        if points:
            breakdown.append({
                "factor": "RPE-Trend",
                "detail": f"RPE-Trend +{delta_rpe:.1f} ueber 28-Tage-Schnitt",
                "points": -round(points, 1),
            })

    # Schlaf: automatischer Sync-basierter Sleep Performance Score hat Vorrang
    # (siehe analysis/sleep_need.py), Fallback auf die beiden manuellen Felder
    # (Schlafdauer/-qualitaet) fuer Tage/Nutzer ohne Schlaf-Sync.
    dm_recent = [m for m in daily_metrics if m.total_sleep_s is not None and as_of - timedelta(days=3) <= m.date <= as_of]
    if dm_recent:
        needs = sleep_need.compute_daily_needs(entries, daily_metrics, as_of)
        perf_values = [
            pct for m in dm_recent
            if (pct := sleep_need.sleep_performance_pct(m.total_sleep_s, needs.get(m.date, {}).get("need_s"))) is not None
        ]
        if perf_values:
            avg_perf = statistics.mean(perf_values)
            points = min(27, max(0, (90 - avg_perf) * 0.5))
            if points:
                breakdown.append({
                    "factor": "Sleep Performance",
                    "detail": f"Sleep Performance {avg_perf:.0f}% (Sync, letzte 3 Naechte) - "
                              f"{sleep_need.performance_category(avg_perf)}",
                    "points": -round(points, 1),
                })
    else:
        recent_sleep_hours = [e.sleep_hours for e in recent if e.sleep_hours is not None]
        if recent_sleep_hours:
            mean_hours = statistics.mean(recent_sleep_hours)
            points = min(15, max(0, (7 - mean_hours) * 4))
            if points:
                breakdown.append({
                    "factor": "Schlafdauer",
                    "detail": f"Schlaf im Schnitt nur {mean_hours:.1f}h (letzte 3 Tage, manuell - "
                              "kein Sync fuer diesen Zeitraum)",
                    "points": -round(points, 1),
                })

        recent_sleep_quality = [e.sleep_quality for e in recent if e.sleep_quality is not None]
        if recent_sleep_quality:
            mean_quality = statistics.mean(recent_sleep_quality)
            points = min(12, max(0, (3 - mean_quality) * 6))
            if points:
                breakdown.append({
                    "factor": "Schlafqualitaet",
                    "detail": f"Schlafqualitaet niedrig ({mean_quality:.1f}/5, letzte 3 Tage, manuell - "
                              "kein Sync fuer diesen Zeitraum)",
                    "points": -round(points, 1),
                })

    recent_stress = [e.stress_level for e in recent if e.stress_level is not None]
    if recent_stress:
        mean_stress = statistics.mean(recent_stress)
        points = min(15, max(0, (mean_stress - 5) * 3))
        if points:
            breakdown.append({
                "factor": "Stresslevel",
                "detail": f"Stresslevel hoch ({mean_stress:.1f}/10, letzte 3 Tage)",
                "points": -round(points, 1),
            })

    score = max(0, min(100, 100 - sum(-b["points"] for b in breakdown)))
    category, color = _category_for_score(score)

    return {
        "score": round(score, 1),
        "category": category,
        "color": color,
        "as_of": as_of,
        "breakdown": breakdown,
        "acwr": acwr_result,
        "monotony": monotony_result,
        "reference": "Punktbasierte Zusammenfassung von ACWR (Gabbett 2016), Monotony/Strain "
                     "(Foster 1998), Ruhepuls-/RPE-/HRV-Trend, Sleep Performance "
                     f"({sleep_need.REFERENCE}), Stress und Verletzungsstatus - orientiert an "
                     "ECSS/ACSM-Overreaching-Konsensusmarkern; kein Ersatz fuer aerztliche/"
                     "physiotherapeutische Einschaetzung.",
    }
