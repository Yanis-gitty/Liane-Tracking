import sys
from collections import defaultdict
from datetime import date, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import streamlit as st

from tracking import ui
from tracking.scheduling import db, render
from tracking.scheduling.models import (
    ENTRY_TYPE_ICONS,
    ENTRY_TYPE_LABELS,
    ENTRY_TYPES,
    SPORT_ICONS,
    SPORT_LABELS,
    SPORT_OPTIONS,
    SPORTS_WITH_DISTANCE,
    CalendarEntry,
)

st.set_page_config(page_title="Kalender", page_icon="📅", layout="wide")
db.init_db()

st.markdown(
    """
    <style>
    .st-key-caltype_training button { background: #008300; color: #ffffff; border: none; }
    .st-key-caltype_wettkampf button { background: #d03b3b; color: #ffffff; border: none; }
    .st-key-caltype_uni button { background: #9085e9; color: #ffffff; border: none; }
    .st-key-caltype_termin button { background: #fab219; color: #1a1a19; border: none; }
    .st-key-caltype_training button, .st-key-caltype_wettkampf button,
    .st-key-caltype_uni button, .st-key-caltype_termin button { width: 100%; font-weight: 600; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Kalender")

# --- Bearbeiten-Modus aus der URL uebernehmen (Klick auf eine Grid-Kachel) ---
# Query-Param wird sofort in session_state kopiert und geleert, sonst wuerde jeder
# Rerun (z.B. beim Abbrechen) den Bearbeiten-Modus immer wieder neu ausloesen.
if "edit_entry" in st.query_params:
    try:
        st.session_state["cal_form_mode"] = "edit"
        st.session_state["cal_edit_id"] = int(st.query_params["edit_entry"])
    except ValueError:
        pass
    del st.query_params["edit_entry"]
    st.rerun()

if "cal_week_start" not in st.session_state:
    today = date.today()
    st.session_state["cal_week_start"] = today - timedelta(days=today.weekday())

week_start = st.session_state["cal_week_start"]
week_end = week_start + timedelta(days=6)

nav1, nav2, nav3, nav4 = st.columns([1, 0.5, 0.5, 3])
with nav1:
    if st.button("Heute"):
        today = date.today()
        st.session_state["cal_week_start"] = today - timedelta(days=today.weekday())
        st.rerun()
with nav2:
    if st.button("←"):
        st.session_state["cal_week_start"] = week_start - timedelta(days=7)
        st.rerun()
with nav3:
    if st.button("→"):
        st.session_state["cal_week_start"] = week_start + timedelta(days=7)
        st.rerun()
with nav4:
    same_month = week_start.month == week_end.month
    if same_month:
        range_str = f"{week_start.day}. – {week_end.day}. {render.MONTH_ABBR[week_end.month]} {week_end.year}"
    else:
        range_str = f"{render.MONTH_ABBR[week_start.month]}" \
                     f" {week_start.day} – {render.MONTH_ABBR[week_end.month]} {week_end.day}, {week_end.year}"
    st.markdown(f"### {range_str}")

week_entries = db.list_calendar_entries(week_start, week_end)

grid_col, side_col = st.columns([5, 1.7])

with grid_col:
    st.markdown(render.build_week_grid_html(week_entries, week_start), unsafe_allow_html=True)

with side_col:
    with ui.card("new_entry"):
        ui.card_label("Neuen Eintrag erstellen")
        t1, t2 = st.columns(2)
        t3, t4 = st.columns(2)
        tile_cols = {"training": t1, "wettkampf": t2, "uni": t3, "termin": t4}
        for entry_type, col in tile_cols.items():
            with col:
                with st.container(key=f"caltype_{entry_type}"):
                    if st.button(f"{ENTRY_TYPE_ICONS[entry_type]} {ENTRY_TYPE_LABELS[entry_type]}",
                                  key=f"caltype_btn_{entry_type}"):
                        st.session_state["cal_form_mode"] = "create"
                        st.session_state["cal_form_type"] = entry_type
                        st.session_state.pop("cal_edit_id", None)
                        st.rerun()

    form_mode = st.session_state.get("cal_form_mode")

    if form_mode in ("create", "edit"):
        editing_entry = None
        if form_mode == "edit":
            editing_entry = db.get_calendar_entry(st.session_state.get("cal_edit_id"))
            if editing_entry is None:
                st.warning("Eintrag wurde bereits geloescht.")
                st.session_state["cal_form_mode"] = None
                st.rerun()

        form_key_suffix = f"edit_{editing_entry.id}" if editing_entry else f"new_{st.session_state.get('cal_form_type')}"
        default_type = editing_entry.entry_type if editing_entry else st.session_state.get("cal_form_type", "training")

        with ui.card("entry_form"):
            ui.card_label("Eintrag bearbeiten" if editing_entry else "Eintrag hinzufuegen")

            entry_type = st.selectbox(
                "Typ", ENTRY_TYPES, index=ENTRY_TYPES.index(default_type),
                format_func=lambda t: f"{ENTRY_TYPE_ICONS[t]} {ENTRY_TYPE_LABELS[t]}",
                key=f"cal_type_{form_key_suffix}",
            )

            sport = None
            if entry_type in ("training", "wettkampf"):
                default_sport = editing_entry.sport if (editing_entry and editing_entry.sport) else "laufen"
                sport = st.selectbox(
                    "Sportart", SPORT_OPTIONS, index=SPORT_OPTIONS.index(default_sport),
                    format_func=lambda s: f"{SPORT_ICONS[s]} {SPORT_LABELS[s]}",
                    key=f"cal_sport_{form_key_suffix}",
                )

            title = st.text_input("Titel", value=editing_entry.title if editing_entry else "",
                                   key=f"cal_title_{form_key_suffix}")
            entry_date = st.date_input("Datum", value=editing_entry.date if editing_entry else week_start,
                                        key=f"cal_date_{form_key_suffix}")

            tcol1, tcol2 = st.columns(2)
            with tcol1:
                start_time = st.time_input(
                    "Von", value=editing_entry.start_time if editing_entry else time(7, 0),
                    step=900, key=f"cal_start_{form_key_suffix}",
                )
            with tcol2:
                end_time = st.time_input(
                    "Bis", value=editing_entry.end_time if editing_entry else time(8, 0),
                    step=900, key=f"cal_end_{form_key_suffix}",
                )

            duration_min, km = None, None
            if entry_type in ("training", "wettkampf"):
                duration_min = st.number_input(
                    "Voraussichtliche Dauer (Minuten)", min_value=0, max_value=600, step=5,
                    value=int(editing_entry.expected_duration_min) if (editing_entry and editing_entry.expected_duration_min) else 60,
                    key=f"cal_duration_{form_key_suffix}",
                )
                if sport in SPORTS_WITH_DISTANCE:
                    km = st.number_input(
                        "Voraussichtliche Kilometer", min_value=0.0, max_value=300.0, step=0.5,
                        value=float(editing_entry.expected_km) if (editing_entry and editing_entry.expected_km) else 0.0,
                        key=f"cal_km_{form_key_suffix}",
                    )

            notes = st.text_area("Notizen (optional)", value=editing_entry.notes if editing_entry else "",
                                  key=f"cal_notes_{form_key_suffix}", height=68)

            bcol1, bcol2 = st.columns(2)
            with bcol1:
                if st.button("Abbrechen", key=f"cal_cancel_{form_key_suffix}"):
                    st.session_state["cal_form_mode"] = None
                    st.session_state.pop("cal_edit_id", None)
                    st.rerun()
            with bcol2:
                if st.button("Speichern", key=f"cal_save_{form_key_suffix}", type="primary"):
                    if not title.strip():
                        st.error("Titel darf nicht leer sein.")
                    elif end_time <= start_time:
                        st.error("Ende muss nach dem Start liegen.")
                    else:
                        entry = CalendarEntry(
                            id=editing_entry.id if editing_entry else None,
                            entry_type=entry_type, title=title.strip(), date=entry_date,
                            start_time=start_time, end_time=end_time, sport=sport,
                            expected_duration_min=duration_min, expected_km=km, notes=notes,
                        )
                        if editing_entry:
                            db.update_calendar_entry(entry)
                        else:
                            db.insert_calendar_entry(entry)
                        st.session_state["cal_form_mode"] = None
                        st.session_state.pop("cal_edit_id", None)
                        st.rerun()

            if editing_entry and st.button("🗑 Loeschen", key=f"cal_delete_{form_key_suffix}"):
                db.delete_calendar_entry(editing_entry.id)
                st.session_state["cal_form_mode"] = None
                st.session_state.pop("cal_edit_id", None)
                st.rerun()

    with ui.card("weekly_km"):
        ui.card_label(f"Wochenkilometer ({week_start.day}. – {week_end.day}. {render.MONTH_ABBR[week_end.month]} {week_end.year})")
        km_by_sport: dict[str, float] = defaultdict(float)
        for e in week_entries:
            if e.expected_km:
                km_by_sport[e.sport] += e.expected_km
        for s in SPORT_OPTIONS:
            if s not in SPORTS_WITH_DISTANCE:
                continue
            st.markdown(
                f'<div style="display:flex; justify-content:space-between; font-size:0.85rem; margin:0.2rem 0;">'
                f'<span>{SPORT_ICONS[s]} {SPORT_LABELS[s]}</span><span>{km_by_sport.get(s, 0.0):.1f} km</span></div>',
                unsafe_allow_html=True,
            )
        total_km = sum(km_by_sport.values())
        st.markdown(
            f'<div style="display:flex; justify-content:space-between; font-weight:700; margin-top:0.4rem; '
            f'border-top:1px solid rgba(255,255,255,0.1); padding-top:0.4rem;">'
            f'<span>Gesamt</span><span>{total_km:.1f} km</span></div>',
            unsafe_allow_html=True,
        )
