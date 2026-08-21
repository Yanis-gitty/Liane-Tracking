"""Gemeinsame Postgres-Verbindung fuer entries/db.py, garmin/store.py und
competitions/db.py (training.db-Ersatz). literature/db.py bleibt separat auf SQLite
(reiner Recherche-Cache, siehe config.py).
"""

from contextlib import contextmanager

import psycopg2
import psycopg2.extras

from tracking.config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER


class _ConnWrapper:
    """Bildet sqlite3.Connection.execute()/.executescript() auf psycopg2 nach (ein Cursor
    pro Aufruf), damit bestehender Code (conn.execute(...).fetchone()/.fetchall()) unveraendert
    weiterfunktioniert. RealDictCursor liefert dict-artige Zeilen wie sqlite3.Row (row["col"]).

    owns_connection=False fuer eine wiederverwendete Session-Verbindung (siehe
    _get_session_raw_connection) - close() darf die zugrunde liegende psycopg2-Verbindung
    dann NICHT schliessen, sie soll ueber mehrere connect()-Aufrufe hinweg leben.
    """

    def __init__(self, conn, owns_connection: bool = True):
        self._conn = conn
        self._owns_connection = owns_connection

    def execute(self, query: str, params=()):
        cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(query, params)
        return cur

    def executescript(self, script: str) -> None:
        cur = self._conn.cursor()
        cur.execute(script)
        cur.close()

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        if self._owns_connection:
            self._conn.close()


def _new_raw_connection():
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        sslmode="require",
        connect_timeout=15,
    )


def _get_session_raw_connection():
    """Liefert eine ueber die Streamlit-Session wiederverwendete psycopg2-Verbindung, oder
    None ausserhalb einer Streamlit-Runtime (Skripte/Tests/Migrationen) - dort bleibt es beim
    bisherigen Verhalten (frische Verbindung pro connect()-Aufruf).

    Grund: Verbindungsaufbau kostet auf manchen Netzwerken 2-3s (siehe Profiling zum
    Training-Log-Ladezeit-Problem, connect_timeout=15 x DNS-Round-Robin macht Timeouts sogar
    ~45s) - eine Seite mit mehreren DB-Aufrufen (init_db, list_activities, list_entries, ...)
    summiert das sonst bei jedem einzelnen Rerun (auch nach simplen Button-Klicks). Eine
    Verbindung pro Browser-Session statt pro Aufruf behebt das, ohne Nebenlaeufigkeitsrisiko
    (Einzelnutzer-App, eine Session = ein Nutzer = kein paralleler Zugriff auf dieselbe rohe
    Verbindung).
    """
    try:
        import streamlit as st
    except ImportError:
        return None
    try:
        if not st.runtime.exists():
            return None
    except Exception:
        return None

    raw = st.session_state.get("_pg_session_conn")
    if raw is not None:
        try:
            with raw.cursor() as cur:
                cur.execute("SELECT 1")
            return raw
        except Exception:
            # Verbindung tot (z.B. Idle-Timeout serverseitig, Netzwerk-Hickup) - verwerfen
            # und unten frisch aufbauen.
            try:
                raw.close()
            except Exception:
                pass
            st.session_state.pop("_pg_session_conn", None)

    raw = _new_raw_connection()
    st.session_state["_pg_session_conn"] = raw
    return raw


@contextmanager
def connect():
    session_raw = _get_session_raw_connection()
    if session_raw is not None:
        raw = session_raw
        owns_connection = False
    else:
        raw = _new_raw_connection()
        owns_connection = True

    conn = _ConnWrapper(raw, owns_connection=owns_connection)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
