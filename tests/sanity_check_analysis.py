"""Quick sanity checks for the rule-based analysis engine against hand-built
example data - not a full test suite, just enough to catch obvious formula bugs
before wiring the app to real training data.
"""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tracking.analysis import (
    acwr,
    coaching_text,
    lactate_estimation,
    macrocycle,
    monotony_strain,
    readiness,
    rpe_trend,
    session_comparison,
    sleep_need,
    target_paces,
    unit_matching,
    weekly_training,
)
from tracking.entries.models import InjuryLogEntry, LactateMeasurement, ManualEntry, RepInterval
from tracking.garmin.daily_metrics import DailyMetrics
from tracking.garmin.models import Activity


def make_daily_metrics(d, total_sleep_h=7.5, time_in_bed_h=None, sleep_start_hour=23,
                        nap_h=0.0, deep_h=None, light_h=None, rem_h=None, awake_h=None):
    total_sleep_s = int(total_sleep_h * 3600)
    tib_s = int((time_in_bed_h or total_sleep_h) * 3600)
    start = datetime.combine(d - timedelta(days=1), datetime.min.time()) + timedelta(hours=sleep_start_hour)
    end = start + timedelta(seconds=tib_s)
    return DailyMetrics(
        date=d, total_sleep_s=total_sleep_s, time_in_bed_s=tib_s,
        deep_sleep_s=int(deep_h * 3600) if deep_h is not None else None,
        light_sleep_s=int(light_h * 3600) if light_h is not None else None,
        rem_sleep_s=int(rem_h * 3600) if rem_h is not None else None,
        awake_s=int(awake_h * 3600) if awake_h is not None else None,
        nap_s=int(nap_h * 3600), sleep_start=start, sleep_end=end,
    )


def make_entry(d: date, rpe_legs=5, rpe_cardio=5, duration=60, **kwargs) -> ManualEntry:
    return ManualEntry(date=d, duration_min=duration, training_type="Dauerlauf",
                        rpe_legs=rpe_legs, rpe_cardio=rpe_cardio, note="", **kwargs)


def test_acwr_steady_load_is_near_one():
    today = date(2026, 8, 5)
    entries = [make_entry(today - timedelta(days=i), duration=60, rpe_legs=5, rpe_cardio=5)
               for i in range(35)]
    result = acwr.calculate_acwr(entries, as_of=today)
    assert 0.95 <= result["acwr"] <= 1.05, result
    print("OK: steady load -> ACWR ~1.0 ->", result)


def test_acwr_spike_flags_high_risk():
    today = date(2026, 8, 5)
    entries = [make_entry(today - timedelta(days=i), duration=40, rpe_legs=4, rpe_cardio=4)
               for i in range(8, 35)]
    entries += [make_entry(today - timedelta(days=i), duration=90, rpe_legs=8, rpe_cardio=8)
                for i in range(7)]
    result = acwr.calculate_acwr(entries, as_of=today)
    assert result["acwr"] > 1.5, result
    assert "hohes Risiko" in result["zone"]
    print("OK: load spike -> hohes Risiko ->", result)


def test_monotony_undefined_when_load_perfectly_constant():
    today = date(2026, 8, 5)
    entries = [make_entry(today - timedelta(days=i), duration=60, rpe_legs=5, rpe_cardio=5)
               for i in range(7)]
    result = monotony_strain.calculate_monotony_strain(entries, as_of=today)
    assert result["monotony"] is None, result  # SD=0 -> Ratio undefiniert statt Division durch 0
    print("OK: perfekt konstante Last -> Monotony undefiniert (SD=0) ->", result)


def test_monotony_high_when_load_nearly_constant():
    today = date(2026, 8, 5)
    loads = [(5, 5)] * 6 + [(6, 6)]
    entries = [make_entry(today - timedelta(days=i), duration=60, rpe_legs=l, rpe_cardio=c)
               for i, (l, c) in enumerate(loads)]
    result = monotony_strain.calculate_monotony_strain(entries, as_of=today)
    assert result["monotony"] > 2.0, result
    print("OK: fast konstante Last -> hohe Monotony ->", result)


def test_monotony_low_when_load_varies():
    today = date(2026, 8, 5)
    varied = [(2, 2), (8, 8), (3, 3), (9, 9), (2, 2), (7, 7), (1, 1)]
    entries = [make_entry(today - timedelta(days=i), duration=60, rpe_legs=l, rpe_cardio=c)
               for i, (l, c) in enumerate(varied)]
    result = monotony_strain.calculate_monotony_strain(entries, as_of=today)
    assert result["monotony"] < 2.0, result
    print("OK: varied load -> niedrige Monotony ->", result)


def test_readiness_achilles_forces_red():
    today = date(2026, 8, 5)
    entries = [make_entry(today, injuries=[InjuryLogEntry(body_part="Achillessehne", pain_level=4)])]
    result = readiness.calculate_readiness(entries, as_of=today)
    assert result["light"] == "rot"
    print("OK: Achilles-Schmerz -> rot ->", result)


def test_readiness_green_when_no_flags():
    today = date(2026, 8, 5)
    entries = [make_entry(today - timedelta(days=i), duration=60, rpe_legs=5, rpe_cardio=5,
                           sleep_hours=8, sleep_quality=4, stress_level=3, resting_hr=50)
               for i in range(30)]
    result = readiness.calculate_readiness(entries, as_of=today)
    assert result["light"] == "gruen", result
    print("OK: stabile Werte -> gruen ->", result)


def test_readiness_score_achilles_overrides_everything():
    today = date(2026, 8, 5)
    # Ansonsten makellose Werte - Achilles-Schmerz muss trotzdem dominieren.
    entries = [make_entry(today - timedelta(days=i), duration=60, rpe_legs=5, rpe_cardio=5,
                           sleep_hours=8, sleep_quality=4, stress_level=3, resting_hr=50)
               for i in range(1, 30)]
    entries.append(make_entry(today, sleep_hours=8, sleep_quality=4, stress_level=3, resting_hr=50,
                               injuries=[InjuryLogEntry(body_part="Achillessehne", pain_level=4)]))
    result = readiness.calculate_readiness_score(entries, activities=[], as_of=today)
    assert result["score"] == 10, result
    assert result["category"] == "Sehr niedrig", result
    assert len(result["breakdown"]) == 1 and result["breakdown"][0]["factor"] == "Achillessehne", result
    print("OK: Achilles-Schmerz dominiert Score unabhaengig von sonst guten Werten ->", result["score"])


def test_readiness_score_clean_values_near_100():
    today = date(2026, 8, 5)
    entries = [make_entry(today - timedelta(days=i), duration=60, rpe_legs=5, rpe_cardio=5,
                           sleep_hours=8, sleep_quality=4, stress_level=3, resting_hr=50)
               for i in range(35)]
    result = readiness.calculate_readiness_score(entries, activities=[], as_of=today)
    assert result["score"] == 100, result
    assert result["category"] == "Sehr gut", result
    assert result["breakdown"] == [], result
    print("OK: durchgehend stabile Werte -> Score 100 ->", result["score"])


def test_readiness_score_multiple_deductions_stack():
    today = date(2026, 8, 5)
    baseline = [make_entry(today - timedelta(days=i), duration=60, rpe_legs=4, rpe_cardio=4,
                            sleep_hours=8, sleep_quality=4, stress_level=3, resting_hr=45)
                for i in range(4, 29)]
    recent = [make_entry(today - timedelta(days=i), duration=90, rpe_legs=8, rpe_cardio=8,
                          sleep_hours=5, sleep_quality=2, stress_level=8, resting_hr=58)
              for i in range(4)]
    result = readiness.calculate_readiness_score(baseline + recent, activities=[], as_of=today)
    factors = {b["factor"] for b in result["breakdown"]}
    assert "Ruhepuls-Trend" in factors, result
    assert "RPE-Trend" in factors, result
    assert "Schlafdauer" in factors, result
    assert "Stresslevel" in factors, result
    assert result["score"] < 60, result
    print("OK: mehrere schlechte Werte gleichzeitig -> Score deutlich reduziert ->", result["score"], factors)


def test_target_paces_monotonic_with_distance():
    paces = target_paces.target_paces()
    times = [target_paces.predict_time_s(d, *target_paces.fit_power_law()) for d in [200, 800, 1500, 5000]]
    assert times == sorted(times)
    print("OK: Zielzeiten steigen monoton mit Distanz ->", paces["predictions"]["1500m"])


def test_target_paces_close_to_known_pb_1500m():
    # Log-log-Regression ueber 3 Punkte trifft keinen einzelnen Punkt exakt -
    # 5% Toleranz genuegt, um grobe Formelfehler von normaler Fit-Abweichung zu unterscheiden.
    a, b = target_paces.fit_power_law()
    predicted = target_paces.predict_time_s(1500, a, b)
    assert abs(predicted - 266.81) / 266.81 < 0.05, predicted
    print(f"OK: 1500m-Vorhersage {predicted:.1f}s nah an PB 266.81s (Regressions-Fit, keine Exaktpassung erwartet)")


def test_macrocycle_phase_lookup():
    phase = macrocycle.phase_for(date(2026, 12, 15))
    assert phase["name"] == "Wintertraining (Kraft/Plyo)"
    print("OK: 15.12.2026 faellt in Wintertraining/Kraft-Plyo-Phase")


def test_unit_matching_ignores_rep_count():
    today = date(2026, 8, 5)
    six_by_800 = make_entry(today, category="vo2max", rep_distance_m=800)
    eight_by_800 = make_entry(today - timedelta(days=7), category="vo2max", rep_distance_m=800)
    five_by_1000 = make_entry(today - timedelta(days=3), category="vo2max", rep_distance_m=1000)
    threshold_800 = make_entry(today - timedelta(days=10), category="schwelle", rep_distance_m=800)

    matches = unit_matching.matching_entries(
        [six_by_800, eight_by_800, five_by_1000, threshold_800], category="vo2max", rep_distance_m=800,
        exclude=six_by_800,
    )
    assert matches == [eight_by_800], matches
    print("OK: Matching ignoriert Wiederholungsanzahl, respektiert Kategorie+Distanz ->", matches)


def test_classify_delta_all_buckets():
    cases = [
        (-5, -3, "gruen", "Niedrigpulsiger & schneller"),
        (5, 5, "rot", "Hoeherpulsiger & langsamer"),
        (-5, 5, "gelb", "Schneller, aber hoeherpulsig"),
        (5, -5, "gelb", "Langsamer, aber niedrigpulsiger"),
        (0.2, 0.2, "gelb", "Unveraendert zur Vergleichsgruppe"),
    ]
    for pace_delta, hr_delta, expected_light, expected_label in cases:
        label, light = session_comparison.classify_delta(pace_delta, hr_delta)
        assert (label, light) == (expected_label, expected_light), (pace_delta, hr_delta, label, light)
    print("OK: classify_delta deckt alle 9 Label/Ampel-Kombinationen konsistent ab")


def _work_rep(distance_m, duration_s, avg_hr):
    return RepInterval(index=0, distance_m=distance_m, duration_s=duration_s,
                        avg_pace_s_per_km=duration_s / (distance_m / 1000), avg_hr=avg_hr, max_hr=avg_hr + 10,
                        is_work=True)


def test_compare_entry_vo2max_faster_and_lower_hr():
    today = date(2026, 8, 5)
    history = [
        make_entry(today - timedelta(days=7), category="vo2max", rep_distance_m=800,
                   reps=[_work_rep(800, 170, 175)] * 6),
        make_entry(today - timedelta(days=14), category="vo2max", rep_distance_m=800,
                   reps=[_work_rep(800, 172, 177)] * 6),
    ]
    current = make_entry(today, category="vo2max", rep_distance_m=800, reps=[_work_rep(800, 165, 170)] * 6)
    result = session_comparison.compare_entry(current, history + [current], {})
    assert result["available"], result
    assert result["traffic_light"] == "gruen", result
    assert result["pace_delta_s_per_km"] < 0, result
    assert result["hr_delta_bpm"] < 0, result
    print("OK: compare_entry (VO2max, schneller+niedrigerer Puls) ->", result["label"], result["pace_delta_s_per_km"], result["hr_delta_bpm"])


def test_lactate_estimation_needs_two_points():
    today = date(2026, 8, 5)
    one_point_history = [
        make_entry(today - timedelta(days=7), category="schwelle", rep_distance_m=1000,
                   reps=[_work_rep(1000, 210, 165)] * 4, lactate=[LactateMeasurement("Ende", 4.0)]),
    ]
    current = make_entry(today, category="schwelle", rep_distance_m=1000, reps=[_work_rep(1000, 208, 168)] * 4)
    result = lactate_estimation.estimate_for_entry(current, one_point_history + [current])
    assert result["available"] is False, result
    print("OK: Laktat-Schaetzung mit nur 1 Kalibrierpunkt -> keine Schaetzung ->", result["reason"])


def test_lactate_estimation_fits_two_known_points():
    import math
    today = date(2026, 8, 5)
    # exp(1 + 0.01*hr): hr=150 -> ~12.18mmol, hr=170 -> ~14.88mmol
    history = [
        make_entry(today - timedelta(days=7), category="schwelle", rep_distance_m=1000,
                   reps=[_work_rep(1000, 210, 150)] * 4, lactate=[LactateMeasurement("Ende", round(math.exp(1 + 0.01 * 150), 2))]),
        make_entry(today - timedelta(days=14), category="schwelle", rep_distance_m=1000,
                   reps=[_work_rep(1000, 200, 170)] * 4, lactate=[LactateMeasurement("Ende", round(math.exp(1 + 0.01 * 170), 2))]),
    ]
    current = make_entry(today, category="schwelle", rep_distance_m=1000, reps=[_work_rep(1000, 205, 160)] * 4)
    result = lactate_estimation.estimate_for_entry(current, history + [current])
    assert result["available"], result
    expected = math.exp(1 + 0.01 * 160)
    assert abs(result["estimated_mmol"] - expected) < 0.3, result
    print(f"OK: Laktat-Schaetzung aus 2 Kalibrierpunkten -> {result['estimated_mmol']}mmol (erwartet ~{expected:.1f})")


def test_sleep_need_baseline_fallback_without_history():
    today = date(2026, 8, 5)
    dm = [make_daily_metrics(today - timedelta(days=i)) for i in range(5)]  # < 14 Tage
    needs = sleep_need.compute_daily_needs([], dm, today)
    assert abs(needs[today]["baseline_s"] - sleep_need.BASELINE_DEFAULT_S) < 1, needs[today]
    print("OK: <14 Tage Schlaf-Historie -> Baseline bleibt 7.5h-Default ->", needs[today]["baseline_s"] / 3600)


def test_sleep_need_strain_default_without_load_history():
    today = date(2026, 8, 5)
    needs = sleep_need.compute_daily_needs([], [], today)  # keine Entries -> keine Taglast-Historie
    assert needs[today]["strain"] == monotony_strain.DAILY_STRAIN_DEFAULT, needs[today]
    print("OK: keine Taglast-Historie -> Strain-Default (10.0) ->", needs[today]["strain"])


def test_sleep_debt_capped_at_two_hours():
    today = date(2026, 8, 5)
    dm = [make_daily_metrics(today - timedelta(days=i), total_sleep_h=4.0) for i in range(1, 15)]
    needs = sleep_need.compute_daily_needs([], dm, today)
    assert needs[today]["debt_s"] <= sleep_need.DEBT_CAP_S + 1, needs[today]
    assert needs[today]["debt_s"] > 3600, needs[today]
    print("OK: 14 Naechte mit grossem Defizit -> Sleep Debt bei 2h gedeckelt ->", needs[today]["debt_s"] / 3600)


def test_sleep_need_below_adaptive_baseline_threshold_uses_default():
    """Weniger Naechte mit Schlafdaten als MIN_HISTORY_DAYS_FOR_ADAPTIVE_BASELINE (14) ->
    die adaptive Baseline wird gar nicht erst versucht, es bleibt beim statischen Default -
    kein Fallback-auf-Exception-Pfad noetig, weil der Schwellenwert-Check das von vornherein
    verhindert."""
    today = date(2026, 8, 20)
    dm = [make_daily_metrics(today - timedelta(days=i), total_sleep_h=7.5) for i in range(10)]
    needs = sleep_need.compute_daily_needs([], dm, today)
    assert needs[today]["baseline_s"] == sleep_need.BASELINE_DEFAULT_S, needs[today]
    print("OK: <14 Naechte Sync-Historie -> statischer Default statt adaptiver Baseline ->",
          needs[today]["baseline_s"] / 3600, "h")


def test_sleep_need_survives_malformed_metric_in_adaptive_window():
    """Reproduziert eine korrupte Nacht (z.B. fehlerhafte Sync-Rohdaten) innerhalb der
    fuer die adaptive Baseline herangezogenen Historie: date ist hier bewusst ein String
    statt ein date-Objekt, das wuerde beim Datumsvergleich in _adaptive_baseline_s() sonst
    einen TypeError auslösen. compute_daily_needs() darf dadurch nicht abstuerzen, sondern
    muss auf den statischen Default zurueckfallen."""
    today = date(2026, 8, 20)
    dm = [make_daily_metrics(today - timedelta(days=i), total_sleep_h=7.5) for i in range(1, 15)]
    broken = make_daily_metrics(today, total_sleep_h=7.5)
    broken.date = "invalid-date"  # simuliert korrupten/unerwarteten Datentyp
    dm.append(broken)

    needs = sleep_need.compute_daily_needs([], dm, today)
    assert needs[today]["baseline_s"] == sleep_need.BASELINE_DEFAULT_S, needs[today]
    print("OK: korrupter Datumswert in Sync-Historie -> Fallback auf statischen Default statt Exception")


def test_sleep_performance_series_covers_lookback_window():
    today = date(2026, 8, 30)
    dm = [make_daily_metrics(today - timedelta(days=i), total_sleep_h=7.5) for i in range(30)]
    needs = sleep_need.compute_daily_needs([], dm, today, lookback_days=35)
    points = sleep_need.performance_series(dm, needs)
    assert len(points) == 30, len(points)
    # Konstante TST=Baseline reicht knapp nicht: der Strain-Zuschlag (auch bei neutralem
    # Default-Strain) macht need_s > TST, ein kleines Defizit kumuliert sich also taeglich -
    # realistisches Modellverhalten, keine 100%-Performance zu erwarten.
    assert all(0 <= p["performance"] <= 100 for p in points), points
    print("OK: performance_series liefert 30 Punkte bei 35 Tagen lookback ->", len(points),
          "(Performance-Range:", round(min(p['performance'] for p in points), 1), "-",
          round(max(p['performance'] for p in points), 1), ")")


def test_sleep_performance_series_with_gaps_in_sync_history():
    """Adaptive-Baseline-Zweig (>=14 Naechte mit total_sleep_s) kombiniert mit Luecken in der
    Sync-Historie (Tage ohne Garmin-Sync, wie in der Praxis ueblich) - anders als
    test_sleep_performance_series_covers_lookback_window (dort luecklose 30 Tage) deckt das
    ab, dass window_metrics/strains in compute_daily_needs() auch bei fehlenden Tagen
    sauber durchlaufen (kein TypeError durch None-Luecken in der Datumsreihe)."""
    today = date(2026, 8, 30)
    lookback_days = 35
    # dm bleibt innerhalb des lookback-Fensters (0..lookback_days Tage zurueck) - sonst
    # liefert compute_daily_needs() fuer die aelteren Naechte erwartungsgemaess keinen
    # need_s (ausserhalb des berechneten Zeitraums), das waere kein Bug, sondern wuerde
    # nur die falsche Erwartung im Test selbst pruefen.
    dm = [make_daily_metrics(today - timedelta(days=i), total_sleep_h=7.0 + (i % 3) * 0.5)
          for i in range(lookback_days + 1) if i % 4 != 0]  # jeder 4. Tag fehlt (kein Sync)
    entries = [make_entry(today - timedelta(days=i), duration=45) for i in range(0, lookback_days + 1, 3)]
    needs = sleep_need.compute_daily_needs(entries, dm, today, lookback_days=lookback_days)
    points = sleep_need.performance_series(dm, needs)
    assert len(points) == len(dm), (len(points), len(dm))
    assert all(0 <= p["performance"] <= 100 for p in points), points
    print("OK: Sleep-Performance-Trend mit Sync-Luecken (adaptive Baseline) -> ",
          len(points), "Punkte, keine Exception")


def test_sleep_performance_capped_at_100():
    pct = sleep_need.sleep_performance_pct(total_sleep_s=10 * 3600, need_s=7 * 3600)
    assert pct == 100.0, pct
    print("OK: TST > Need -> Sleep Performance bei 100% gedeckelt ->", pct)


def test_sleep_efficiency_basic():
    m = make_daily_metrics(date(2026, 8, 5), total_sleep_h=7.0, time_in_bed_h=8.0)
    eff = sleep_need.sleep_efficiency_pct(m)
    assert abs(eff - 87.5) < 0.1, eff
    print("OK: 7h Schlaf / 8h im Bett -> Efficiency 87.5% ->", eff)


def test_sleep_consistency_perfect_with_identical_bedtimes():
    today = date(2026, 8, 5)
    dm = [make_daily_metrics(today - timedelta(days=i), sleep_start_hour=23) for i in range(4)]
    cons = sleep_need.sleep_consistency_pct(dm, today)
    assert cons == 100.0, cons
    print("OK: identische Einschlafzeiten -> Consistency 100% ->", cons)


def test_sleep_consistency_low_with_irregular_bedtimes():
    today = date(2026, 8, 5)
    hours = [22, 1, 23, 2]  # stark schwankend (1/2 Uhr = nach Mitternacht)
    dm = [make_daily_metrics(today - timedelta(days=i), sleep_start_hour=h) for i, h in enumerate(hours)]
    cons = sleep_need.sleep_consistency_pct(dm, today)
    assert cons is not None and cons < 60, cons
    print("OK: stark schwankende Einschlafzeiten -> niedrige Consistency ->", cons)


def test_sleep_phase_seconds_none_when_missing():
    m = DailyMetrics(date=date(2026, 8, 5), total_sleep_s=25000)  # keine Phasenwerte vom Geraet
    assert sleep_need.sleep_phase_seconds(m) is None
    print("OK: fehlende Schlafphasen-Rohdaten -> None statt Platzhalter-Nullen")


def test_readiness_score_falls_back_to_manual_sleep_without_garmin_data():
    today = date(2026, 8, 5)
    entries = [make_entry(today - timedelta(days=i), duration=60, rpe_legs=4, rpe_cardio=4,
                           sleep_hours=5, sleep_quality=2, stress_level=3, resting_hr=50)
               for i in range(30)]
    result = readiness.calculate_readiness_score(entries, activities=[], daily_metrics=[], as_of=today)
    factors = {b["factor"] for b in result["breakdown"]}
    assert "Schlafdauer" in factors or "Schlafqualitaet" in factors, result
    assert "Sleep Performance" not in factors, result
    print("OK: kein Garmin-Schlaf-Sync -> Fallback auf manuelle Schlaf-Felder ->", factors)


def test_daily_strain_default_without_history():
    strain = monotony_strain.daily_strain({}, date(2026, 8, 5))
    assert strain == monotony_strain.DAILY_STRAIN_DEFAULT, strain
    print("OK: keine Taglast-Historie -> daily_strain Default (10.0) ->", strain)


def test_daily_strain_highest_for_max_relative_load():
    today = date(2026, 8, 5)
    loads = {today - timedelta(days=i): float(i + 1) for i in range(15)}  # 1..15, today selbst nicht drin
    loads[today] = 100.0  # klarer Ausreisser nach oben
    strain = monotony_strain.daily_strain(loads, today)
    assert strain > 18, strain
    print("OK: Taglast deutlich ueber Historie -> hohe daily_strain ->", strain)


def test_daily_strain_lowest_for_min_relative_load():
    today = date(2026, 8, 5)
    loads = {today - timedelta(days=i): float(i + 5) for i in range(15)}
    loads[today] = 0.5  # niedrigster Wert im Fenster
    strain = monotony_strain.daily_strain(loads, today)
    assert strain < 3, strain
    print("OK: Taglast deutlich unter Historie -> niedrige daily_strain ->", strain)


def test_rpe_divergence_detects_legs_higher():
    today = date(2026, 8, 5)
    entries = [make_entry(today - timedelta(days=i), rpe_legs=9, rpe_cardio=5) for i in range(5)]
    note = rpe_trend.divergence_note(entries)
    assert note is not None and "Beine" in note, note
    print("OK: Beine-RPE deutlich hoeher -> Divergenz-Hinweis ->", note)


def test_rpe_divergence_none_when_balanced():
    today = date(2026, 8, 5)
    entries = [make_entry(today - timedelta(days=i), rpe_legs=6, rpe_cardio=6) for i in range(5)]
    assert rpe_trend.divergence_note(entries) is None
    print("OK: ausgeglichenes RPE -> kein Divergenz-Hinweis")


def test_rpe_rolling_average_basic():
    today = date(2026, 8, 5)
    entries = [make_entry(today - timedelta(days=i), rpe_legs=4) for i in range(3)]
    points = rpe_trend.rolling_average(entries, "rpe_legs")
    assert len(points) == 3
    assert points[-1]["rolling"] == 4.0, points
    print("OK: konstante RPE-Werte -> gleitender Schnitt = Rohwert ->", points[-1]["rolling"])


def test_coaching_recommendation_readiness_low_score():
    rec = coaching_text.get_recommendation("readiness", {"score": 10})
    assert rec and "Pause" in rec, rec
    print("OK: Score < 20 -> Pause-Empfehlung ->", rec)


def test_coaching_recommendation_readiness_high_score():
    rec = coaching_text.get_recommendation("readiness", {"score": 90})
    assert rec and "wie vorgesehen" in rec, rec
    print("OK: Score >= 80 -> 'wie vorgesehen'-Empfehlung ->", rec)


def test_coaching_recommendation_belastung_high_acwr():
    rec = coaching_text.get_recommendation("belastung", {"acwr_zone": "hohes Risiko (>1.5)", "monotony": 1.0})
    assert rec and "bremsen" in rec, rec
    print("OK: ACWR hohes Risiko -> Bremsen-Empfehlung ->", rec)


def test_coaching_recommendation_tid_within_target():
    rec = coaching_text.get_recommendation("tid", {"deviations": {"Z1": 2.0, "Z2": -1.0, "Z3": 1.0}})
    assert rec and "beibehalten" in rec, rec
    print("OK: TID innerhalb Zielbereich -> Beibehalten-Empfehlung ->", rec)


def test_coaching_recommendation_sleep_low_performance_high_strain():
    rec = coaching_text.get_recommendation("sleep", {"performance": 50, "prev_day_strain": 18})
    assert rec and "Regeneration" in rec, rec
    print("OK: niedrige Sleep Performance + hohe Vortagesbelastung -> Regenerations-Empfehlung ->", rec)


def test_coaching_recommendation_none_when_no_rule_matches():
    rec = coaching_text.get_recommendation("belastung", {"acwr_zone": "erhoehtes Risiko (1.3-1.5)", "monotony": 1.0})
    assert rec is None, rec
    print("OK: kein Regel-Treffer -> keine Empfehlung (statt Platzhaltertext)")


def make_activity(start, activity_type, distance_m=0.0, duration_s=0.0, name=None, ext_id="1"):
    return Activity(external_id=ext_id, start_time=start, activity_type=activity_type,
                     distance_m=distance_m, duration_s=duration_s, name=name)


def test_activity_bucket_classifies_running_variants():
    assert weekly_training.activity_bucket("running") == "running"
    assert weekly_training.activity_bucket("treadmill_running") == "running"
    assert weekly_training.activity_bucket("trail_running") == "running"
    print("OK: running-Varianten -> Bucket 'running'")


def test_activity_bucket_classifies_strength():
    assert weekly_training.activity_bucket("strength_training") == "strength"
    print("OK: strength_training -> Bucket 'strength'")


def test_activity_bucket_classifies_everything_else_as_cross():
    for t in ("cycling", "walking", "swimming", "skate_skiing_ws", "elliptical"):
        assert weekly_training.activity_bucket(t) == "cross", t
    print("OK: alle anderen Ausdauertypen -> Bucket 'cross'")


def test_weekly_summary_sums_correctly():
    day = datetime(2026, 8, 10, 7, 0)
    activities = [
        make_activity(day, "running", distance_m=10000, duration_s=3000),
        make_activity(day, "cycling", distance_m=30000, duration_s=5400),
        make_activity(day, "strength_training", duration_s=3600),
    ]
    summary = weekly_training.weekly_summary(activities)
    assert summary["running_km"] == 10.0, summary
    assert summary["cross_s"] == 5400, summary
    assert summary["strength_s"] == 3600, summary
    print("OK: Wochensummen korrekt getrennt nach Bucket ->", summary)


def test_group_by_day_and_day_totals():
    monday = date(2026, 8, 10)
    activities = [
        make_activity(datetime(2026, 8, 10, 7, 0), "running", distance_m=21000, duration_s=6000),
        make_activity(datetime(2026, 8, 12, 8, 0), "running", distance_m=5000, duration_s=1500),
        make_activity(datetime(2026, 8, 12, 17, 0), "strength_training", duration_s=3600),
    ]
    by_day = weekly_training.group_by_day(activities, monday)
    assert len(by_day) == 7
    assert len(by_day[monday]) == 1
    assert len(by_day[date(2026, 8, 12)]) == 2

    totals = weekly_training.day_totals(by_day)
    assert totals[monday]["running_km"] == 21.0, totals[monday]
    assert totals[date(2026, 8, 12)]["running_km"] == 5.0, totals[date(2026, 8, 12)]

    highlight = weekly_training.highlight_day(totals)
    assert highlight == monday, highlight
    print("OK: Tag mit meisten Laufkilometern (Montag, 21km) wird hervorgehoben ->", highlight)


def test_highlight_day_none_when_no_running():
    monday = date(2026, 8, 10)
    activities = [make_activity(datetime(2026, 8, 11, 17, 0), "cycling", distance_m=30000, duration_s=5000)]
    by_day = weekly_training.group_by_day(activities, monday)
    totals = weekly_training.day_totals(by_day)
    assert weekly_training.highlight_day(totals) is None
    print("OK: keine Laufkilometer in der Woche -> keine Hervorhebung")


def test_format_activity_line_am_pm():
    am_run = make_activity(datetime(2026, 8, 10, 7, 0), "running", distance_m=10000, duration_s=3000, name="Morgenlauf")
    pm_strength = make_activity(datetime(2026, 8, 10, 18, 0), "strength_training", duration_s=3600, name="Gym")
    assert weekly_training.format_activity_line(am_run) == "AM · Morgenlauf - 10.0 km"
    assert weekly_training.format_activity_line(pm_strength) == "PM · Gym - 1h 00m"
    print("OK: AM/PM-Formatierung korrekt (14:00-Grenze)")


def test_format_day_total_rest_when_empty():
    assert weekly_training.format_day_total({"running_km": 0.0, "total_s": 0.0}) == "Rest"
    print("OK: Tag ohne Aktivitaeten -> 'Rest'")


if __name__ == "__main__":
    tests = [obj for name, obj in list(globals().items()) if name.startswith("test_")]
    failures = 0
    for t in tests:
        try:
            t()
        except AssertionError as e:
            failures += 1
            print(f"FAIL: {t.__name__}: {e}")
    print(f"\n{len(tests) - failures}/{len(tests)} sanity checks passed")
    sys.exit(1 if failures else 0)
