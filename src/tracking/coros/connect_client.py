"""COROS-Training-Hub-Anbindung ueber das inoffizielle corosexport-Paket (COROS hat kein
oeffentliches API - siehe https://github.com/rbettermann/corosexport). UNGETESTET gegen
einen echten COROS-Account: Klassen-/Methodennamen stammen aus der corosexport-Doku, nicht
aus einem eigenen Testlauf - bei Login-/Sync-Fehlern zuerst pruefen, ob sich die (inoffizielle,
jederzeit aenderbare) corosexport-API seit dem Schreiben dieses Moduls geaendert hat.

Anders als Garmin/garth cached corosexport (Stand jetzt) keinen Session-Token dauerhaft auf
der Platte - Login ist einmal pro Streamlit-Prozess noetig, nicht ueber Neustarts hinweg
gecacht wie beim frueheren Garmin-Connect-Client.

trainingeu.coros.com (EU-Region) ist bei corosexport der Default - fuer die meisten
europaeischen COROS-Accounts sollte region="eu" (Standardwert) passen.
"""

from pathlib import Path

from corosexport import BackupManager, CorosClient
from corosexport.models import ExportFormat

from tracking.garmin import fit_import, store

_client: CorosClient | None = None


def is_connected() -> bool:
    return _client is not None


def login(email: str, password: str, region: str = "eu") -> None:
    """Interaktiver Login (z.B. aus einem Streamlit-Formular). Passwort wird nur fuer
    diesen Aufruf verwendet, nicht gespeichert - siehe Modul-Docstring zum fehlenden
    Token-Cache (im Unterschied zum frueheren Garmin-Client)."""
    global _client
    client = CorosClient(email=email, password=password, region=region)
    client.authenticate()
    _client = client


def disconnect() -> None:
    global _client
    _client = None


def list_recent_activities(limit: int = 50) -> list:
    if _client is None:
        raise RuntimeError("Nicht mit COROS Training Hub verbunden - erst login() aufrufen.")
    return _client.get_activities(limit=limit)


def sync_new_activities(backup_dir: Path) -> tuple[int, int]:
    """Laedt neue Aktivitaeten als .FIT herunter (BackupManager, inkrementell ueber
    backup_dir/.corosexport_state.json) und importiert jede neu heruntergeladene Datei
    ueber den bestehenden, geraeteunabhaengigen fit_import-Parser in die gemeinsame DB.
    Gibt (importiert, fehlgeschlagen) zurueck.
    """
    if _client is None:
        raise RuntimeError("Nicht mit COROS Training Hub verbunden - erst login() aufrufen.")

    backup_dir.mkdir(parents=True, exist_ok=True)
    existing_before = {p.name for p in backup_dir.glob("*.fit")}

    backup_manager = BackupManager(client=_client, backup_dir=backup_dir, formats=[ExportFormat.FIT])
    backup_manager.run_backup()

    new_files = [p for p in backup_dir.glob("*.fit") if p.name not in existing_before]

    imported, failed = 0, 0
    with store.connect() as conn:
        for fit_path in new_files:
            try:
                activity = fit_import.import_fit_file(fit_path)
                activity.source = "coros_connect"
                store.upsert_activity(conn, activity)
                imported += 1
            except Exception:  # noqa: BLE001 - eine fehlgeschlagene Datei soll den Rest nicht stoppen
                failed += 1
    return imported, failed
