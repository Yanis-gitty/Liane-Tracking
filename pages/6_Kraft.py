import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from datetime import date

import plotly.graph_objects as go
import streamlit as st

from tracking.strength import body_svg, db
from tracking.strength.models import (
    MUSCLE_GROUP_COLORS,
    MUSCLE_GROUP_INACTIVE_COLOR,
    MUSCLE_GROUPS,
    Exercise,
    SetDetail,
    german_weekday_name,
    is_default_strength_day,
)

st.set_page_config(page_title="Kraft", page_icon="💪", layout="wide")
db.init_db()

# Ringbuch-Loch-Akzent links am Journal-Block + kompakte Zeilen-Typografie fuer die
# Uebungstabelle - bewusst dezent gehalten (Nutzerentscheidung: dunkles App-Theme statt
# echtem Papier-Look, siehe Ruecksprache), das Journal-Gefuehl kommt hier nur noch aus der
# Loch-Leiste und dem Seiten-Layout (Punkt 2/17), nicht mehr aus Papierfarben.
st.markdown(
    """
    <style>
    [class*="st-key-kraft_journal"] {
        position: relative;
        padding-left: 2.4rem !important;
    }
    [class*="st-key-kraft_journal"]::before {
        content: "";
        position: absolute;
        left: 0.7rem;
        top: 0.9rem;
        bottom: 0.9rem;
        width: 10px;
        background-image: radial-gradient(circle, rgba(0,0,0,0.35) 3px, transparent 3.2px);
        background-size: 100% 26px;
        background-repeat: repeat-y;
        opacity: 0.6;
    }
    .kraft-last-time { font-size: 0.72rem; color: #898781; margin-top: -0.3rem; margin-bottom: 0.2rem; }
    .kraft-exercise-name { font-weight: 600; font-size: 0.92rem; }
    .kraft-col-label { font-size: 0.72rem; color: #898781; text-transform: uppercase; font-weight: 600; }
    .kraft-legend-item { display: flex; align-items: center; gap: 0.5rem; font-size: 0.85rem; margin-bottom: 0.35rem; }
    .kraft-legend-dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Kraft")
st.caption("Trainingsübersicht & Fortschritt")


# --- Hilfsfunktionen -----------------------------------------------------------------

def _format_weight(weight_kg: float | None, bodyweight: bool) -> str:
    if not weight_kg:
        return "–"
    txt = f"{weight_kg:g} kg"
    return f"+{txt}" if bodyweight else txt


def _format_last(prev_we, exercise: Exercise) -> str:
    """Baut die "Letztes Mal: ..."-Unterzeile (Spezifikation Punkt 5/12). prev_we kommt aus
    db.previous_value (echte Historie, bevorzugt), exercise.last_* ist der Fallback, falls
    previous_value nichts vor dem betrachteten Datum findet (z.B. erstes Training ueberhaupt
    mit dieser Uebung an genau diesem Tag)."""
    if prev_we is not None:
        return f"Letztes Mal: {_format_weight(prev_we.weight_kg, exercise.bodyweight)} · {prev_we.reps} Wdh · {prev_we.sets} Sätze"
    if exercise.last_weight_kg is not None or exercise.last_reps:
        return f"Letztes Mal: {_format_weight(exercise.last_weight_kg, exercise.bodyweight)} · {exercise.last_reps or '–'} Wdh"
    return "Noch keine Historie"


def _numeric_reps(reps: str) -> float | None:
    try:
        return float(str(reps).rstrip("s").replace(",", "."))
    except ValueError:
        return None


def _new_row_id() -> int:
    st.session_state["kraft_row_seq"] = st.session_state.get("kraft_row_seq", 0) + 1
    return st.session_state["kraft_row_seq"]


def _row_from_we(we, ex_by_id: dict[int, Exercise], workout_date: date, workout_id: int) -> dict:
    ex = ex_by_id.get(we.exercise_id)
    prev = db.previous_value(we.exercise_id, before_date=workout_date, exclude_workout_id=workout_id)
    return {
        "row_id": _new_row_id(),
        "we_id": we.id,
        "exercise_id": we.exercise_id,
        "exercise_name": we.exercise_name,
        "bodyweight": ex.bodyweight if ex else False,
        "sets": we.sets,
        "reps": we.reps,
        "weight_kg": we.weight_kg or 0.0,
        "rpe": we.rpe or 7,
        "sets_detail": [{"reps": d.reps, "weight_kg": d.weight_kg, "rpe": d.rpe} for d in we.sets_detail],
        "expanded": False,
        "last_label": _format_last(prev, ex) if ex else "",
    }


# --- Trainings laden + aktuelle Seite bestimmen (Spezifikation Punkt 1/14) ------------

workouts_summary = db.list_workouts()  # chronologisch aufsteigend, ohne Uebungszeilen
n = len(workouts_summary)
all_exercises = db.list_exercises()
ex_by_id = {e.id: e for e in all_exercises}

if "kraft_page_idx" not in st.session_state:
    today = date.today()
    today_pos = next((i for i, w in enumerate(workouts_summary) if w.date == today), None)
    if today_pos is not None:
        st.session_state["kraft_page_idx"] = today_pos
    elif n > 0:
        st.session_state["kraft_page_idx"] = n  # neuer Entwurf direkt nach dem letzten Training
    else:
        st.session_state["kraft_page_idx"] = 0

st.session_state["kraft_page_idx"] = max(0, min(st.session_state["kraft_page_idx"], n))
idx = st.session_state["kraft_page_idx"]
is_new_draft = idx == n

target_key = f"new:{idx}" if is_new_draft else f"existing:{workouts_summary[idx].id}"

if st.session_state.get("kraft_draft_key") != target_key:
    if is_new_draft:
        default_date = date.today()
        st.session_state["kraft_draft"] = {"workout_id": None, "date": default_date, "overall_rpe": 7, "rows": []}
    else:
        w = db.get_workout(workouts_summary[idx].id)
        st.session_state["kraft_draft"] = {
            "workout_id": w.id,
            "date": w.date,
            "overall_rpe": w.overall_rpe or 7,
            "rows": [_row_from_we(we, ex_by_id, w.date, w.id) for we in w.exercises],
        }
    st.session_state["kraft_draft_key"] = target_key

draft = st.session_state["kraft_draft"]


def _add_exercise_row(exercise: Exercise) -> None:
    prev = db.previous_value(exercise.id, before_date=draft["date"], exclude_workout_id=draft["workout_id"])
    if prev is not None:
        sets, reps, weight_kg, rpe = prev.sets, prev.reps, prev.weight_kg, prev.rpe
    else:
        sets = exercise.last_sets or 3
        reps = exercise.last_reps or "10"
        weight_kg = exercise.last_weight_kg
        rpe = exercise.last_rpe or 7
    draft["rows"].append(
        {
            "row_id": _new_row_id(),
            "we_id": None,
            "exercise_id": exercise.id,
            "exercise_name": exercise.name,
            "bodyweight": exercise.bodyweight,
            "sets": sets,
            "reps": reps,
            "weight_kg": weight_kg or 0.0,
            "rpe": rpe or 7,
            "sets_detail": [],
            "expanded": False,
            "last_label": _format_last(prev, exercise),
        }
    )
    st.session_state.pop("kraft_exercise_search", None)
    st.rerun()


# --- Kopfzeile: Datum + Seiten-Navigation (Punkt 2/15) --------------------------------

with st.container(key="kraft_header"):
    hcol_title, hcol_nav, hcol_prev, hcol_next = st.columns([4, 1.4, 0.35, 0.35])
    with hcol_title:
        weekday_disp = german_weekday_name(draft["date"])
        suffix = " *(neuer Entwurf)*" if is_new_draft else ""
        st.markdown(f"### Kraft am {weekday_disp}, {draft['date'].strftime('%d.%m.%Y')}{suffix}")
    with hcol_nav:
        st.markdown(
            f"<div style='text-align:right; padding-top:0.9rem; color:#898781;'>Training {idx + 1} von {n + 1}</div>",
            unsafe_allow_html=True,
        )
    with hcol_prev:
        if st.button("‹", key="kraft_nav_prev", disabled=(idx == 0), width="stretch"):
            st.session_state["kraft_page_idx"] = idx - 1
            st.rerun()
    with hcol_next:
        if st.button("›", key="kraft_nav_next", disabled=(idx >= n), width="stretch"):
            st.session_state["kraft_page_idx"] = idx + 1
            st.rerun()

    new_date = st.date_input("Datum", value=draft["date"], key=f"kraft_date_{target_key}", label_visibility="collapsed")
    draft["date"] = new_date
    if not is_default_strength_day(new_date):
        st.caption("Kein planmaessiger Krafttag (Mo/Fr) - Datum wurde manuell gesetzt und wird trotzdem gespeichert.")

# Swipe-Geste auf Touch-Geraeten + Pfeiltasten am Desktop (Punkt 15) - findet die ‹/›-Buttons
# im Eltern-DOM ueber ihren Textinhalt und simuliert einen Klick, da die App keine eigene
# Streamlit-Komponente baut. Guard verhindert Mehrfach-Bindung bei jedem Seiten-Rerun; die
# Buttons existieren nur, wenn Kraft aktiv ist, daher ist ein Klick auf anderen Seiten ein No-Op.
st.iframe(
    """
    <script>
    (function() {
        if (window.parent.__kraftSwipeInit) { return; }
        window.parent.__kraftSwipeInit = true;
        function findNavButtons() {
            const btns = window.parent.document.querySelectorAll('button');
            let prev = null, next = null;
            btns.forEach(function(b) {
                const t = (b.innerText || '').trim();
                if (t === '‹') prev = b;
                if (t === '›') next = b;
            });
            return {prev: prev, next: next};
        }
        let touchStartX = null;
        window.parent.document.addEventListener('touchstart', function(e) {
            touchStartX = e.changedTouches[0].screenX;
        }, {passive: true});
        window.parent.document.addEventListener('touchend', function(e) {
            if (touchStartX === null) return;
            const dx = e.changedTouches[0].screenX - touchStartX;
            touchStartX = null;
            if (Math.abs(dx) < 60) return;
            const nav = findNavButtons();
            if (dx < 0 && nav.next && !nav.next.disabled) nav.next.click();
            if (dx > 0 && nav.prev && !nav.prev.disabled) nav.prev.click();
        }, {passive: true});
        window.parent.document.addEventListener('keydown', function(e) {
            const tag = e.target && e.target.tagName;
            if (tag === 'INPUT' || tag === 'TEXTAREA') return;
            const nav = findNavButtons();
            if (e.key === 'ArrowLeft' && nav.prev && !nav.prev.disabled) nav.prev.click();
            if (e.key === 'ArrowRight' && nav.next && !nav.next.disabled) nav.next.click();
        });
    })();
    </script>
    """,
    height=1,
)

# --- Hauptbereich: Koerperillustration | Uebungen | Entwicklung -----------------------

left_col, mid_col, right_col = st.columns([1.1, 2.1, 1.2])

active_groups: set[str] = set()
for row in draft["rows"]:
    ex = ex_by_id.get(row["exercise_id"])
    if ex:
        active_groups.update(ex.muscle_groups)

with left_col:
    with st.container(key="kraft_journal_body", border=True):
        st.markdown("**Aktivierte Muskelgruppen**")
        colors = {g: (MUSCLE_GROUP_COLORS[g] if g in active_groups else MUSCLE_GROUP_INACTIVE_COLOR) for g in MUSCLE_GROUPS}
        svg_col1, svg_col2 = st.columns(2)
        svg_col1.markdown(body_svg.front_view_svg(colors, height_px=220), unsafe_allow_html=True)
        svg_col2.markdown(body_svg.back_view_svg(colors, height_px=220), unsafe_allow_html=True)

        for g in MUSCLE_GROUPS:
            active = g in active_groups
            color = MUSCLE_GROUP_COLORS[g] if active else MUSCLE_GROUP_INACTIVE_COLOR
            weight = "700" if active else "400"
            opacity = "1" if active else "0.6"
            st.markdown(
                f"<div class='kraft-legend-item' style='opacity:{opacity};'>"
                f"<span class='kraft-legend-dot' style='background:{color};'></span>"
                f"<span style='font-weight:{weight};'>{g}</span></div>",
                unsafe_allow_html=True,
            )
        if active_groups:
            st.caption("Diese Muskelgruppen wurden durch dein heutiges Training aktiviert.")
        else:
            st.caption("Fuege Uebungen hinzu, um die trainierten Muskelgruppen zu sehen.")

        st.divider()
        st.markdown("**Übung hinzufügen**")
        query = st.text_input(
            "Neue Übung eingeben oder auswählen…",
            key="kraft_exercise_search",
            label_visibility="collapsed",
            placeholder="Neue Übung eingeben oder auswählen…",
        )
        matches = db.search_exercises(query, limit=6) if query.strip() else []
        exact = db.find_exercise_by_name(query.strip()) if query.strip() else None

        add_new_clicked = st.button("➕ Neue Übung anlegen", key="kraft_new_exercise_trigger", disabled=not (query.strip() and not exact))
        if add_new_clicked:
            st.session_state["kraft_pending_new_exercise"] = query.strip()

        if matches:
            st.caption("Vorschläge:")
            for m in matches:
                if st.button(f"➕ {m.name}", key=f"kraft_suggest_{m.id}", width="stretch"):
                    _add_exercise_row(m)

        pending_name = st.session_state.get("kraft_pending_new_exercise")
        if pending_name:
            with st.container(border=True):
                st.markdown(f"**Neue Übung anlegen:** {pending_name}")
                chosen_groups = st.multiselect("Muskelgruppen", MUSCLE_GROUPS, key="kraft_new_exercise_groups")
                is_bw = st.checkbox("Zusatzgewicht zum Körpergewicht (z.B. Klimmzüge)", key="kraft_new_exercise_bw")
                nc1, nc2 = st.columns(2)
                if nc1.button("Anlegen & hinzufügen", key="kraft_confirm_new_exercise", type="primary", disabled=not chosen_groups, width="stretch"):
                    new_ex = db.create_exercise(pending_name, chosen_groups, bodyweight=is_bw)
                    st.session_state.pop("kraft_pending_new_exercise", None)
                    st.session_state.pop("kraft_new_exercise_groups", None)
                    st.session_state.pop("kraft_new_exercise_bw", None)
                    _add_exercise_row(new_ex)
                if nc2.button("Abbrechen", key="kraft_cancel_new_exercise", width="stretch"):
                    st.session_state.pop("kraft_pending_new_exercise", None)
                    st.rerun()

        with st.expander("Zuletzt verwendet"):
            recents = db.list_recent_exercises(6)
            if not recents:
                st.caption("Noch keine Uebungen verwendet.")
            else:
                for ex in recents:
                    if st.button(ex.name, key=f"kraft_recent_{ex.id}", width="stretch"):
                        _add_exercise_row(ex)

with mid_col:
    with st.container(key="kraft_journal_main", border=True):
        if not draft["rows"]:
            st.info("Noch keine Uebungen in diesem Training - links hinzufuegen.")
        else:
            head = st.columns([2.6, 0.9, 0.9, 1.1, 0.8, 0.9])
            for c, label in zip(head, ["Übung", "Sätze", "Wdh.", "Gewicht (kg)", "RPE", ""]):
                c.markdown(f"<span class='kraft-col-label'>{label}</span>", unsafe_allow_html=True)

            for row in list(draft["rows"]):
                rid = row["row_id"]
                cols = st.columns([2.6, 0.9, 0.9, 1.1, 0.8, 0.9])
                with cols[0]:
                    st.markdown(f"<div class='kraft-exercise-name'>{row['exercise_name']}</div>", unsafe_allow_html=True)
                    st.markdown(f"<div class='kraft-last-time'>{row['last_label']}</div>", unsafe_allow_html=True)
                with cols[1]:
                    row["sets"] = st.number_input(
                        "Sätze", min_value=1, max_value=20, value=int(row["sets"]), step=1,
                        key=f"kraft_sets_{rid}", label_visibility="collapsed",
                    )
                with cols[2]:
                    row["reps"] = st.text_input(
                        "Wdh.", value=str(row["reps"]), key=f"kraft_reps_{rid}", label_visibility="collapsed",
                    )
                with cols[3]:
                    row["weight_kg"] = st.number_input(
                        "Gewicht", min_value=0.0, value=float(row["weight_kg"] or 0.0), step=2.5,
                        key=f"kraft_weight_{rid}", label_visibility="collapsed",
                    )
                with cols[4]:
                    row["rpe"] = st.number_input(
                        "RPE", min_value=1, max_value=10, value=int(row["rpe"] or 7), step=1,
                        key=f"kraft_rpe_{rid}", label_visibility="collapsed",
                    )
                with cols[5]:
                    bcol1, bcol2 = st.columns(2)
                    if bcol1.button("▾" if not row["expanded"] else "▴", key=f"kraft_toggle_{rid}", width="stretch"):
                        row["expanded"] = not row["expanded"]
                        st.rerun()
                    if bcol2.button("🗑", key=f"kraft_delete_{rid}", width="stretch"):
                        draft["rows"] = [r for r in draft["rows"] if r["row_id"] != rid]
                        st.rerun()

                if row["expanded"]:
                    with st.container(border=True):
                        st.caption("Einzelne Sätze")
                        details = row["sets_detail"]
                        while len(details) < row["sets"]:
                            details.append({"reps": row["reps"], "weight_kg": row["weight_kg"], "rpe": row["rpe"]})
                        details = details[: row["sets"]]
                        for si, sd in enumerate(details):
                            sc = st.columns([0.5, 1, 1, 1])
                            sc[0].markdown(f"Satz {si + 1}")
                            sd["reps"] = sc[1].text_input(
                                "Wdh", value=str(sd["reps"]), key=f"kraft_set_{rid}_{si}_reps", label_visibility="collapsed",
                            )
                            sd["weight_kg"] = sc[2].number_input(
                                "kg", min_value=0.0, value=float(sd["weight_kg"] or 0.0), step=2.5,
                                key=f"kraft_set_{rid}_{si}_w", label_visibility="collapsed",
                            )
                            sd["rpe"] = sc[3].number_input(
                                "RPE", min_value=1, max_value=10, value=int(sd["rpe"] or row["rpe"]), step=1,
                                key=f"kraft_set_{rid}_{si}_rpe", label_visibility="collapsed",
                            )
                        row["sets_detail"] = details

        st.divider()
        rpe_col1, rpe_col2 = st.columns([3, 1])
        with rpe_col1:
            st.markdown("**Gesamtes RPE des Trainings**")
        with rpe_col2:
            draft["overall_rpe"] = st.number_input(
                "Gesamt-RPE", min_value=1, max_value=10, value=int(draft["overall_rpe"] or 7), step=1,
                key=f"kraft_overall_rpe_{target_key}", label_visibility="collapsed",
            )
        st.caption(f"{draft['overall_rpe']} / 10")

        if st.button("💾 Training speichern", type="primary", key="kraft_save_btn", width="stretch"):
            if not draft["rows"]:
                st.warning("Füge mindestens eine Übung hinzu, bevor du speicherst.")
            else:
                if draft["workout_id"] is None:
                    wid = db.create_workout(draft["date"], draft["overall_rpe"])
                    draft["workout_id"] = wid
                else:
                    wid = draft["workout_id"]
                    db.update_workout(wid, draft["date"], draft["overall_rpe"])
                    kept_we_ids = {r["we_id"] for r in draft["rows"] if r["we_id"]}
                    original = db.get_workout(wid)
                    for we in original.exercises:
                        if we.id not in kept_we_ids:
                            db.delete_workout_exercise(we.id)

                for i, row in enumerate(draft["rows"]):
                    details = [SetDetail(reps=d["reps"], weight_kg=d["weight_kg"], rpe=d["rpe"]) for d in row["sets_detail"]]
                    if row["we_id"]:
                        db.update_workout_exercise(row["we_id"], row["sets"], row["reps"], row["weight_kg"] or None, row["rpe"], details)
                    else:
                        row["we_id"] = db.add_workout_exercise(
                            wid, row["exercise_id"], row["exercise_name"], row["sets"], row["reps"],
                            row["weight_kg"] or None, row["rpe"], details, order_index=i,
                        )
                    db.upsert_exercise_last_used(row["exercise_id"], draft["date"], row["sets"], row["reps"], row["weight_kg"] or None, row["rpe"])

                st.success("Training gespeichert.")
                st.session_state.pop("kraft_draft_key", None)
                refreshed = db.list_workouts()
                st.session_state["kraft_page_idx"] = next(i for i, w in enumerate(refreshed) if w.id == wid)
                st.rerun()

with right_col:
    with st.container(key="kraft_side_panel", border=True):
        st.markdown("**Entwicklungsgraphen**")
        exercises_with_history = [e for e in all_exercises if e.last_used_at is not None]
        if not exercises_with_history:
            st.caption("So siehst du deine Entwicklung, sobald Trainings gespeichert sind.")
        else:
            top_exercises = sorted(exercises_with_history, key=lambda e: e.last_used_at, reverse=True)[:4]
            for ex in top_exercises:
                history = db.weight_history_for_exercise(ex.id)
                if len(history) < 2:
                    continue
                fig = go.Figure()
                fig.add_scatter(
                    x=[h[0] for h in history], y=[h[3] for h in history], mode="lines+markers",
                    line=dict(color=MUSCLE_GROUP_COLORS.get(ex.muscle_groups[0], "#a855f7") if ex.muscle_groups else "#a855f7", width=2),
                )
                fig.update_layout(
                    height=140, margin=dict(l=10, r=10, t=28, b=10),
                    title=dict(text=ex.name, font=dict(size=12)),
                    showlegend=False,
                )
                st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"kraft_mini_{ex.id}")
        st.caption("Starke Muskeln. Schnellere Läufe. Dein Krafttraining unterstützt deine Leistung auf der Strecke.")


# --- Training Log (Punkt 8) ------------------------------------------------------------

st.markdown("## Training Log")
if not workouts_summary:
    st.caption("Noch keine Krafttrainings gespeichert.")
else:
    id_to_idx = {w.id: i for i, w in enumerate(workouts_summary)}
    log_head = st.columns([1.2, 1.2, 2, 1, 0.9])
    for c, label in zip(log_head, ["Datum", "Wochentag", "Training", "Gesamt-RPE", ""]):
        c.markdown(f"<span class='kraft-col-label'>{label}</span>", unsafe_allow_html=True)
    for w in reversed(workouts_summary):
        rcols = st.columns([1.2, 1.2, 2, 1, 0.9])
        rcols[0].write(w.date.strftime("%d.%m.%Y"))
        rcols[1].write(german_weekday_name(w.date))
        rcols[2].write("Krafttraining")
        rcols[3].write(str(w.overall_rpe) if w.overall_rpe is not None else "–")
        if rcols[4].button("→ öffnen", key=f"kraft_log_open_{w.id}"):
            st.session_state["kraft_page_idx"] = id_to_idx[w.id]
            st.rerun()


# --- Entwicklung (Punkt 10/11) ----------------------------------------------------------

st.markdown("## Entwicklung")
exercises_with_history = [e for e in all_exercises if e.last_used_at is not None]
if not exercises_with_history:
    st.caption("Noch keine Trainingsdaten für Entwicklungsgraphen vorhanden.")
else:
    dcol1, dcol2 = st.columns([2, 1])
    with dcol1:
        selected_name = st.selectbox("Übung", sorted(e.name for e in exercises_with_history), key="kraft_dev_exercise")
    with dcol2:
        metric = st.selectbox("Messgröße", ["Gewicht", "Wiederholungen", "Volumen", "RPE"], key="kraft_dev_metric")

    selected_ex = next(e for e in exercises_with_history if e.name == selected_name)
    history = db.weight_history_for_exercise(selected_ex.id)  # (date, sets, reps, weight_kg, rpe)

    dates = [h[0] for h in history]
    if metric == "Gewicht":
        values = [h[3] for h in history]
        y_title = "Gewicht (kg)"
    elif metric == "Wiederholungen":
        values = [_numeric_reps(h[2]) for h in history]
        y_title = "Wiederholungen"
    elif metric == "RPE":
        values = [h[4] for h in history]
        y_title = "RPE"
    else:
        values = []
        for _, sets, reps, weight, _rpe in history:
            r = _numeric_reps(reps)
            values.append(sets * r * weight if (r is not None and weight) else None)
        y_title = "Volumen (Sätze x Wdh x kg)"

    fig_dev = go.Figure()
    fig_dev.add_scatter(x=dates, y=values, mode="lines+markers", name=selected_name, line=dict(width=3, color="#a855f7"))
    fig_dev.update_layout(height=340, margin=dict(l=10, r=10, t=30, b=10), yaxis_title=y_title)
    st.plotly_chart(fig_dev, width="stretch")
    st.caption(
        "Zeigt den zuletzt eingetragenen Wert je Trainingstag (kein automatischer Gewichtsvorschlag - "
        "die Nutzerin entscheidet jede Session selbst ueber die Steigerung, siehe 'Letztes Mal' oben)."
    )
