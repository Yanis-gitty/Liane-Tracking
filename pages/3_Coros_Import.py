import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import tempfile

import streamlit as st

from tracking.config import DATA_DIR
from tracking.coros import connect_client, wellness_client
from tracking.garmin import daily_metrics_store, fit_import, store

st.set_page_config(page_title="COROS Import", page_icon="⌚", layout="wide")
st.title("COROS Import")

store.init_db()
daily_metrics_store.init_db()

COROS_BACKUP_DIR = DATA_DIR / "coros_backup"

tab_sync, tab_wellness, tab_fit = st.tabs(
    ["COROS Training Hub Sync", "Ruhepuls / HRV / Schlaf", ".FIT-Datei-Upload"]
)

with tab_sync:
    st.caption("Nutzt das inoffizielle corosexport-Paket (COROS hat kein oeffentliches API) - "
               "ungetestet gegen einen echten Account, bei Fehlern bitte melden. Anders als beim "
               "frueheren Garmin-Client wird kein Session-Token dauerhaft gecacht: Login ist "
               "einmal pro App-Neustart noetig. Ruhepuls/HRV/Schlaf gibt es im Tab "
               "'Ruhepuls / HRV / Schlaf' (separater Login, separate Bibliothek) - alternativ "
               "weiterhin die manuelle Eingabe im Training Log.")

    connected = connect_client.is_connected()

    if not connected:
        st.subheader("Mit COROS Training Hub verbinden")
        with st.form("coros_login_form"):
            email = st.text_input("COROS-Email")
            password = st.text_input("COROS-Passwort", type="password")
            with st.expander("Erweitert"):
                base_url = st.text_input(
                    "Basis-URL (nur aendern, falls der Standard nicht passt)",
                    value="", placeholder="https://teameuapi.coros.com (Default)",
                )
            submitted = st.form_submit_button("Verbinden")
        if submitted:
            if not email or not password:
                st.error("Email und Passwort werden benoetigt.")
            else:
                try:
                    with st.spinner("Verbinde mit COROS Training Hub..."):
                        connect_client.login(email, password, base_url=base_url or None)
                    st.success("Verbunden!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Login fehlgeschlagen: {exc}")
    else:
        st.success("✅ Mit COROS Training Hub verbunden")
        if st.button("Verbindung trennen"):
            connect_client.disconnect()
            st.rerun()

        sync_limit = st.slider("Anzahl letzter Aktivitaeten", 10, 200, 100, step=10)
        if st.button("Aktivitaeten synchronisieren"):
            progress_bar = st.progress(0.0)
            status = st.empty()

            def _on_progress(i: int, total: int, name: str) -> None:
                progress_bar.progress(i / total if total else 1.0)
                status.caption(f"{i}/{total}: {name}")

            try:
                imported, failed, errors = connect_client.sync_new_activities(
                    COROS_BACKUP_DIR, limit=sync_limit, on_progress=_on_progress
                )
                if failed:
                    st.warning(f"{imported} Aktivitaet(en) importiert, {failed} fehlgeschlagen. "
                               f"Gesamt in der DB: {store.count()}")
                else:
                    st.success(f"{imported} Aktivitaet(en) importiert, {failed} fehlgeschlagen. "
                               f"Gesamt in der DB: {store.count()}")

                if errors:
                    from collections import Counter
                    by_type = Counter(e.error_type for e in errors)
                    by_sport = Counter(e.raw_sport_type for e in errors)
                    st.caption(
                        "Fehler nach Typ: " + ", ".join(f"{k} ({v})" for k, v in by_type.most_common())
                    )
                    st.caption(
                        "Fehler nach rohem COROS-sportType-Code: "
                        + ", ".join(f"{k} ({v})" for k, v in by_sport.most_common())
                    )
                    with st.expander(f"Alle {len(errors)} Fehler im Detail"):
                        st.dataframe(
                            [{"Aktivitaet": e.name, "Datum": e.start_time[:10], "sportType": e.raw_sport_type,
                              "Fehlertyp": e.error_type, "Meldung": e.error_message} for e in errors],
                            width="stretch",
                        )
                    st.caption(f"Vollstaendiges Log auch unter `{COROS_BACKUP_DIR / 'sync_errors.json'}`.")
            except Exception as exc:
                st.error(f"Sync fehlgeschlagen: {exc}")

with tab_wellness:
    st.caption("Nutzt das inoffizielle coros-mcp-Paket (separat vom Aktivitaeten-Sync oben, "
               "eigener Login gegen denselben Account) - ebenfalls ungetestet gegen einen echten "
               "Account.")

    st.subheader("Ruhepuls / HRV / Trainingslast")
    st.caption("Web-Login, laut Doku ohne bekanntes Nebenwirkungsrisiko.")
    if not wellness_client.is_web_connected():
        with st.form("coros_wellness_login_form"):
            w_email = st.text_input("COROS-Email", key="wellness_email")
            w_password = st.text_input("COROS-Passwort", type="password", key="wellness_password")
            w_region = st.selectbox("Region", ["eu", "us"], index=0, key="wellness_region")
            w_submitted = st.form_submit_button("Verbinden")
        if w_submitted:
            if not w_email or not w_password:
                st.error("Email und Passwort werden benoetigt.")
            else:
                try:
                    with st.spinner("Verbinde..."):
                        wellness_client.login_web(w_email, w_password, region=w_region)
                    st.success("Verbunden!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Login fehlgeschlagen: {exc}")
    else:
        st.success("✅ Verbunden (Web-API)")
        days_back_rhr = st.slider("Zeitraum (Tage)", 7, 90, 30, key="rhr_days_back")
        if st.button("Ruhepuls/HRV synchronisieren"):
            try:
                with st.spinner("Lade Ruhepuls/HRV..."):
                    saved = wellness_client.sync_daily_records(days_back_rhr)
                st.success(f"{saved} Tag(e) synchronisiert.")
            except Exception as exc:
                st.error(f"Sync fehlgeschlagen: {exc}")

    st.divider()
    st.subheader("Schlafdaten")
    st.warning("⚠️ Laut coros-mcp-Doku kann der erste Schlafdaten-Abruf das bestehende "
               "COROS-Handy-App-Login trennen (separater 'mobiler' Login, unabhaengig vom "
               "Web-Login oben). Nur auf ausdruecklichen Wunsch nutzen.")
    if not wellness_client.is_mobile_connected():
        with st.form("coros_sleep_login_form"):
            s_email = st.text_input("COROS-Email", key="sleep_email")
            s_password = st.text_input("COROS-Passwort", type="password", key="sleep_password")
            s_region = st.selectbox("Region", ["eu", "us"], index=0, key="sleep_region")
            s_submitted = st.form_submit_button("Mobilen Login fuer Schlafdaten starten")
        if s_submitted:
            if not s_email or not s_password:
                st.error("Email und Passwort werden benoetigt.")
            else:
                try:
                    with st.spinner("Verbinde (mobil)..."):
                        wellness_client.login_for_sleep(s_email, s_password, region=s_region)
                    st.success("Verbunden!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Login fehlgeschlagen: {exc}")
    else:
        st.success("✅ Verbunden (mobile API)")
        days_back_sleep = st.slider("Zeitraum (Tage)", 7, 90, 30, key="sleep_days_back")
        if st.button("Schlafdaten synchronisieren"):
            try:
                with st.spinner("Lade Schlafdaten..."):
                    saved = wellness_client.sync_sleep(days_back_sleep)
                st.success(f"{saved} Nacht/Naechte synchronisiert.")
            except Exception as exc:
                st.error(f"Sync fehlgeschlagen: {exc}")

with tab_fit:
    st.caption("Fallback ohne Login: .FIT-Datei manuell aus COROS Training Hub exportieren und "
               "hier hochladen (funktioniert unabhaengig vom Sync-Tab oben).")
    uploaded = st.file_uploader("FIT-Datei", type=["fit"])
    if uploaded:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".fit") as tmp:
            tmp.write(uploaded.getvalue())
            tmp_path = Path(tmp.name)
        try:
            activity = fit_import.import_fit_file(tmp_path)
            st.session_state["last_activity"] = activity
            with store.connect() as conn:
                _, inserted = store.upsert_activity(conn, activity)
            intervals = activity.detect_intervals()
            st.success(f"Importiert & {'gespeichert' if inserted else 'aktualisiert'}: "
                       f"{activity.activity_type}, {activity.distance_m/1000:.2f} km, "
                       f"{activity.duration_s/60:.0f} min")
            st.write({
                "avg_hr": activity.avg_hr,
                "max_hr": activity.max_hr,
                "elevation_gain_m": activity.elevation_gain_m,
                "laps": len(activity.laps),
                "hr_samples": len(activity.samples),
                "erkannte_intervall_laps": len(intervals),
            })
        except Exception as exc:
            st.error(f"FIT-Import fehlgeschlagen: {exc}")
        finally:
            tmp_path.unlink(missing_ok=True)

st.divider()
st.caption(f"Aktivitaeten insgesamt in der Datenbank: {store.count()}.")
