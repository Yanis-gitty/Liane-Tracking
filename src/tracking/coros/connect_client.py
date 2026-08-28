"""COROS-Training-Hub-Anbindung ueber das inoffizielle corosexport-Paket (COROS hat kein
oeffentliches API - siehe https://github.com/rbettermann/corosexport). Import-Pfade und
Funktionssignaturen wurden gegen die tatsaechlich installierte Bibliothek verifiziert
(pip install corosexport, inspect.signature) - nicht nur aus der Doku uebernommen.

BEKANNTER BUG in corosexport (Stand jetzt, verifiziert per Testlauf): CorosClient.get_activities()
und .download_activity_file() reichen den eigenen `timeout`-Konstruktorparameter NIE an die
requests-Aufrufe durch - ohne Timeout kann ein einzelner HTTP-Call bei einer ausbleibenden
COROS-Antwort fuer immer haengen (requests hat sonst KEIN Default-Timeout). Deshalb patchen wir
hier die Session der Client-Instanz direkt, statt uns auf den (wirkungslosen) Konstruktor-Parameter
zu verlassen. Aus demselben Grund nutzen wir CorosClient.get_activities()/.download_activity_file()
direkt statt der BackupManager-Blackbox - das gibt uns Kontrolle ueber Limit, Fortschritt und
Fehler pro Einzelaktivitaet (eine haengende/fehlerhafte Aktivitaet darf den Rest nicht blockieren).

Anders als Garmin/garth cached corosexport (Stand jetzt) keinen Session-Token dauerhaft auf
der Platte - Login ist einmal pro Streamlit-Prozess noetig, nicht ueber Neustarts hinweg
gecacht wie beim frueheren Garmin-Connect-Client.

CorosClient hat KEIN region-Argument, nur base_url (Default: https://teameuapi.coros.com,
passt fuer die meisten europaeischen COROS-Accounts inkl. trainingeu.coros.com).
"""

from collections.abc import Callable, Iterator
from pathlib import Path

from corosexport.client import CorosClient
from corosexport.models import ActivitySummary, ExportFormat

from tracking.garmin import fit_import, store

REQUEST_TIMEOUT_S = 30

_client: CorosClient | None = None


def _patch_session_timeout(client: CorosClient) -> None:
    """Erzwingt REQUEST_TIMEOUT_S auf jedem Request dieser Session-Instanz - siehe
    Modul-Docstring, corosexports eigener timeout-Parameter wird intern nicht genutzt."""
    original_request = client.session.request

    def _request_with_timeout(method, url, **kwargs):
        kwargs.setdefault("timeout", REQUEST_TIMEOUT_S)
        return original_request(method, url, **kwargs)

    client.session.request = _request_with_timeout


def is_connected() -> bool:
    return _client is not None


def login(email: str, password: str, base_url: str | None = None) -> None:
    """Interaktiver Login (z.B. aus einem Streamlit-Formular). Passwort wird nur fuer
    diesen Aufruf verwendet, nicht gespeichert - siehe Modul-Docstring zum fehlenden
    Token-Cache (im Unterschied zum frueheren Garmin-Client). base_url=None nutzt
    corosexports EU-Default."""
    global _client
    kwargs = {"base_url": base_url} if base_url else {}
    client = CorosClient(email=email, password=password, **kwargs)
    _patch_session_timeout(client)
    client.authenticate()
    _client = client


def disconnect() -> None:
    global _client
    _client = None


def list_recent_activities(limit: int = 50) -> list[ActivitySummary]:
    if _client is None:
        raise RuntimeError("Nicht mit COROS Training Hub verbunden - erst login() aufrufen.")
    return _client.get_activities(limit=limit)


def sync_new_activities(
    backup_dir: Path,
    limit: int = 100,
    on_progress: Callable[[int, int, str], None] | None = None,
) -> tuple[int, int]:
    """Laedt die letzten `limit` Aktivitaeten als .FIT herunter und importiert jede neue
    Datei ueber den bestehenden, geraeteunabhaengigen fit_import-Parser in die gemeinsame
    DB (store.upsert_activity ist idempotent - bereits importierte externe IDs werden
    aktualisiert statt dupliziert, ein erneuter Sync-Lauf ist also gefahrlos). Ruft
    `on_progress(index, total, activity_name)` nach jeder Aktivitaet auf, falls gesetzt.
    Gibt (importiert, fehlgeschlagen) zurueck - eine einzelne haengende/fehlerhafte
    Aktivitaet (Timeout, unbekannter Sport-Typ, o.ae.) stoppt dank REQUEST_TIMEOUT_S und
    Try/Except pro Aktivitaet nicht den restlichen Sync.
    """
    if _client is None:
        raise RuntimeError("Nicht mit COROS Training Hub verbunden - erst login() aufrufen.")

    backup_dir.mkdir(parents=True, exist_ok=True)

    activities = _client.get_activities(limit=limit)
    total = len(activities)

    imported, failed = 0, 0
    with store.connect() as conn:
        for i, act in enumerate(activities, start=1):
            if on_progress:
                on_progress(i, total, act.activity_name)
            fit_path = backup_dir / f"{act.activity_id}.fit"
            try:
                if not fit_path.exists():
                    ok = _client.download_activity_file(
                        act.activity_id, act.activity_type, ExportFormat.FIT, str(fit_path)
                    )
                    if not ok:
                        failed += 1
                        continue
                activity = fit_import.import_fit_file(fit_path)
                activity.source = "coros_connect"
                store.upsert_activity(conn, activity)
                imported += 1
            except Exception:  # noqa: BLE001 - eine fehlgeschlagene Aktivitaet soll den Rest nicht stoppen
                failed += 1
    return imported, failed
