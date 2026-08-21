import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from datetime import date, timedelta

import plotly.graph_objects as go
import streamlit as st

from tracking.analysis import acwr as acwr_mod
from tracking.analysis import coaching_text, efficiency, fitness_fatigue, macrocycle, readiness, rpe_trend, sleep_need, target_paces, tid, trimp, volume
from tracking.analysis import monotony_strain as monotony_mod
from tracking.analysis.categories import CATEGORY_COLORS, CATEGORY_LABELS, CATEGORY_MARKERS, TrainingCategory
from tracking.config import PHYSIO_PROFILE
from tracking.entries import db as entries_db
from tracking.garmin import daily_metrics_store
from tracking.garmin import store as activity_store

st.set_page_config(page_title="Analyse Dashboard", page_icon="📊", layout="wide")
st.title("Analyse Dashboard")

entries_db.init_db()
entries = entries_db.list_entries()


@st.cache_data(ttl=300, show_spinner="Lade Aktivitaeten inkl. HF-Zeitreihen...")
def _load_activities_with_samples(start_date=None, end_date=None):
    """Aktivitaets-Historie inkl. samples_json (HF-Zeitreihe) - fuer TRIMP/TID noetig, macht
    aber >99% der Zeilengroesse aus und ist ueber die Netzwerkverbindung zu Postgres/Supabase
    spuerbar langsam (mehrere Sekunden bis ~30s bei der vollen Historie); daher gecacht statt
    bei jedem Widget-Rerun neu geladen.
    """
    return activity_store.list_activities(start_date, end_date)


@st.cache_data(ttl=300)
def _load_activities_light(start_date=None, end_date=None):
    """Wie _load_activities_with_samples, aber ohne samples_json - fuer Stellen, die nur
    Metadaten (z.B. avg_hrv_ms fuer den Readiness-Score) brauchen und nicht die volle
    HF-Zeitreihe."""
    return activity_store.list_activities(start_date, end_date, include_samples=False)


if not entries:
    st.info("Noch keine Trainingseintraege vorhanden - Kennzahlen werden erst mit Daten aus dem "
             "Training Log berechnet. Zielpaces und Saisonphase funktionieren unabhaengig davon.")

# --- Trainingsbereitschaft (Readiness-Score) ---
st.subheader("Trainingsbereitschaft")
activity_store.init_db()
daily_metrics_store.init_db()
score_activities = _load_activities_light()
recent_daily_metrics = daily_metrics_store.list_daily_metrics(date.today() - timedelta(days=90), date.today())
score_result = readiness.calculate_readiness_score(entries, score_activities, recent_daily_metrics)

if score_result["score"] is None:
    st.info("Noch keine Trainingseintraege vorhanden - der Score wird erst mit Daten aus dem "
             "Training Log berechnet.")
else:
    score = score_result["score"]
    score_color = score_result["color"]
    as_of = score_result.get("as_of", date.today())

    fig_gauge = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        title={"text": score_result["category"].upper(), "font": {"size": 20, "color": score_color}},
        number={"font": {"size": 48, "color": score_color}},
        gauge={
            "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": "#898781"},
            "bar": {"color": score_color},
            "bgcolor": "#1a1a19",
            "borderwidth": 0,
            "steps": [
                {"range": [0, 20], "color": "#2a1414"},
                {"range": [20, 40], "color": "#2a2014"},
                {"range": [40, 60], "color": "#2a2814"},
                {"range": [60, 80], "color": "#1e2a14"},
                {"range": [80, 100], "color": "#14261a"},
            ],
        },
    ))
    fig_gauge.update_layout(height=260, margin=dict(l=20, r=20, t=50, b=10),
                             paper_bgcolor="rgba(0,0,0,0)", font={"color": "#ffffff"})

    gauge_col, info_col = st.columns([1.3, 1])
    with gauge_col:
        st.plotly_chart(fig_gauge, width="stretch", config={"displayModeBar": False})
    with info_col:
        breakdown_factors = {b["factor"] for b in score_result.get("breakdown", [])}
        daily_metrics_by_date = {m.date: m for m in recent_daily_metrics}

        # Taeglicher Sync-RHR hat Vorrang (wie in calculate_readiness_score()), manueller
        # Eintrag als Fallback fuer Tage ohne Sync.
        latest_rhr, latest_rhr_date = None, None
        for d in (as_of - timedelta(days=i) for i in range(4)):
            dm = daily_metrics_by_date.get(d)
            if dm and dm.resting_hr is not None:
                latest_rhr, latest_rhr_date = dm.resting_hr, d
                break
            entry_match = next((e for e in entries if e.date == d and e.resting_hr is not None), None)
            if entry_match:
                latest_rhr, latest_rhr_date = entry_match.resting_hr, d
                break
        rhr_label = "Erhoeht" if "Ruhepuls-Trend" in breakdown_factors else ("Normal" if latest_rhr else "-")
        st.metric("Ruhepuls", f"{latest_rhr} bpm" if latest_rhr else "-", help=rhr_label)
        if latest_rhr_date:
            st.caption(f"Stand {latest_rhr_date.isoformat()}")

        latest_metrics = daily_metrics_by_date.get(as_of) or daily_metrics_by_date.get(as_of - timedelta(days=1))
        if latest_metrics and latest_metrics.total_sleep_s is not None:
            needs_for_display = sleep_need.compute_daily_needs(entries, recent_daily_metrics, latest_metrics.date)
            perf_pct = sleep_need.sleep_performance_pct(
                latest_metrics.total_sleep_s, needs_for_display.get(latest_metrics.date, {}).get("need_s")
            )
            if perf_pct is not None:
                tst_h, tst_m = divmod(latest_metrics.total_sleep_s // 60, 60)
                st.metric("Sleep Performance", f"{perf_pct:.0f}%", help=sleep_need.performance_category(perf_pct))
                st.caption(f"{tst_h}h {tst_m}min Schlaf ({latest_metrics.date.isoformat()})")
            else:
                st.metric("Sleep Performance", "-")
        else:
            st.metric("Sleep Performance", "-", help="Keine synchronisierten Schlafdaten fuer die letzte Nacht")

        st.caption("Atemfrequenz: nicht verfuegbar (wird aktuell nicht synchronisiert)")

    with st.expander("Details & Begruendung"):
        if score_result.get("breakdown"):
            for b in score_result["breakdown"]:
                st.write(f"- **{b['factor']}** ({b['points']:+.0f} Punkte): {b['detail']}")
        else:
            st.write("Keine auffaelligen Faktoren - alle Werte im unauffaelligen Bereich.")
        if score_result.get("reference"):
            st.caption(score_result["reference"])
        acwr_for_details = score_result.get("acwr")
        if acwr_for_details and acwr_for_details.get("caveat"):
            st.caption(acwr_for_details["caveat"])

    readiness_recommendation = coaching_text.get_recommendation("readiness", {
        "score": score_result.get("score"),
        "acwr_zone": (score_result.get("acwr") or {}).get("zone"),
    })
    if readiness_recommendation:
        st.markdown(f"**Empfehlung:** {readiness_recommendation}")

st.divider()

# --- Schlaf ---
st.subheader("Schlaf")
# recent_daily_metrics (90 Tage) ist oben fuer den Readiness-Score bereits geladen - hier
# wiederverwendet statt eines weiteren Netzwerk-Roundtrips zu Postgres.
latest_sleep_night = [m for m in recent_daily_metrics
                       if m.total_sleep_s is not None and date.today() - timedelta(days=3) <= m.date <= date.today()]

if not latest_sleep_night:
    st.info("Noch keine Schlafdaten vorhanden - COROS synct Ruhepuls/Schlaf nicht automatisch, "
             "bitte im Training Log unter 'Optionale Felder' manuell erfassen.")
else:
    m_last = latest_sleep_night[-1]
    needs_all = sleep_need.compute_daily_needs(entries, latest_sleep_night, m_last.date)
    need_last = needs_all.get(m_last.date, {}).get("need_s")
    perf = sleep_need.sleep_performance_pct(m_last.total_sleep_s, need_last)
    eff = sleep_need.sleep_efficiency_pct(m_last)
    cons = sleep_need.sleep_consistency_pct(latest_sleep_night, m_last.date)
    debt_h = (needs_all.get(m_last.date, {}).get("debt_s", 0) or 0) / 3600

    s1, s2, s3, s4 = st.columns(4)
    with s1:
        st.metric("Performance", f"{perf:.0f}%" if perf is not None else "-")
    with s2:
        st.metric("Efficiency", f"{eff:.0f}%" if eff is not None else "-",
                   help="Ziel: ab 90%+ gut")
    with s3:
        st.metric("Consistency", f"{cons:.0f}%" if cons is not None else "-",
                   help="Stabilitaet der Einschlafzeit, letzte 4 Naechte")
    with s4:
        st.metric("Sleep Debt", f"{debt_h:.1f}h", help="Kumuliertes Defizit, letzte 14 Tage, gedeckelt bei 2h")

    st.caption("Alle vier Metriken zaehlen zusammen - z.B. bedeutet 95% Performance bei "
               "65% Efficiency: zu viel Zeit im Bett ohne zu schlafen.")

    phases = sleep_need.sleep_phase_seconds(m_last)
    if phases:
        total = sum(phases.values()) or 1
        targets = {"REM": (20, 25), "Tief": (13, 23), "Leicht": (50, 60), "Wach": (0, 15)}
        colors = {"REM": "#a855f7", "Tief": "#9085e9", "Leicht": "#5ab30c", "Wach": "#d03b3b"}
        fig_sleep = go.Figure(go.Pie(
            labels=list(phases.keys()), values=list(phases.values()), hole=0.6,
            marker=dict(colors=[colors[k] for k in phases]),
            textinfo="label+percent",
        ))
        fig_sleep.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10),
                                 paper_bgcolor="rgba(0,0,0,0)", font={"color": "#ffffff"},
                                 showlegend=False,
                                 annotations=[dict(text=m_last.date.isoformat(), showarrow=False, font_size=14)])
        st.plotly_chart(fig_sleep, width="stretch", config={"displayModeBar": False})

        for phase, (lo, hi) in targets.items():
            pct = phases[phase] / total * 100
            in_range = lo <= pct <= hi
            icon = "🟢" if in_range else "🟡"
            st.caption(f"{icon} {phase}: {pct:.0f}% (Zielbereich {lo}-{hi}%)")

    st.markdown("**Sleep Performance - 30-Tage-Verlauf**")
    trend_daily_metrics = [m for m in recent_daily_metrics if date.today() - timedelta(days=30) <= m.date <= date.today()]
    trend_needs = sleep_need.compute_daily_needs(entries, recent_daily_metrics, date.today(), lookback_days=35)
    perf_points = sleep_need.performance_series(trend_daily_metrics, trend_needs)

    if len(perf_points) < 2:
        st.caption("Noch nicht genug Schlaf-Sync-Historie fuer einen 30-Tage-Verlauf.")
    else:
        rolling = []
        for i, p in enumerate(perf_points):
            window = [q["performance"] for q in perf_points if p["date"] - timedelta(days=6) <= q["date"] <= p["date"]]
            rolling.append(sum(window) / len(window))
        fig_sleep_trend = go.Figure()
        fig_sleep_trend.add_scatter(x=[p["date"] for p in perf_points], y=[p["performance"] for p in perf_points],
                                     mode="markers", name="Taeglich", marker=dict(color="#a855f7", size=6))
        fig_sleep_trend.add_scatter(x=[p["date"] for p in perf_points], y=rolling,
                                     mode="lines", name="7T-Schnitt", line=dict(color="#a855f7", width=3))
        fig_sleep_trend.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10),
                                       yaxis_title="Sleep Performance (%)", yaxis_range=[0, 105])
        st.plotly_chart(fig_sleep_trend, width="stretch", config={"displayModeBar": False})

    st.caption(sleep_need.REFERENCE)

    prev_day_loads = acwr_mod.daily_loads(entries)
    prev_day_strain = monotony_mod.daily_strain(prev_day_loads, m_last.date - timedelta(days=1))
    sleep_recommendation = coaching_text.get_recommendation("sleep", {
        "performance": perf, "prev_day_strain": prev_day_strain,
    })
    if sleep_recommendation:
        st.markdown(f"**Empfehlung:** {sleep_recommendation}")

st.divider()

# --- RPE-Verlauf ---
st.subheader("RPE-Verlauf")
if not entries:
    st.info("Noch keine Trainingseintraege vorhanden.")
else:
    rpe_category_filter = st.pills(
        "Nach Kategorie filtern", options=list(TrainingCategory),
        format_func=lambda c: f"{CATEGORY_MARKERS[c]} {CATEGORY_LABELS[c]}",
        selection_mode="multi", key="rpe_category_filter",
    )
    rpe_filter_values = {c.value for c in rpe_category_filter} if rpe_category_filter else None
    rpe_entries = [e for e in entries if rpe_filter_values is None or e.category in rpe_filter_values]

    if not rpe_entries:
        st.info("Keine Eintraege fuer die gewaehlte Kategorie.")
    else:
        legs_points = rpe_trend.rolling_average(rpe_entries, "rpe_legs")
        cardio_points = rpe_trend.rolling_average(rpe_entries, "rpe_cardio")
        fig_rpe = go.Figure()
        fig_rpe.add_scatter(x=[p["date"] for p in legs_points], y=[p["value"] for p in legs_points],
                             mode="markers", name="RPE Beine (Rohwert)", marker=dict(color="#a855f7", size=6))
        fig_rpe.add_scatter(x=[p["date"] for p in legs_points], y=[p["rolling"] for p in legs_points],
                             mode="lines", name="RPE Beine (7T-Schnitt)", line=dict(color="#a855f7", width=3))
        fig_rpe.add_scatter(x=[p["date"] for p in cardio_points], y=[p["value"] for p in cardio_points],
                             mode="markers", name="RPE Kreislauf (Rohwert)", marker=dict(color="#d03b3b", size=6))
        fig_rpe.add_scatter(x=[p["date"] for p in cardio_points], y=[p["rolling"] for p in cardio_points],
                             mode="lines", name="RPE Kreislauf (7T-Schnitt)", line=dict(color="#d03b3b", width=3))
        fig_rpe.update_layout(height=320, margin=dict(l=10, r=10, t=30, b=10),
                               yaxis_title="RPE (CR-10)", yaxis_range=[0, 10])
        st.plotly_chart(fig_rpe, width="stretch")

        divergence = rpe_trend.divergence_note(rpe_entries)
        if divergence:
            st.warning(divergence)
        st.caption(rpe_trend.REFERENCE)

st.divider()

# --- Subjektive Marker: Stress, Schlafqualitaet, Muskelkater ---
st.subheader("Subjektive Marker")
if not entries:
    st.info("Noch keine Trainingseintraege vorhanden.")
else:
    sub1, sub2 = st.columns(2)

    stress_entries = [e for e in entries if e.stress_level is not None]
    with sub1:
        st.markdown("**Stresslevel**")
        if not stress_entries:
            st.caption("Noch keine Stresslevel-Eintraege.")
        else:
            points = rpe_trend.rolling_average(stress_entries, "stress_level")
            fig = go.Figure()
            fig.add_scatter(x=[p["date"] for p in points], y=[p["value"] for p in points],
                             mode="markers", name="Rohwert", marker=dict(color="#fab219", size=6))
            fig.add_scatter(x=[p["date"] for p in points], y=[p["rolling"] for p in points],
                             mode="lines", name="7T-Schnitt", line=dict(color="#fab219", width=3))
            fig.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), yaxis_title="Stress (1-10)",
                               yaxis_range=[0, 10])
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    sleep_quality_entries = [e for e in entries if e.sleep_quality is not None]
    with sub2:
        st.markdown("**Schlafqualitaet (manuell)**")
        if not sleep_quality_entries:
            st.caption("Noch keine manuellen Schlafqualitaets-Eintraege.")
        else:
            points = rpe_trend.rolling_average(sleep_quality_entries, "sleep_quality")
            fig = go.Figure()
            fig.add_scatter(x=[p["date"] for p in points], y=[p["value"] for p in points],
                             mode="markers", name="Rohwert", marker=dict(color="#9085e9", size=6))
            fig.add_scatter(x=[p["date"] for p in points], y=[p["rolling"] for p in points],
                             mode="lines", name="7T-Schnitt", line=dict(color="#9085e9", width=3))
            fig.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), yaxis_title="Schlafqualitaet (1-5)",
                               yaxis_range=[0, 5])
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    soreness_entries = [e for e in entries if e.muscle_soreness]
    st.markdown("**Muskelkater (Tages-Maximum)**")
    if not soreness_entries:
        st.caption("Noch keine Muskelkater-Eintraege.")
    else:
        soreness_entries = sorted(soreness_entries, key=lambda e: e.date)
        dates = [e.date for e in soreness_entries]
        max_intensity = [max(m.intensity for m in e.muscle_soreness) for e in soreness_entries]
        locations = [
            ", ".join(m.location for m in e.muscle_soreness if m.intensity == max_i)
            for e, max_i in zip(soreness_entries, max_intensity)
        ]
        fig = go.Figure()
        fig.add_scatter(x=dates, y=max_intensity, mode="lines+markers", name="Max. Intensitaet",
                         line=dict(color="#d03b3b"), text=locations,
                         hovertemplate="%{x}: %{y} (%{text})<extra></extra>")
        fig.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), yaxis_title="Intensitaet (0-10)",
                           yaxis_range=[0, 10])
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        st.caption("Zeigt die jeweils staerkste gemeldete Muskelkater-Stelle pro Tag - noch kein "
                   "Readiness-Score-Faktor (nur Visualisierung).")

st.divider()

# --- Trainingsstatus (Fitness/Fatigue/Form aus HF-Daten) ---
st.subheader("Trainingsstatus (Fitness / Fatigue / Form)")
activity_store.init_db()
all_activities = _load_activities_with_samples()

if not all_activities:
    st.info("Noch keine synchronisierten Aktivitaeten - auf der COROS-Import-Seite verbinden "
             "und synchronisieren, dann erscheint hier der Fitness-Fatigue-Form-Verlauf.")
else:
    daily_loads_trimp = trimp.daily_trimp(all_activities)
    ff_start = all_activities[0].start_time.date()
    ff_end = max(all_activities[-1].start_time.date(), date.today())
    ff = fitness_fatigue.compute_ctl_atl_tsb(daily_loads_trimp, ff_start, ff_end)

    latest_ctl, latest_atl, latest_tsb = ff["ctl"][-1], ff["atl"][-1], ff["tsb"][-1]
    c1, c2, c3 = st.columns(3)
    c1.metric("Fitness (CTL)", f"{latest_ctl:.0f}", help="Chronische TRIMP-Last, ~42-Tage-Zeitkonstante")
    c2.metric("Fatigue (ATL)", f"{latest_atl:.0f}", help="Akute TRIMP-Last, ~7-Tage-Zeitkonstante")
    c3.metric("Form (TSB)", f"{latest_tsb:+.0f}",
              help="CTL-ATL: negativ = muede/im Aufbau, positiv = frisch/getapert")

    fig_ff = go.Figure()
    fig_ff.add_scatter(x=ff["dates"], y=ff["ctl"], name="Fitness (CTL)", mode="lines", line=dict(width=3))
    fig_ff.add_scatter(x=ff["dates"], y=ff["atl"], name="Fatigue (ATL)", mode="lines")
    fig_ff.add_scatter(x=ff["dates"], y=ff["tsb"], name="Form (TSB)", mode="lines", line=dict(dash="dot"))
    fig_ff.add_hline(y=0, line=dict(color="gray", width=1))
    fig_ff.update_layout(height=350, margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(fig_ff, width="stretch")
    days_of_history = (ff_end - ff_start).days
    if days_of_history < 42:
        st.caption(f"Nur {days_of_history} Tage Aktivitaets-Historie vorhanden - CTL ist noch nicht eingeschwungen "
                   f"(braucht ~42 Tage) und unterschaetzt die tatsaechliche chronische Last.")
    st.caption(fitness_fatigue.REFERENCE)
    st.caption(trimp.REFERENCE)

st.divider()

# --- Wochenvolumen ---
st.subheader("Wochenvolumen")
if not all_activities:
    st.info("Noch keine Aktivitaeten synchronisiert.")
else:
    weekly_vol = volume.weekly_volume(all_activities)[-10:]
    fig_vol = go.Figure()
    fig_vol.add_bar(x=[w["label"] for w in weekly_vol], y=[w["min"] / 60 for w in weekly_vol],
                     marker_color="#a855f7")
    fig_vol.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10), yaxis_title="Stunden/Woche")
    st.plotly_chart(fig_vol, width="stretch")
    st.caption("Letzte 10 Wochen, alle Aktivitaetstypen zusammen (Aufschluesselung nach Typ bewusst "
               "weggelassen - fuer die Trainingssteuerung zaehlt hier die Gesamtbelastungszeit).")

st.divider()

# --- ACWR / Monotony / Strain ---
st.subheader("Belastungssteuerung: ACWR, Monotony, Strain")

acwr_result = score_result.get("acwr") or acwr_mod.calculate_acwr(entries)
monotony_result = score_result.get("monotony") or monotony_mod.calculate_monotony_strain(entries)


def _load_bar(label: str, value, max_range: float, target_range: list, color: str, status_text: str) -> None:
    bcol1, bcol2 = st.columns([4, 1])
    with bcol1:
        st.caption(label)
        fig = go.Figure(go.Indicator(
            mode="number+gauge",
            value=value or 0,
            number={"font": {"size": 22, "color": "#ffffff"}},
            gauge={
                "shape": "bullet",
                "axis": {"range": [0, max_range], "tickcolor": "#898781"},
                "bar": {"color": color, "thickness": 0.5},
                "bgcolor": "#1a1a19",
                "steps": [{"range": target_range, "color": "#2c2c2a"}],
            },
        ))
        fig.update_layout(height=70, margin=dict(l=10, r=10, t=10, b=10),
                           paper_bgcolor="rgba(0,0,0,0)", font={"color": "#ffffff"})
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with bcol2:
        st.markdown(
            f"<div style='padding-top:1.7rem; color:{color}; font-weight:600; font-size:0.85rem'>"
            f"{status_text}</div>",
            unsafe_allow_html=True,
        )


acwr_zone = acwr_result.get("zone", "")
if "hoh" in acwr_zone.lower():
    acwr_color, acwr_status = "#d03b3b", "OVERREACHING"
elif "erh" in acwr_zone.lower():
    acwr_color, acwr_status = "#fab219", "ERHOEHT"
elif "unter" in acwr_zone.lower():
    acwr_color, acwr_status = "#ec835a", "ZU NIEDRIG"
elif acwr_result.get("acwr") is not None:
    acwr_color, acwr_status = "#0ca30c", "SWEET SPOT"
else:
    acwr_color, acwr_status = "#898781", "KEINE DATEN"
_load_bar("ACWR", acwr_result.get("acwr"), 2.5, [0.8, 1.3], acwr_color, acwr_status)

monotony_val = monotony_result.get("monotony")
if monotony_val and monotony_val > 2.0:
    monotony_color, monotony_status = "#fab219", "ERHOEHT"
elif monotony_val is not None:
    monotony_color, monotony_status = "#0ca30c", "UNAUFFAELLIG"
else:
    monotony_color, monotony_status = "#898781", "KEINE DATEN"
_load_bar("Monotony", monotony_val, 4.0, [0, 2.0], monotony_color, monotony_status)

belastung_loads_by_date = acwr_mod.daily_loads(entries)
belastung_as_of = max(e.date for e in entries) if entries else date.today()
tagesbelastung_val = monotony_mod.daily_strain(belastung_loads_by_date, belastung_as_of) if entries else None
if tagesbelastung_val is not None and tagesbelastung_val >= 15:
    tb_color, tb_status = "#d03b3b", "HOCH"
elif tagesbelastung_val is not None and tagesbelastung_val >= 8:
    tb_color, tb_status = "#fab219", "MODERAT"
elif tagesbelastung_val is not None:
    tb_color, tb_status = "#0ca30c", "NIEDRIG"
else:
    tb_color, tb_status = "#898781", "KEINE DATEN"
_load_bar("Tagesbelastung (0-21)", tagesbelastung_val, 21.0, [0, 12], tb_color, tb_status)

with st.expander("Details & Begruendung: ACWR/Monotony/Tagesbelastung"):
    st.caption(coaching_text.STATIC_EXPLANATIONS["acwr"])
    st.caption(coaching_text.reasoning_for_acwr(acwr_result))
    st.caption(acwr_result.get("caveat", ""))
    st.divider()
    st.caption(coaching_text.STATIC_EXPLANATIONS["monotony"])
    st.caption(coaching_text.reasoning_for_monotony(monotony_result))
    st.divider()
    st.caption(coaching_text.STATIC_EXPLANATIONS["tagesbelastung"])
    st.caption(coaching_text.reasoning_for_tagesbelastung(tagesbelastung_val))
    st.divider()
    st.caption(acwr_result.get("reference", ""))
    st.caption(monotony_result.get("reference", ""))

belastung_recommendation = coaching_text.get_recommendation("belastung", {
    "acwr_zone": acwr_zone, "monotony": monotony_val,
})
if belastung_recommendation:
    st.markdown(f"**Empfehlung:** {belastung_recommendation}")

if entries:
    as_of = max(e.date for e in entries)
    dates = [as_of - timedelta(days=d) for d in range(56, -1, -1)]
    loads_by_date = acwr_mod.daily_loads(entries)
    daily_series = [loads_by_date.get(d, 0.0) for d in dates]

    acute_series, chronic_series = [], []
    for i in range(len(dates)):
        window7 = daily_series[max(0, i - 6):i + 1]
        window28 = daily_series[max(0, i - 27):i + 1]
        acute_series.append(sum(window7) / len(window7))
        chronic_series.append(sum(window28) / len(window28))

    fig = go.Figure()
    fig.add_bar(x=dates, y=daily_series, name="Taegliche Last", opacity=0.4)
    fig.add_scatter(x=dates, y=acute_series, name="Akut (7T-Schnitt)", mode="lines")
    fig.add_scatter(x=dates, y=chronic_series, name="Chronisch (28T-Schnitt)", mode="lines")
    fig.update_layout(height=350, margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(fig, width="stretch")

st.divider()

# --- Trainingsintensitaetsverteilung ---
st.subheader("Trainingsintensitaetsverteilung")
activity_store.init_db()

days_back = st.slider("Zeitraum (Tage)", 7, 90, 28, key="tid_days_back")
today = date.today()
stored_activities = _load_activities_with_samples(today - timedelta(days=days_back), today)

if not stored_activities:
    last_activity = st.session_state.get("last_activity")
    stored_activities = [last_activity] if last_activity and last_activity.samples else []
    if stored_activities:
        st.caption("Noch keine gespeicherten Aktivitaeten im gewaehlten Zeitraum - zeige die zuletzt "
                   "in dieser Session importierte Aktivitaet.")

if not stored_activities:
    st.info("Noch keine Aktivitaet mit HF-Samples gespeichert. Auf der COROS-Import-Seite synchronisieren "
             "(Login) oder eine .FIT-Datei hochladen - beides speichert jetzt dauerhaft in die DB.")
else:
    st.caption(f"{len(stored_activities)} Aktivitaet(en) im Zeitraum, "
               f"{sum(len(a.samples) for a in stored_activities)} HF-Samples gesamt.")
    t1, t2 = st.columns(2)
    hr_t1 = t1.number_input("Schwellen-HF 1 (aerob, ungetestet - Heuristik)", min_value=80, max_value=220,
                             value=PHYSIO_PROFILE["threshold_hr_1_estimate_bpm"])
    hr_t2 = t2.number_input("Schwellen-HF 2 (anaerob)", min_value=80, max_value=220,
                             value=PHYSIO_PROFILE["threshold_hr_2_bpm"])
    st.caption(f"Schwellenpuls: {PHYSIO_PROFILE['threshold_hr_2_bpm']}bpm bei ca. "
               f"{PHYSIO_PROFILE['threshold_pace_s_per_km']//60}:{PHYSIO_PROFILE['threshold_pace_s_per_km']%60:02d} min/km. "
               f"{PHYSIO_PROFILE['tempo_reference_note']}")

    tid_result = tid.calculate_tid(stored_activities, hr_t1, hr_t2)
    if tid_result.get("zone_pct"):
        cols = st.columns(3)
        for i, zone in enumerate(["Z1", "Z2", "Z3"]):
            cols[i].metric(zone, f"{tid_result['zone_pct'][zone]}%",
                            delta=f"{tid_result['deviation_pct_points'][zone]:+.1f} pp vs. Ziel")
        st.caption(f"Zielverteilung (Polarized 80/20): {tid_result['target_pct']} | "
                   f"Gesamtstunden: {tid_result['total_hours']}")

    with st.expander("Details & Begruendung: TID"):
        st.caption(coaching_text.STATIC_EXPLANATIONS["tid"])
        st.caption(coaching_text.reasoning_for_tid(tid_result))
        st.caption(tid_result.get("reference", ""))
        st.caption(PHYSIO_PROFILE["lactate_production_note"])

    tid_recommendation = coaching_text.get_recommendation("tid", {
        "deviations": tid_result.get("deviation_pct_points"),
    })
    if tid_recommendation:
        st.markdown(f"**Empfehlung:** {tid_recommendation}")

    weekly_tid = tid.calculate_tid_weekly(all_activities, hr_t1, hr_t2)
    if weekly_tid:
        st.markdown("**TID-Trend pro Woche**")
        fig_tid = go.Figure()
        for zone in ["Z1", "Z2", "Z3"]:
            fig_tid.add_bar(x=[w["label"] for w in weekly_tid], y=[w["zone_pct"][zone] for w in weekly_tid],
                             name=zone)
        fig_tid.add_hline(y=80, line=dict(color="gray", dash="dot"),
                           annotation_text="Z1-Ziel 80% (Polarized)")
        fig_tid.update_layout(barmode="stack", height=320, margin=dict(l=10, r=10, t=30, b=10),
                               yaxis_title="% der Zeit")
        st.plotly_chart(fig_tid, width="stretch")

st.divider()

# --- Aerobe Effizienz ---
st.subheader("Aerobe Effizienz-Trend (Lauf-Pace/HF-Verhaeltnis)")
if not all_activities:
    st.info("Noch keine Aktivitaeten synchronisiert.")
else:
    weekly_ef = efficiency.efficiency_weekly(all_activities)
    if not weekly_ef:
        st.info("Keine Lauf-Aktivitaeten mit HF-Daten im gespeicherten Zeitraum.")
    else:
        fig_ef = go.Figure()
        fig_ef.add_scatter(x=[w["label"] for w in weekly_ef], y=[w["avg_ef"] for w in weekly_ef],
                            mode="lines+markers", name="Effizienzfaktor")
        fig_ef.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), yaxis_title="EF (Speed/HF x1000)")
        st.plotly_chart(fig_ef, width="stretch")
        st.caption(efficiency.REFERENCE)

st.divider()

# --- Zielpaces ---
st.subheader("Zielpaces (aus Bestzeiten abgeleitet)")
paces = target_paces.target_paces()
st.caption(paces["model"])
rows = [{"Distanz": d, **info} for d, info in paces["predictions"].items()]
st.dataframe(rows, width="stretch", hide_index=True)
st.caption(f"Schwellenpace: {paces['threshold_pace_per_km']}/km | "
           f"Easy-Pace: {paces['easy_pace_range_per_km']}/km")
st.caption(paces["reference"])

st.divider()

# --- Makrozyklus ---
st.subheader("Makrozyklus")
today_phase = macrocycle.phase_for(date.today())
if today_phase:
    st.write(f"Aktuelle Phase: **{today_phase['name']}** ({today_phase['start']} - {today_phase['end']})")
