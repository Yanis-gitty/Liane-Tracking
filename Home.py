import sys
from datetime import date, timedelta
from pathlib import Path

# Macht das src-Layout (src/tracking/...) importierbar, ohne dass eine editable-install
# oder eine lokale .pth-Datei im venv noetig ist - funktioniert damit identisch lokal und
# auf Streamlit Community Cloud, wo bei jedem Deploy eine komplett frische venv gebaut wird.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import streamlit as st

from tracking import ui
from tracking.analysis import target_paces, weekly_training
from tracking.analysis.macrocycle import days_until_next_phase, phase_for
from tracking.config import ATHLETE_PROFILE, PERSONAL_BESTS, SEASON_PHASES
from tracking.garmin import store as activity_store

DISTANCE_ICONS = {"400m": "⚡", "800m": "🔥", "1000m": "🎯", "1500m": "🏆", "5000m": "⛰️"}
WEEKDAY_NAMES_SHORT = ["MO", "DI", "MI", "DO", "FR", "SA", "SO"]


@st.cache_data(ttl=300)
def _load_week_activities(start_date, end_date):
    return activity_store.list_activities(start_date, end_date, include_samples=False)


def render_home() -> None:
    st.set_page_config(page_title="Trainingstracking", page_icon="🏃", layout="wide")

    st.markdown(
        ui.header_image_html(
            ui.ASSETS_DIR / "header.jpg",
            title_lines=["Trainingstracking", "& Analyse"],
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div style="margin-top:-1.6rem; margin-bottom:1rem; font-size:1.1rem; '
        'color:#a855f7; font-weight:600;">800m / 1500m</div>',
        unsafe_allow_html=True,
    )

    today = date.today()
    phase = phase_for(today)
    next_info = days_until_next_phase(today)

    with ui.card("phase"):
        ui.card_label("Aktuelle Saisonphase")
        if phase:
            total_days = (phase["end"] - phase["start"]).days or 1
            done_days = min(total_days, (today - phase["start"]).days)
            pct = max(0, min(100, round(done_days / total_days * 100)))
            st.markdown(
                f'<div style="font-size:1.4rem; font-weight:700; color:#0ca30c;">{phase["name"]}</div>',
                unsafe_allow_html=True,
            )
            st.progress(pct / 100, text=f"bis {phase['end'].isoformat()}")
        else:
            st.info("Kein Phasenintervall fuer heute definiert - config.py pruefen.")
        if next_info:
            next_phase, days_left = next_info
            st.caption(f"Naechste Phase: {next_phase['name']} in {days_left} Tagen ({next_phase['start'].isoformat()})")

    week_start, week_end = weekly_training.week_bounds(today)
    week_activities = _load_week_activities(week_start, week_end)
    summary = weekly_training.weekly_summary(week_activities)
    by_day = weekly_training.group_by_day(week_activities, week_start)
    totals = weekly_training.day_totals(by_day)
    highlighted = weekly_training.highlight_day(totals)

    with ui.card("weekly_training"):
        ui.card_label(f"Weekly Training ({week_start.strftime('%d.%m.')} - {week_end.strftime('%d.%m.')})")

        wt1, wt2, wt3 = st.columns(3)
        with wt1:
            ui.stat(f"{summary['running_km']:.1f} km", "Laufkilometer gesamt", "#a855f7")
        with wt2:
            ui.stat(weekly_training.format_duration(summary["cross_s"]), "Cross-Training gesamt")
        with wt3:
            ui.stat(weekly_training.format_duration(summary["strength_s"]), "Kraft gesamt")

        st.markdown("<div style='margin-top:0.8rem'></div>", unsafe_allow_html=True)

        for i in range(7):
            d = week_start + timedelta(days=i)
            acts = by_day[d]
            is_highlight = d == highlighted
            bg = "#a855f7" if is_highlight else "#1e232e"
            text_color = "#ffffff" if is_highlight else "#e8e7e2"
            sub_color = "rgba(255,255,255,0.85)" if is_highlight else "#898781"

            if acts:
                lines_html = "".join(
                    f'<div style="font-size:0.78rem; color:{sub_color}; margin-top:0.15rem;">'
                    f'{weekly_training.format_activity_line(a)}</div>'
                    for a in acts
                )
                total_label = weekly_training.format_day_total(totals[d])
            else:
                lines_html = ""
                total_label = "Rest"
                bg, text_color, sub_color = "#161a22", "#6b6a66", "#6b6a66"

            st.markdown(
                f'<div style="background:{bg}; border-radius:8px; padding:0.55rem 0.9rem; margin-bottom:0.4rem;">'
                f'<div style="display:flex; justify-content:space-between; align-items:baseline;">'
                f'<div style="font-weight:700; font-size:0.85rem; color:{text_color};">'
                f'{WEEKDAY_NAMES_SHORT[i]} <span style="font-weight:400; font-size:0.72rem; opacity:0.75;">'
                f'{d.strftime("%d.%m.")}</span></div>'
                f'<div style="font-weight:800; font-size:1rem; color:{text_color};">{total_label}</div>'
                f'</div>{lines_html}</div>',
                unsafe_allow_html=True,
            )

        st.caption("Aktivitaetsnamen/Distanzen 1:1 aus dem Aktivitaets-Sync uebernommen - "
                   "Kategorisierung nach Aktivitaetstyp (Laufen/Cross-Training/Kraft), "
                   "keine manuelle Eingabe noetig.")

    col1, col2 = st.columns(2)
    with col1:
        with ui.card("pbs"):
            ui.card_label("Personal Bests")
            pb_cols = st.columns(len(PERSONAL_BESTS))
            for pcol, (distance, seconds) in zip(pb_cols, PERSONAL_BESTS.items()):
                m, s = divmod(seconds, 60)
                time_str = f"{int(m)}:{s:05.2f}" if s % 1 else f"{int(m)}:{int(s):02d}"
                with pcol:
                    st.markdown(
                        f'<div style="text-align:center; font-size:1.3rem;">{DISTANCE_ICONS.get(distance, "🏃")}</div>'
                        f'<div style="text-align:center; font-size:0.75rem; color:#898781;">{distance}</div>'
                        f'<div style="text-align:center; font-size:0.95rem; font-weight:700; white-space:nowrap;">{time_str}</div>',
                        unsafe_allow_html=True,
                    )

        with ui.card("targetpaces"):
            ui.card_label("Zielpaces (aus Bestzeiten abgeleitet)")
            paces = target_paces.target_paces()
            tp1, tp2 = st.columns(2)
            with tp1:
                ui.stat(f"{paces['threshold_pace_per_km']}/km", "Schwellenpace", "#a855f7")
            with tp2:
                ui.stat(f"{paces['easy_pace_range_per_km']}/km", "Easy-Pace", "#a855f7")
            st.caption(paces["model"])
            st.caption(paces["reference"])

    with col2:
        with ui.card("career"):
            ui.card_label("Laufbahn")
            years_training = round((today - ATHLETE_PROFILE["training_since"]).days / 365.25, 1)
            ui.stat(ATHLETE_PROFILE["training_since"].strftime("%b %Y"), f"Trainiert seit ({years_training} Jahre)")
            st.markdown(f"[World-Athletics-Profil]({ATHLETE_PROFILE['world_athletics_url']})")

        with ui.card("macrocycle"):
            ui.card_label("Makrozyklus")
            today_phase = phase_for(today)
            if today_phase:
                st.markdown(
                    f'<div style="font-size:1.2rem; font-weight:700; color:#0ca30c;">{today_phase["name"]}</div>',
                    unsafe_allow_html=True,
                )
            season_start = SEASON_PHASES[0]["start"]
            season_end = SEASON_PHASES[-1]["end"]
            season_total = (season_end - season_start).days or 1
            season_done = max(0, min(season_total, (today - season_start).days))
            st.progress(
                max(0, min(100, round(season_done / season_total * 100))) / 100,
                text=f"{season_start.isoformat()} - {season_end.isoformat()}",
            )
            for p in SEASON_PHASES:
                is_current = p["start"] <= today <= p["end"]
                marker = "🟢" if is_current else "⚪"
                weight = "700" if is_current else "400"
                st.markdown(
                    f'<div style="font-size:0.85rem; font-weight:{weight}; margin-top:0.2rem;">'
                    f'{marker} {p["name"]} <span style="color:#898781;">'
                    f'({p["start"].isoformat()} - {p["end"].isoformat()})</span></div>',
                    unsafe_allow_html=True,
                )

    st.markdown(
        """
Navigiere ueber die Seitenleiste:
- **Training Log** - manuelle Trainingseintraege (RPE, Laktat, Schlaf, Verletzungen, Kategorisierung, Einheiten-Einschaetzung)
- **COROS Import** - Aktivitaeten-Sync bzw. .FIT-Datei-Upload
- **Analyse Dashboard** - Trainingsbereitschaft-Score, Belastungssteuerung, Trainingsintensitaetsverteilung

Die Literatur-Suche ist nicht mehr in der Seitenleiste gelistet, bleibt aber unter
`/Literatur` erreichbar.
"""
    )

    with st.expander("🔧 Diagnose: Datenbank-Verbindung"):
        from tracking.config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER

        st.caption(
            "Zeigt, welche Werte config.py tatsaechlich aufgeloest hat (st.secrets zuerst, "
            "sonst .env/Umgebungsvariable-Fallback) - Passwort nur als Laenge, nie im Klartext."
        )
        st.code(
            f"db_host = {DB_HOST!r}\n"
            f"db_port = {DB_PORT!r}\n"
            f"db_name = {DB_NAME!r}\n"
            f"db_user = {DB_USER!r}\n"
            f"db_password = {'(gesetzt, ' + str(len(DB_PASSWORD)) + ' Zeichen)' if DB_PASSWORD else '(LEER - Fallback-Default!)'}",
            language="text",
        )

        try:
            from tracking.db import connect

            with connect() as conn:
                info = conn.execute(
                    "SELECT current_database() AS db, current_user AS usr, inet_server_addr()::text AS addr"
                ).fetchone()
                st.success(f"Verbunden als `{info['usr']}` auf Datenbank `{info['db']}` (Server: {info['addr']})")

                for table in ("activities", "entries", "competitions"):
                    n = conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
                    st.write(f"- `{table}`: **{n}** Zeilen")

                tables = conn.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
                    "ORDER BY table_name"
                ).fetchall()
                st.caption(f"Tabellen im public-Schema: {', '.join(t['table_name'] for t in tables) or '(keine)'}")
        except Exception as e:
            st.error(f"Verbindungsfehler: {type(e).__name__}: {e}")


# inject_theme_css() und der Sidebar-Kopf/-Fuss laufen bei JEDEM Seitenaufruf, nicht
# nur auf Home - Home.py ist der Einstiegspunkt, der bei jeder Navigation ausgefuehrt
# wird, bevor die jeweils ausgewaehlte Seite per pg.run() rendert. Damit gilt das
# Karten-CSS und die Sidebar-Optik automatisch auch fuer Training Log/Analyse
# Dashboard, sobald die dort in Phase B/C eigene Karten nutzen.
ui.inject_theme_css()

with st.sidebar:
    st.markdown(
        ui.sidebar_portrait_html(ui.ASSETS_DIR / "portrait.jpg", "Liane Gardeweg", "800m / 1500m"),
        unsafe_allow_html=True,
    )

pg = st.navigation([
    st.Page(render_home, title="Home", icon="🏃", default=True, url_path=""),
    st.Page("pages/1_Literatur.py", title="Literatur", icon="📚",
            url_path="Literatur", visibility="hidden"),
    st.Page("pages/2_Training_Log.py", title="Training Log", icon="📝",
            url_path="Training_Log"),
    st.Page("pages/3_Coros_Import.py", title="COROS Import", icon="⌚",
            url_path="Coros_Import"),
    st.Page("pages/4_Analyse_Dashboard.py", title="Analyse Dashboard", icon="📊",
            url_path="Analyse_Dashboard"),
    st.Page("pages/5_Kalender.py", title="Kalender", icon="📅",
            url_path="Kalender"),
    st.Page("pages/6_Kraft.py", title="Kraft", icon="💪",
            url_path="Kraft"),
])

with st.sidebar:
    st.markdown(
        ui.sidebar_action_photo_html(ui.ASSETS_DIR / "sidebar_action.jpg"),
        unsafe_allow_html=True,
    )

pg.run()
