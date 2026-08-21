import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from datetime import date

import pandas as pd
import streamlit as st

from tracking.analysis import interval_extraction, lactate_estimation, session_comparison
from tracking.analysis.categories import (
    CATEGORY_LABELS,
    CATEGORY_MARKERS,
    REP_DISTANCE_CATEGORIES,
    REP_DISTANCE_OPTIONS_M,
    TrainingCategory,
)
from tracking.config import WEATHER_LAT, WEATHER_LON
from tracking.entries import db
from tracking.entries.models import (
    INJURY_REGIONS,
    PAIN_LEVEL_COLORS,
    InjuryLogEntry,
    LactateMeasurement,
    ManualEntry,
    MuscleSoreness,
    RepInterval,
)
from tracking.entries.weather import fetch_weather
from tracking.garmin import store as activity_store

st.set_page_config(page_title="Training Log", page_icon="📝", layout="wide")
st.title("Training Log")

db.init_db()
activity_store.init_db()


@st.cache_data(ttl=300)
def _load_activities_light():
    """Aktivitaets-Liste ohne samples_json, gecacht - Streamlit rerunt das komplette
    Skript bei jeder Interaktion (auch direkt nach jedem Tagebuch-Save), ungecacht
    wuerde das bei jedem einzelnen Klick einen frischen Netzwerk-Roundtrip zu Postgres
    ausloesen (gleiches Muster wie in pages/4_Analyse_Dashboard.py)."""
    return activity_store.list_activities(include_samples=False)


TRAINING_TYPES = ["Dauerlauf", "Tempolauf", "Intervall", "Wettkampf", "Kraft", "Plyometrics", "Regeneration", "Sonstiges"]
ACTIVITY_ICON = {"running": "🏃", "cycling": "🚴"}


def _parse_lines(raw: str, n_parts: int) -> list[list[str]]:
    parsed = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("=")
        if len(parts) >= n_parts:
            parsed.append(parts)
    return parsed


def _guess_training_type(activity) -> str:
    if activity.activity_type == "cycling":
        return "Sonstiges"
    if activity.detect_intervals():
        return "Intervall"
    return "Dauerlauf"


def _category_marker(entry: ManualEntry | None) -> str:
    if entry and entry.category:
        try:
            return CATEGORY_MARKERS[TrainingCategory(entry.category)] + " "
        except ValueError:
            return ""
    return ""


def _injury_editor(existing_injuries: list[InjuryLogEntry], key_prefix: str) -> list[InjuryLogEntry]:
    state_key = f"{key_prefix}_injury_rows"
    if state_key not in st.session_state:
        st.session_state[state_key] = [
            {
                "region": i.body_part if i.body_part in INJURY_REGIONS else "Sonstige",
                "region_other": i.body_part if i.body_part not in INJURY_REGIONS else "",
                "pain_level": i.pain_level,
                "note": i.note,
            }
            for i in existing_injuries
        ]

    rows = st.session_state[state_key]
    for i, row in enumerate(list(rows)):
        rc = st.columns([2, 2, 3, 1])
        row["region"] = rc[0].selectbox("Region", INJURY_REGIONS, index=INJURY_REGIONS.index(row["region"]),
                                         key=f"{key_prefix}_injury_{i}_region")
        if row["region"] == "Sonstige":
            row["region_other"] = rc[0].text_input("Region (Freitext)", row["region_other"],
                                                     key=f"{key_prefix}_injury_{i}_other")
        row["pain_level"] = rc[1].select_slider("Schmerzintensitaet (1-5)", options=[1, 2, 3, 4, 5],
                                                 value=row["pain_level"], key=f"{key_prefix}_injury_{i}_pain")
        rc[1].markdown(
            f'<div style="height:8px;border-radius:4px;background:{PAIN_LEVEL_COLORS[row["pain_level"]]};"></div>',
            unsafe_allow_html=True,
        )
        row["note"] = rc[2].text_input("Kontext (z.B. \"beim Aufwaermen bemerkt\")", row["note"],
                                        key=f"{key_prefix}_injury_{i}_note")
        if rc[3].button("🗑", key=f"{key_prefix}_injury_{i}_remove"):
            rows.pop(i)
            # Kein explizites st.rerun() hier: ein Button-Klick loest bereits einen
            # natuerlichen Rerun aus. Ein forcierter st.rerun() innerhalb eines st.dialog
            # hat sich als zuverlaessige Ursache dafuer erwiesen, dass der Dialog dabei
            # geschlossen wird (im Gegensatz zu einem durch ein Widget wie st.pills
            # ausgeloesten natuerlichen Rerun, der den Dialog offen haelt).

    if st.button("+ Verletzung/Schmerz hinzufuegen", key=f"{key_prefix}_injury_add"):
        rows.append({"region": INJURY_REGIONS[0], "region_other": "", "pain_level": 1, "note": ""})

    return [
        InjuryLogEntry(
            body_part=(row["region_other"] or "Sonstige") if row["region"] == "Sonstige" else row["region"],
            pain_level=row["pain_level"],
            note=row["note"],
        )
        for row in rows
    ]


def _category_and_reps_editor(activity, existing: ManualEntry | None, key_prefix: str):
    default_category = None
    if existing and existing.category:
        try:
            default_category = TrainingCategory(existing.category)
        except ValueError:
            default_category = None

    category = st.pills(
        "Kategorie (Intensitaetszone, optional)",
        options=list(TrainingCategory),
        format_func=lambda c: f"{CATEGORY_MARKERS[c]} {CATEGORY_LABELS[c]}",
        default=default_category,
        key=f"{key_prefix}_category",
    )

    rep_distance_m = existing.rep_distance_m if existing else None
    reps: list[RepInterval] = []

    if category not in REP_DISTANCE_CATEGORIES:
        return category, None, []

    dc1, dc2 = st.columns(2)
    default_is_custom = rep_distance_m is not None and rep_distance_m not in REP_DISTANCE_OPTIONS_M
    options = REP_DISTANCE_OPTIONS_M + ["Andere"]
    default_index = options.index("Andere") if default_is_custom else (
        REP_DISTANCE_OPTIONS_M.index(rep_distance_m) if rep_distance_m in REP_DISTANCE_OPTIONS_M else 0
    )
    dist_choice = dc1.selectbox("Wiederholungsdistanz", options, index=default_index,
                                 format_func=lambda d: f"{d}m" if isinstance(d, int) else d,
                                 key=f"{key_prefix}_repdist_choice")
    if dist_choice == "Andere":
        rep_distance_m = int(dc2.number_input("Distanz (m)", min_value=50, max_value=10000,
                                               value=rep_distance_m or 500, step=50,
                                               key=f"{key_prefix}_repdist_other"))
    else:
        rep_distance_m = dist_choice

    reps_state_key = f"{key_prefix}_reps_df"
    if reps_state_key not in st.session_state:
        source_reps = existing.reps if existing and existing.reps else interval_extraction.extract_reps(activity)
        if source_reps:
            st.session_state[reps_state_key] = pd.DataFrame([{
                "Rep": r.index + 1,
                "Distanz (m)": r.distance_m,
                "Dauer (s)": round(r.duration_s, 1),
                "Pace (s/km)": round(r.avg_pace_s_per_km) if r.avg_pace_s_per_km else None,
                "HF Schnitt": r.avg_hr,
                "HF Max": r.max_hr,
                "Arbeit": r.is_work,
            } for r in source_reps])
        else:
            st.session_state[reps_state_key] = None

    reps_df = st.session_state[reps_state_key]
    if reps_df is None:
        st.caption("Keine klare Intervallstruktur in den Lap-Daten erkannt (z.B. wenn kein Rundenknopf "
                   "pro Wiederholung gedrueckt wurde) - Wiederholungen bleiben leer.")
        return category, rep_distance_m, []

    st.markdown("**Wiederholungen** (automatisch aus den Aktivitaets-Laps erkannt, korrigierbar)")
    edited_df = st.data_editor(
        reps_df, key=f"{key_prefix}_reps_editor", hide_index=True, width="stretch",
        column_config={"Arbeit": st.column_config.CheckboxColumn("Arbeit (sonst: Pause)")},
    )
    st.session_state[reps_state_key] = edited_df

    reps = [
        RepInterval(
            index=int(row["Rep"]) - 1,
            distance_m=float(row["Distanz (m)"]),
            duration_s=float(row["Dauer (s)"]),
            avg_pace_s_per_km=float(row["Pace (s/km)"]) if pd.notna(row["Pace (s/km)"]) else None,
            avg_hr=int(row["HF Schnitt"]) if pd.notna(row["HF Schnitt"]) else None,
            max_hr=int(row["HF Max"]) if pd.notna(row["HF Max"]) else None,
            is_work=bool(row["Arbeit"]),
        )
        for _, row in edited_df.iterrows()
    ]
    for warning in interval_extraction.validate_rep_distances(reps, rep_distance_m):
        st.warning(warning)

    return category, rep_distance_m, reps


def _diary_form(activity, existing: ManualEntry | None, key_prefix: str):
    c1, c2, c3 = st.columns(3)
    c1.write(f"**Datum**\n\n{activity.start_time.date().isoformat()}")
    duration_min = c2.number_input("Dauer (Minuten)", min_value=0.0, step=5.0,
                                    value=existing.duration_min if existing else round(activity.duration_s / 60, 1),
                                    key=f"{key_prefix}_duration")
    default_type = existing.training_type if existing else _guess_training_type(activity)
    training_type = c3.selectbox("Trainingstyp", TRAINING_TYPES,
                                  index=TRAINING_TYPES.index(default_type) if default_type in TRAINING_TYPES else 0,
                                  key=f"{key_prefix}_type")

    category, rep_distance_m, reps = _category_and_reps_editor(activity, existing, key_prefix)

    c4, c5 = st.columns(2)
    rpe_legs = c4.slider("RPE Beine (muskulaer, CR-10)", 1, 10, existing.rpe_legs if existing else 5,
                          key=f"{key_prefix}_rpe_legs")
    rpe_cardio = c5.slider("RPE Kreislauf (kardiozirkulatorisch, CR-10)", 1, 10,
                            existing.rpe_cardio if existing else 5, key=f"{key_prefix}_rpe_cardio")
    note = st.text_area("Notiz (Freitext)", existing.note if existing else "", key=f"{key_prefix}_note")

    st.markdown("**Optionale Felder**")
    oc1, oc2, oc3 = st.columns(3)
    sleep_hours = oc1.number_input("Schlafstunden (letzte Nacht)", min_value=0.0, max_value=14.0, step=0.5,
                                    value=existing.sleep_hours or 0.0 if existing else 0.0, key=f"{key_prefix}_sleep_h")
    sleep_quality = oc2.slider("Schlafqualitaet (1-5)", 1, 5, existing.sleep_quality if existing and existing.sleep_quality else 3,
                                key=f"{key_prefix}_sleep_q")
    stress_level = oc3.slider("Stresslevel (1-10)", 1, 10, existing.stress_level if existing and existing.stress_level else 3,
                               key=f"{key_prefix}_stress")

    shoes = st.text_input("Schuhe", existing.shoes or "" if existing else "", key=f"{key_prefix}_shoes")
    surfaces = ["Asphalt", "Tartanbahn", "Waldboden", "Wiese", "Halle", "Sonstiges"]
    default_surface = existing.surface if existing and existing.surface in surfaces else "Asphalt"
    surface = st.selectbox("Untergrund", surfaces, index=surfaces.index(default_surface), key=f"{key_prefix}_surface")

    lactate_default = "\n".join(f"{l.label}={l.value_mmol}" for l in existing.lactate) if existing else ""
    st.markdown("**Laktatmessungen** (`Bezeichnung=Wert` pro Zeile)")
    lactate_raw = st.text_area("Laktat", lactate_default, key=f"{key_prefix}_lactate", label_visibility="collapsed")

    soreness_default = "\n".join(f"{m.location}={m.intensity}" for m in existing.muscle_soreness) if existing else ""
    st.markdown("**Muskelkater** (`Ort=Intensitaet(0-10)` pro Zeile)")
    soreness_raw = st.text_area("Muskelkater", soreness_default, key=f"{key_prefix}_soreness", label_visibility="collapsed")

    st.markdown("**Verletzungen/Schmerzen** (Achillessehne wird automatisch fuer die Ampel getrackt)")
    injuries = _injury_editor(existing.injuries if existing else [], key_prefix)

    if st.button("Speichern", key=f"{key_prefix}_save"):
        entry = ManualEntry(
            date=activity.start_time.date(),
            duration_min=duration_min,
            training_type=training_type,
            rpe_legs=rpe_legs,
            rpe_cardio=rpe_cardio,
            note=note,
            lactate=[LactateMeasurement(label=p[0].strip(), value_mmol=float(p[1])) for p in _parse_lines(lactate_raw, 2)],
            sleep_hours=sleep_hours or None,
            sleep_quality=sleep_quality,
            stress_level=stress_level,
            muscle_soreness=[MuscleSoreness(location=p[0].strip(), intensity=int(p[1])) for p in _parse_lines(soreness_raw, 2)],
            shoes=shoes or None,
            surface=surface,
            injuries=injuries,
            category=category.value if category else None,
            rep_distance_m=rep_distance_m,
            reps=reps,
            # Nur abrufen, wenn noch kein Wetter fuer diesen Eintrag vorliegt - sonst wuerde
            # jedes erneute Speichern (z.B. Korrektur eines Tippfehlers) einen unnoetigen
            # Live-Netzwerkaufruf an Open-Meteo ausloesen (bis zu 15s Timeout).
            weather=(existing.weather if existing and existing.weather
                     else fetch_weather(activity.start_time.date(), WEATHER_LAT, WEATHER_LON)),
            garmin_activity_id=activity.external_id,
        )
        db.upsert_entry_for_activity(entry)
        for key in list(st.session_state.keys()):
            if key.startswith(key_prefix):
                del st.session_state[key]
        st.success(f"Tagebuch-Eintrag gespeichert (Load: {entry.load:.0f}).")
        st.rerun()


@st.dialog("Trainingstagebuch", width="large")
def open_diary(activity):
    existing = db.get_entry_by_activity_id(activity.external_id)
    st.caption(f"{ACTIVITY_ICON.get(activity.activity_type, '🏋')} {activity.activity_type} - "
               f"{activity.distance_m/1000:.2f} km, {activity.duration_s/60:.0f} min")
    # Pro Aktivitaet eigener key_prefix, damit Formular-/Reps-/Verletzungs-Zustand einer
    # Aktivitaet nicht in den Dialog einer anderen Aktivitaet durchsickert.
    _diary_form(activity, existing, key_prefix=f"diary_{activity.external_id}")


_TRAFFIC_LIGHT_EMOJI = {"gruen": "🟢", "gelb": "🟡", "rot": "🔴"}


def _render_baustein_leistungsvergleich(entry: ManualEntry, all_entries: list[ManualEntry],
                                         activities_by_id: dict):
    st.markdown("### Baustein 1: Leistungsvergleich")
    result = session_comparison.compare_entry(entry, all_entries, activities_by_id)

    if not result["available"]:
        st.info(result["reason"])
        return

    light = _TRAFFIC_LIGHT_EMOJI.get(result["traffic_light"], "⚪")
    st.markdown(f"{light} **{result['label']}**")

    pace_per_km = session_comparison.format_mmss(result["current_pace_s_per_km"]) + " min/km"
    if result["current_rep_time_s"] is not None:
        pace_display = f"{session_comparison.format_mmss(result['current_rep_time_s'])} ({pace_per_km})"
        pace_label = "Pace (Ø Arbeits-Rep)"
    else:
        pace_display = pace_per_km
        pace_label = "Pace (Gesamtschnitt)"

    c1, c2, c3 = st.columns(3)
    c1.metric(pace_label, pace_display, delta=f"{-result['pace_delta_s_per_km']:+.1f} s/km", delta_color="normal")
    if result["hr_delta_bpm"] is not None:
        c2.metric("Ø HF (Arbeits-Laps)", f"{result['current_hr']:.0f} bpm",
                  delta=f"{result['hr_delta_bpm']:+.1f} bpm", delta_color="inverse")
    if result["max_hr_delta_bpm"] is not None:
        c3.metric("Max. HF (Arbeits-Laps)", f"{result['current_max_hr']:.0f} bpm",
                  delta=f"{result['max_hr_delta_bpm']:+.1f} bpm", delta_color="inverse")

    comparison_bits = [f"{session_comparison.format_mmss(result['comparison_pace_s_per_km'])} min/km"]
    if result["comparison_hr"] is not None:
        comparison_bits.append(f"Ø {result['comparison_hr']:.0f} bpm")
    if result["comparison_max_hr"] is not None:
        comparison_bits.append(f"Max {result['comparison_max_hr']:.0f} bpm")
    st.caption(f"Vergleich mit {result['n_comparison_sessions']} vorheriger/vorherigen gleichartiger Einheit(en) "
               f"({', '.join(comparison_bits)}).")
    st.caption(result["reference"])

    if entry.category in {c.value for c in REP_DISTANCE_CATEGORIES}:
        st.markdown("**Laktat**")
        if entry.lactate:
            st.write(f"{max(l.value_mmol for l in entry.lactate)} mmol/l (gemessen)")
        else:
            lac = lactate_estimation.estimate_for_entry(entry, all_entries)
            if not lac["available"]:
                st.caption(lac["reason"])
            else:
                extra = " (ausserhalb des kalibrierten HF-Bereichs, mit Vorsicht interpretieren)" if lac["extrapolated"] else ""
                st.write(f"~{lac['estimated_mmol']} mmol/l (geschaetzt, kein Messwert, "
                         f"{lac['n_calibration_points']} Kalibrierpunkte){extra}")
                st.caption(lactate_estimation.REFERENCE)


@st.dialog("Einheiten-Einschaetzung", width="large")
def open_analysis(activity):
    all_activities = _load_activities_light()
    activities_by_id = {a.external_id: a for a in all_activities}
    manual_entry = db.get_entry_by_activity_id(activity.external_id)

    st.caption(f"{ACTIVITY_ICON.get(activity.activity_type, '🏋')} {activity.activity_type} - "
               f"{activity.distance_m/1000:.2f} km, {activity.duration_s/60:.0f} min")

    if not manual_entry:
        st.info("Noch kein Tagebuch-Eintrag fuer diese Einheit - im Tagebuch (📔) zuerst Kategorie und "
                 "ggf. Wiederholungen eintragen, dann ist hier eine Einschaetzung moeglich.")
        return
    if not manual_entry.category:
        st.info("Fuer diese Einheit ist keine Kategorie hinterlegt - im Tagebuch (📔) eine Kategorie "
                 "auswaehlen, dann ist hier eine Einschaetzung moeglich.")
        return

    all_entries = db.list_entries()
    _render_baustein_leistungsvergleich(manual_entry, all_entries, activities_by_id)


def _save_rename(external_id: str, input_key: str):
    activity_store.rename_activity(external_id, st.session_state[input_key])
    st.session_state[f"renaming_{external_id}"] = False


st.subheader("Importierte Aktivitaeten")
all_activities = sorted(_load_activities_light(), key=lambda a: a.start_time, reverse=True)

if not all_activities:
    st.info("Noch keine Aktivitaeten synchronisiert - auf der COROS-Import-Seite verbinden und synchronisieren.")
else:
    category_filter = st.pills(
        "Nach Kategorie filtern",
        options=list(TrainingCategory),
        format_func=lambda c: f"{CATEGORY_MARKERS[c]} {CATEGORY_LABELS[c]}",
        selection_mode="multi",
        key="category_filter",
    )
    filter_values = {c.value for c in category_filter} if category_filter else None

    n_show = st.slider("Anzahl anzuzeigen", 5, min(len(all_activities), 200), min(20, len(all_activities)))

    shown = 0
    for activity in all_activities:
        entry = db.get_entry_by_activity_id(activity.external_id)
        if filter_values is not None and (not entry or entry.category not in filter_values):
            continue
        if shown >= n_show:
            break
        shown += 1

        rename_key = f"renaming_{activity.external_id}"
        with st.container(border=True):
            cols = st.columns([3, 1.3, 1.3, 1.3, 1, 1, 1])
            icon = ACTIVITY_ICON.get(activity.activity_type, "🏋")
            if st.session_state.get(rename_key):
                input_key = f"{rename_key}_input"
                cols[0].text_input("Name", value=activity.name or activity.activity_type, key=input_key,
                                    on_change=_save_rename, args=(activity.external_id, input_key),
                                    label_visibility="collapsed")
            else:
                display_name = activity.name or activity.activity_type
                cols[0].markdown(f"{_category_marker(entry)}{icon} **{display_name}**")
                cols[0].caption(activity.start_time.strftime("%Y-%m-%d %H:%M"))
            cols[1].caption(f"{activity.distance_m/1000:.2f} km")
            cols[2].caption(f"{activity.duration_s/60:.0f} min")
            cols[3].caption(f"HF: {activity.avg_hr or '-'}")
            if cols[4].button("📔", key=f"diary_btn_{activity.external_id}",
                               help="Tagebuch: Pflicht-/Optionalfelder eintragen"):
                open_diary(activity)
            if cols[5].button("📊", key=f"analysis_btn_{activity.external_id}",
                               help="Einheiten-Einschaetzung: regelbasierter Leistungsvergleich"):
                open_analysis(activity)
            if cols[6].button("✏️", key=f"rename_toggle_{activity.external_id}", help="Umbenennen"):
                st.session_state[rename_key] = not st.session_state.get(rename_key, False)
                st.rerun()
            st.caption("✅ Tagebuch-Eintrag vorhanden" if entry else "➕ noch kein Tagebuch-Eintrag")

    if filter_values is not None and shown == 0:
        st.info("Keine Aktivitaeten mit den ausgewaehlten Kategorien gefunden.")

st.divider()

st.subheader("Manueller Eintrag (ohne synchronisierte Aktivitaet)")
st.caption("Fuer Einheiten ohne Uhr-Aufzeichnung, z.B. Krafttraining ohne Uhr.")

# Ausserhalb des Forms, weil Widgets in st.form() erst beim Submit neu rendern - die
# bedingte Distanz-Auswahl braucht aber einen sofortigen Rerun bei Kategoriewechsel.
mc1, mc2 = st.columns(2)
category_manual = mc1.selectbox("Kategorie (optional)", ["(keine)"] + [CATEGORY_LABELS[c] for c in TrainingCategory],
                                 key="manual_category_select")
manual_category_value = None
manual_rep_distance = None
if category_manual != "(keine)":
    manual_category_value = next(c for c in TrainingCategory if CATEGORY_LABELS[c] == category_manual)
    if manual_category_value in REP_DISTANCE_CATEGORIES:
        manual_rep_distance = mc2.selectbox("Wiederholungsdistanz (m)", REP_DISTANCE_OPTIONS_M, key="manual_repdist_select")

with st.form("entry_form", clear_on_submit=True):
    st.markdown("**Pflichtfelder**")
    c1, c2, c3 = st.columns(3)
    entry_date = c1.date_input("Datum", value=date.today())
    duration_min = c2.number_input("Dauer (Minuten)", min_value=0.0, step=5.0)
    training_type = c3.selectbox("Trainingstyp", TRAINING_TYPES)

    c4, c5 = st.columns(2)
    rpe_legs = c4.slider("RPE Beine (muskulaer, CR-10)", 1, 10, 5)
    rpe_cardio = c5.slider("RPE Kreislauf (kardiozirkulatorisch, CR-10)", 1, 10, 5)
    note = st.text_area("Notiz (Freitext)", "")

    st.markdown("**Optionale Felder**")
    oc1, oc2, oc3 = st.columns(3)
    sleep_hours = oc1.number_input("Schlafstunden (letzte Nacht)", min_value=0.0, max_value=14.0, step=0.5, value=0.0)
    sleep_quality = oc2.slider("Schlafqualitaet (1-5)", 1, 5, 3)
    stress_level = oc3.slider("Stresslevel (1-10)", 1, 10, 3)

    shoes = st.text_input("Schuhe", "")
    surface = st.selectbox("Untergrund", ["Asphalt", "Tartanbahn", "Waldboden", "Wiese", "Halle", "Sonstiges"])

    st.markdown("**Laktatmessungen** (optional, Format: `Bezeichnung=Wert`, eine pro Zeile, z.B. `nach Serie 3=4.2`)")
    lactate_raw = st.text_area("Laktat", "", key="lactate_raw", label_visibility="collapsed")

    st.markdown("**Muskelkater** (optional, Format: `Ort=Intensitaet(0-10)`, eine pro Zeile)")
    soreness_raw = st.text_area("Muskelkater", "", key="soreness_raw", label_visibility="collapsed")

    st.markdown("**Verletzungen/Schmerzen** (optional, Format: `Koerperteil=Schmerzlevel(1-5)=Notiz`, eine pro Zeile; "
                "Achillessehne wird automatisch fuer die Ampel getrackt; fuer die farbcodierte Region/Skala-Eingabe "
                "eine synchronisierte Aktivitaet ueber das Tagebuch-Icon oben bearbeiten)")
    injuries_raw = st.text_area("Verletzungen", "", key="injuries_raw", label_visibility="collapsed")

    submitted = st.form_submit_button("Eintrag speichern")

if submitted:
    lactate = [LactateMeasurement(label=p[0].strip(), value_mmol=float(p[1]))
               for p in _parse_lines(lactate_raw, 2)]
    soreness = [MuscleSoreness(location=p[0].strip(), intensity=int(p[1]))
                for p in _parse_lines(soreness_raw, 2)]
    injuries = [InjuryLogEntry(body_part=p[0].strip(), pain_level=max(1, min(5, int(p[1]))),
                                note=p[2].strip() if len(p) > 2 else "")
                for p in _parse_lines(injuries_raw, 2)]

    weather = fetch_weather(entry_date, WEATHER_LAT, WEATHER_LON)

    entry = ManualEntry(
        date=entry_date,
        duration_min=duration_min,
        training_type=training_type,
        rpe_legs=rpe_legs,
        rpe_cardio=rpe_cardio,
        note=note,
        lactate=lactate,
        sleep_hours=sleep_hours or None,
        sleep_quality=sleep_quality,
        stress_level=stress_level,
        muscle_soreness=soreness,
        shoes=shoes or None,
        surface=surface,
        injuries=injuries,
        category=manual_category_value.value if manual_category_value else None,
        rep_distance_m=manual_rep_distance,
        weather=weather,
    )

    with db.connect() as conn:
        db.insert_entry(conn, entry)

    st.success(f"Eintrag vom {entry_date.isoformat()} gespeichert (Load: {entry.load:.0f}).")
    if weather is None and (WEATHER_LAT and WEATHER_LON):
        st.warning("Wetterabruf ist fehlgeschlagen - Eintrag wurde trotzdem gespeichert.")
    elif not (WEATHER_LAT and WEATHER_LON):
        st.info("WEATHER_LAT/WEATHER_LON nicht in .env gesetzt - Wetter wurde nicht automatisch erfasst.")

st.divider()
st.subheader("Letzte Eintraege")
entries = sorted(db.list_entries(), key=lambda e: e.date, reverse=True)[:20]
if not entries:
    st.info("Noch keine Eintraege vorhanden.")
for e in entries:
    with st.container(border=True):
        cols = st.columns(7)
        marker = ""
        if e.category:
            try:
                marker = CATEGORY_MARKERS[TrainingCategory(e.category)] + " "
            except ValueError:
                marker = ""
        cols[0].markdown(f"{marker}**{e.date.isoformat()}**")
        cols[1].caption(e.training_type)
        cols[2].caption(f"{e.duration_min:.0f} min")
        cols[3].caption(f"RPE B/K: {e.rpe_legs}/{e.rpe_cardio}")
        cols[4].caption(f"Load: {e.load:.0f}")
        cols[5].caption(f"{e.rep_distance_m}m-Reps" if e.rep_distance_m else "")
        cols[6].caption("🔗 Sync" if e.garmin_activity_id else "manuell")
        if e.note:
            st.write(e.note)
        if e.has_achilles_flag:
            st.error("Achillessehne im Eintrag markiert!")
