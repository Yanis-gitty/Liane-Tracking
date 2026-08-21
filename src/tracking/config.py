import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"

load_dotenv(ROOT_DIR / ".env")


def _get_secret(secrets_key: str, env_key: str, default: str = "") -> str:
    """st.secrets zuerst (Streamlit Community Cloud, oder lokal ueber
    .streamlit/secrets.toml), sonst .env/Umgebungsvariable als Fallback. st.secrets
    wirft ausserhalb eines Streamlit-Runtime-Kontexts oder ohne secrets.toml eine
    Exception - das ist z.B. beim CLI-Skript scripts/run_literature_search.py oder in
    den Sanity-Check-Tests der Fall, daher hier bewusst abgefangen statt vorausgesetzt.
    """
    try:
        import streamlit as st
        if secrets_key in st.secrets:
            return st.secrets[secrets_key]
    except Exception:
        pass
    return os.getenv(env_key, default)


# Zugangsdaten NIE hartkodieren. Bevorzugter Weg: st.secrets (Streamlit Community Cloud
# Dashboard, oder lokal via .streamlit/secrets.toml - siehe .streamlit/secrets.toml.example).
# .env bleibt als Fallback fuer nicht-interaktive/lokale Laeufe ohne Streamlit-Runtime.
COROS_EMAIL = _get_secret("coros_email", "COROS_EMAIL")
COROS_PASSWORD = _get_secret("coros_password", "COROS_PASSWORD")
CONTACT_EMAIL = _get_secret("contact_email", "CONTACT_EMAIL")
WEATHER_LAT = _get_secret("weather_lat", "WEATHER_LAT")
WEATHER_LON = _get_secret("weather_lon", "WEATHER_LON")

# Postgres (Supabase) - persistenter Speicher fuer Trainingsdaten (activities/entries/
# competitions), noetig weil Streamlit Community Cloud kein persistentes Dateisystem
# garantiert (SQLite-Datei wuerde bei jedem Redeploy verloren gehen). literature.db bleibt
# lokales SQLite (reiner Recherche-Cache, unkritisch bei Verlust, einfach neu abrufbar).
DB_HOST = _get_secret("db_host", "DB_HOST")
DB_PORT = _get_secret("db_port", "DB_PORT", "5432")
DB_NAME = _get_secret("db_name", "DB_NAME", "postgres")
DB_USER = _get_secret("db_user", "DB_USER", "postgres")
DB_PASSWORD = _get_secret("db_password", "DB_PASSWORD")

LITERATURE_DB_PATH = DATA_DIR / "literature.db"
TRAINING_DB_PATH = DATA_DIR / "training.db"  # alte SQLite-Datei - dient nur noch als Migrationsquelle

# Personal bests, used to derive interval/tempo target paces (analysis.target_paces).
# Offizielle Zeiten von World Athletics (siehe ATHLETE_PROFILE.world_athletics_url), Stand
# Abruf 2026-08-21. 400m/1000m zusaetzlich zu 800m/1500m aufgenommen, weil sie den Fit
# im genau relevanten Bereich (Intervall-/Tempolauf-Distanzen) verankern statt ihn nur ueber
# 800-5000m zu extrapolieren.
PERSONAL_BESTS = {
    "400m": 62.10,    # 1:02.10, 14.01.2023, Leverkusen (Halle; laut World Athletics "not legal" markiert)
    "800m": 131.11,   # 2:11.11, 28.06.2025, Merksem (BEL)
    "1000m": 175.82,  # 2:55.82, 14.05.2023
    "1500m": 266.81,  # 4:26.81, 10.05.2025, Dortmund
    "5000m": 1071.0,  # 17:51, Strasse, 08.03.2026, Leverkusen
}

# Sportliche Laufbahn/Kontext - fuer die Einordnung von Kennzahlen (grosse Jahr-zu-Jahr-
# Spruenge sind in diesem Trainingsalter normal, nicht wie bei langer Trainingshistorie
# bewerten). first_competitive_season/current_competitive_year/Weltrangliste/Meisterschafts-
# Qualifikationen bewusst weggelassen - auf dem World-Athletics-Profil (Stand 21.08.2026)
# nicht gelistet, hier nicht raten statt erfinden.
ATHLETE_PROFILE = {
    "world_athletics_url": "https://worldathletics.org/athletes/germany/liane-gardeweg-15034613",
    "world_athletics_id": "15034613",
    "training_since": date(2021, 3, 1),
}

# Macrocycle phase boundaries (analysis.macrocycle). Platzhalter-Phasengrenzen (generische
# Mittelstrecken-Jahresplanstruktur ab Projektstart) - an Lianes echten Saisonplan anpassen.
SEASON_PHASES = [
    {"name": "Grundlagenausdauer", "start": date(2026, 8, 21), "end": date(2026, 11, 30)},
    {"name": "Wintertraining (Kraft/Plyo)", "start": date(2026, 12, 1), "end": date(2027, 2, 28)},
    {"name": "Spezifische Vorbereitung", "start": date(2027, 3, 1), "end": date(2027, 4, 30)},
    {"name": "Wettkampfphase", "start": date(2027, 5, 1), "end": date(2027, 9, 30)},
]

# Physiologisches Profil - Basis fuer TID-Zonengrenzen (analysis.tid) und Ampel (analysis.readiness).
# threshold_hr_2 (183bpm) ist der von Liane angegebene Schwellenpuls. threshold_pace_s_per_km
# ist aus zwei Tempolauf-Sessions bei ca. 2.9mmol Laktat abgeleitet (4x2000m 7:58-8:04,
# 8x800m 3:00-3:05) - kein klassischer Laktatstufentest, daher als grobe Naeherung zu lesen.
# threshold_hr_1 (aerobe Schwelle) ist NICHT gemessen - der Wert ist eine grobe Heuristik
# (haeufig zitierte Spanne: LT1 ~15-20bpm unter LT2) und sollte durch einen echten Test
# ersetzt werden, sobald verfuegbar.
PHYSIO_PROFILE = {
    "sex": "f",  # fuer den TRIMP-Geschlechtsfaktor (Banister) - in config.py anpassen falls falsch
    "resting_hr_bpm": 52,
    "max_hr_bpm": 196,
    "threshold_hr_2_bpm": 183,          # Schwellenpuls (anaerob), von Liane angegeben
    "threshold_pace_s_per_km": 240,      # ~4:00 min/km, aus 4x2000m 7:58-8:04 (~2.9mmol) abgeleitet
    "threshold_hr_1_estimate_bpm": 168,  # UNGETESTET - Heuristik (threshold_hr_2 - 15), ersetzen sobald Test vorliegt
    "lactate_production_note": "Noch keine Sprint-/Laktatdiagnostik vorhanden.",
    "tempo_reference_note": (
        "Tempolauf-Referenz bei ca. 2.9mmol Laktat: 4x2000m 7:58-8:04 (~4:00/km), "
        "8x800m 3:00-3:05 (~3:45-3:51/km)."
    ),
}
