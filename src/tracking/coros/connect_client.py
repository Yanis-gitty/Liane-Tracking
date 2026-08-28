"""COROS-Training-Hub-Anbindung ueber das inoffizielle corosexport-Paket (COROS hat kein
oeffentliches API - siehe https://github.com/rbettermann/corosexport). Import-Pfade und
Funktionssignaturen wurden gegen die tatsaechlich installierte Bibliothek verifiziert
(pip install corosexport, inspect.signature) - nicht nur aus der Doku uebernommen.

ZWEI BEKANNTE BUGS in corosexport (per Quellcode-Analyse + Live-Test mit echtem Account
gefunden, siehe Commit-Historie fuer die volle Herleitung):

1. CorosClient.get_activities()/.download_activity_file() reichen den eigenen `timeout`-
   Konstruktorparameter NIE an die requests-Aufrufe durch -> ohne Timeout kann ein
   einzelner HTTP-Call bei ausbleibender COROS-Antwort fuer immer haengen. Fix: Session
   der Client-Instanz wird nach dem Login gepatcht, um REQUEST_TIMEOUT_S zu erzwingen.

2. ActivityType kennt nur 14 von COROS' geschaetzt 100+ numerischen Sporttyp-Codes
   (_SPORT_TYPE_MAP in corosexport.models) - alles Unbekannte wird verlustbehaftet zu
   OTHER, wofuer .to_sport_type() None liefert. download_activity_file() baut daraus
   einen Request OHNE sportType-Parameter, was beim COROS-Server vermutlich zum
   Fehlschlag fuehrt (bei einer 70%-Fehlerquote im ersten Testlauf mit ~586 Aktivitaeten
   der wahrscheinlichste Haupttreiber). Zusaetzlich hat download_activity_file() einen
   echten Absturzpfad: kommt die Antwort direkt binaer statt als JSON-Wrapper mit
   fileUrl zurueck, referenziert der Code eine nie definierte Variable (NameError).
   Fix: wir fragen die Aktivitaetenliste/den Download selbst per rohem HTTP-Call ab
   (_fetch_raw_activities/_download_raw unten, ueber dieselbe authentifizierte Session),
   behalten dabei den ROHEN COROS-sportType-Code statt ihn verlustbehaftet ueber
   ActivityType zu drehen, und behandeln beide Response-Formen (JSON-Wrapper vs. direkt
   binaer) korrekt.

Anders als Garmin/garth cached corosexport (Stand jetzt) keinen Session-Token dauerhaft auf
der Platte - Login ist einmal pro Streamlit-Prozess noetig, nicht ueber Neustarts hinweg
gecacht wie beim frueheren Garmin-Connect-Client.

CorosClient hat KEIN region-Argument, nur base_url (Default: https://teameuapi.coros.com,
passt fuer die meisten europaeischen COROS-Accounts inkl. trainingeu.coros.com).
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from corosexport.client import CorosClient
from corosexport.models import ActivitySummary

from tracking.garmin import fit_import, store

REQUEST_TIMEOUT_S = 30
FIT_FILE_TYPE_CODE = 4  # corosexport.models._FILE_TYPE_MAP[4] == "fit"

_client: CorosClient | None = None


@dataclass
class _RawActivity:
    activity_id: str
    name: str
    raw_sport_type: int
    start_time: datetime


@dataclass
class SyncError:
    activity_id: str
    name: str
    raw_sport_type: int
    start_time: str
    error_type: str
    error_message: str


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
    """Nur fuer Anzeige-Zwecke - nutzt corosexports eigene (verlustbehaftete) Methode,
    da hier nur Name/Distanz gezeigt werden, kein Download stattfindet."""
    if _client is None:
        raise RuntimeError("Nicht mit COROS Training Hub verbunden - erst login() aufrufen.")
    return _client.get_activities(limit=limit)


def _auth_headers() -> dict:
    return {
        "accesstoken": _client.accesstoken,
        "yfheader": f'{{"userId":"{_client.user_id}"}}',
    }


def _fetch_raw_activities(limit: int) -> list[_RawActivity]:
    """Wie CorosClient.get_activities(), aber mit dem ROHEN sportType-Code statt der
    verlustbehafteten ActivityType-Konvertierung - siehe Modul-Docstring, Bug 2."""
    limit = min(limit, 200)
    headers = _auth_headers()
    params = {"size": limit, "pageNumber": 1, "modeList": ""}

    resp = _client.session.get(
        _client.activities_endpoint, params=params, headers=headers, timeout=REQUEST_TIMEOUT_S
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("result") != "0000":
        raise RuntimeError(f"COROS-API-Fehler beim Abruf der Aktivitaetenliste: {data.get('message')}")

    payload = data.get("data", {})
    raw_list = list(payload.get("dataList", []))
    total_pages = payload.get("totalPage", 1)
    for page in range(2, total_pages + 1):
        if len(raw_list) >= limit:
            break
        params["pageNumber"] = page
        resp = _client.session.get(
            _client.activities_endpoint, params=params, headers=headers, timeout=REQUEST_TIMEOUT_S
        )
        resp.raise_for_status()
        page_data = resp.json()
        if page_data.get("result") != "0000":
            break
        raw_list.extend(page_data.get("data", {}).get("dataList", []))

    out = []
    for act in raw_list[:limit]:
        try:
            out.append(_RawActivity(
                activity_id=str(act["labelId"]),
                name=act.get("name", "Unnamed"),
                raw_sport_type=int(act.get("sportType", 0)),
                start_time=datetime.fromtimestamp(act["startTime"]),
            ))
        except (KeyError, ValueError, TypeError):
            continue
    return out


def _download_raw(act: _RawActivity, output_path: Path) -> None:
    """Wie CorosClient.download_activity_file(), aber mit dem rohen sportType-Code
    (statt der oft-None-liefernden ActivityType.to_sport_type()-Konvertierung) und
    korrekter Behandlung beider Response-Formen - siehe Modul-Docstring, Bug 2."""
    headers = _auth_headers()
    params = {"labelId": act.activity_id, "sportType": act.raw_sport_type, "fileType": FIT_FILE_TYPE_CODE}

    resp = _client.session.get(
        _client.download_endpoint, params=params, headers=headers, timeout=REQUEST_TIMEOUT_S
    )
    resp.raise_for_status()

    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type:
        data = resp.json()
        if data.get("result") != "0000":
            raise RuntimeError(f"COROS-API-Fehler: {data.get('message')}")
        file_url = data.get("data", {}).get("fileUrl")
        if not file_url:
            raise RuntimeError(
                "Keine fileUrl in der Antwort - vermutlich eine Aktivitaet ohne "
                "aufgezeichnete .FIT-Datei (z.B. manuell im Training Hub angelegt)."
            )
        file_resp = _client.session.get(file_url, timeout=REQUEST_TIMEOUT_S)
        file_resp.raise_for_status()
        output_path.write_bytes(file_resp.content)
    else:
        # Direkt binaere Antwort - der urspruengliche corosexport-Code geht hier von
        # einem JSON-Wrapper aus und crasht mit NameError (siehe Modul-Docstring, Bug 2).
        output_path.write_bytes(resp.content)


def sync_new_activities(
    backup_dir: Path,
    limit: int = 100,
    on_progress: Callable[[int, int, str], None] | None = None,
) -> tuple[int, int, list[SyncError]]:
    """Laedt die letzten `limit` Aktivitaeten als .FIT herunter und importiert jede neue
    Datei ueber den bestehenden, geraeteunabhaengigen fit_import-Parser in die gemeinsame
    DB (store.upsert_activity ist idempotent - ein erneuter Sync-Lauf ist gefahrlos).
    Ruft `on_progress(index, total, activity_name)` nach jeder Aktivitaet auf, falls
    gesetzt. Gibt (importiert, fehlgeschlagen, Fehlerliste) zurueck - eine einzelne
    fehlerhafte Aktivitaet stoppt dank Try/Except pro Aktivitaet nicht den Rest.
    Schreibt zusaetzlich backup_dir/sync_errors.json fuer die Nachanalyse.
    """
    if _client is None:
        raise RuntimeError("Nicht mit COROS Training Hub verbunden - erst login() aufrufen.")

    backup_dir.mkdir(parents=True, exist_ok=True)

    activities = _fetch_raw_activities(limit)
    total = len(activities)

    imported, failed = 0, 0
    errors: list[SyncError] = []
    with store.connect() as conn:
        for i, act in enumerate(activities, start=1):
            if on_progress:
                on_progress(i, total, act.name)
            fit_path = backup_dir / f"{act.activity_id}.fit"
            try:
                if not fit_path.exists():
                    _download_raw(act, fit_path)
                activity = fit_import.import_fit_file(fit_path)
                activity.source = "coros_connect"
                store.upsert_activity(conn, activity)
                imported += 1
            except Exception as exc:  # noqa: BLE001 - eine fehlgeschlagene Aktivitaet soll den Rest nicht stoppen
                failed += 1
                try:
                    # Windows kann die Datei kurz sperren (z.B. fitparse haelt bei einem
                    # Parse-Fehler den Handle noch, oder Defender scannt sie gerade) -
                    # ein fehlgeschlagenes Aufraeumen darf den restlichen Sync nicht
                    # abreissen, siehe Modul-Commit-Historie (WinError 32).
                    fit_path.unlink(missing_ok=True)
                except OSError:
                    pass
                errors.append(SyncError(
                    activity_id=act.activity_id,
                    name=act.name,
                    raw_sport_type=act.raw_sport_type,
                    start_time=act.start_time.isoformat(),
                    error_type=type(exc).__name__,
                    error_message=str(exc)[:300],
                ))

    try:
        (backup_dir / "sync_errors.json").write_text(
            json.dumps([asdict(e) for e in errors], indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        pass  # Log-Datei ist nur eine Nachanalyse-Hilfe, darf das erfolgreiche Sync-Ergebnis nicht gefaehrden
    return imported, failed, errors
