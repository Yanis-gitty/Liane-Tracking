import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import tempfile

import streamlit as st

from tracking.config import DATA_DIR
from tracking.coros import connect_client
from tracking.garmin import fit_import, store

st.set_page_config(page_title="COROS Import", page_icon="⌚", layout="wide")
st.title("COROS Import")

store.init_db()

COROS_BACKUP_DIR = DATA_DIR / "coros_backup"

tab_sync, tab_fit = st.tabs(["COROS Training Hub Sync", ".FIT-Datei-Upload"])

with tab_sync:
    st.caption("Nutzt das inoffizielle corosexport-Paket (COROS hat kein oeffentliches API) - "
               "ungetestet gegen einen echten Account, bei Fehlern bitte melden. Anders als beim "
               "frueheren Garmin-Client wird kein Session-Token dauerhaft gecacht: Login ist "
               "einmal pro App-Neustart noetig. Tägliche Wellness-Werte (Ruhepuls/Schlaf) liefert "
               "COROS hierueber nicht - dafuer bitte die manuelle Eingabe im Training Log nutzen.")

    connected = connect_client.is_connected()

    if not connected:
        st.subheader("Mit COROS Training Hub verbinden")
        with st.form("coros_login_form"):
            email = st.text_input("COROS-Email")
            password = st.text_input("COROS-Passwort", type="password")
            region = st.selectbox("Region", ["eu", "us"], index=0)
            submitted = st.form_submit_button("Verbinden")
        if submitted:
            if not email or not password:
                st.error("Email und Passwort werden benoetigt.")
            else:
                try:
                    with st.spinner("Verbinde mit COROS Training Hub..."):
                        connect_client.login(email, password, region=region)
                    st.success("Verbunden!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Login fehlgeschlagen: {exc}")
    else:
        st.success("✅ Mit COROS Training Hub verbunden")
        if st.button("Verbindung trennen"):
            connect_client.disconnect()
            st.rerun()

        if st.button("Neue Aktivitaeten synchronisieren"):
            try:
                with st.spinner("Lade neue Aktivitaeten von COROS Training Hub..."):
                    imported, failed = connect_client.sync_new_activities(COROS_BACKUP_DIR)
                st.success(f"{imported} Aktivitaet(en) importiert, {failed} fehlgeschlagen. "
                           f"Gesamt in der DB: {store.count()}")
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
