"""Taegliche Wellness-Metriken (Ruhepuls/HRV/Schlaf) ueber das inoffizielle coros-mcp-Paket
(github.com/cygnusb/coros-mcp - kein PyPI-Release, siehe requirements.txt fuer den Git-Install).
UNGETESTET gegen einen echten Account - Funktionsnamen/Signaturen stammen aus Doku-Recherche,
nicht aus einem eigenen Testlauf gegen einen echten COROS-Account.

Getrennt vom Aktivitaeten-Sync (connect_client.py, nutzt corosexport) - zwei unabhaengige
inoffizielle Bibliotheken/Logins gegen denselben COROS-Account.

WICHTIG: login_web() (skip_mobile=True) deckt Ruhepuls/HRV/Trainingslast ab und hat laut
Doku kein bekanntes Nebenwirkungsrisiko. login_for_sleep() loest dagegen einen mobilen
Login aus, der laut coros-mcp-Doku das bestehende COROS-Handy-App-Login trennen kann -
deshalb bewusst als separate, explizit zu bestaetigende Aktion (siehe UI in
pages/3_Coros_Import.py), nicht Teil eines generischen Sync-Buttons.
"""

import asyncio
from dataclasses import replace
from datetime import date as date_type
from datetime import timedelta

from coros_mcp.coros_api import fetch_daily_records, fetch_sleep, login, login_mobile

from tracking.garmin import daily_metrics_store
from tracking.garmin.daily_metrics import DailyMetrics

_web_auth = None
_mobile_auth = None


def is_web_connected() -> bool:
    return _web_auth is not None


def is_mobile_connected() -> bool:
    return _mobile_auth is not None


def login_web(email: str, password: str, region: str = "eu") -> None:
    global _web_auth
    _web_auth = asyncio.run(login(email, password, region, skip_mobile=True))


def login_for_sleep(email: str, password: str, region: str = "eu") -> None:
    """Mobiler Login - kann laut coros-mcp-Doku das COROS-Handy-App-Login trennen."""
    global _mobile_auth
    _mobile_auth = asyncio.run(login_mobile(email, password, region))


def _upsert_merged(d: date_type, **updates) -> None:
    """Read-modify-write statt Blind-Upsert: upsert_daily_metrics() ersetzt den ganzen
    Tag (Delete+Insert), ein reiner RHR-Sync wuerde sonst zuvor gespeicherte Schlafdaten
    fuer denselben Tag loeschen (und umgekehrt)."""
    existing = daily_metrics_store.list_daily_metrics(d, d)
    base = existing[0] if existing else DailyMetrics(date=d)
    non_null_updates = {k: v for k, v in updates.items() if v is not None}
    merged = replace(base, source="coros", **non_null_updates)
    daily_metrics_store.upsert_daily_metrics(merged)


def sync_daily_records(days_back: int = 30) -> int:
    """Ruhepuls/HRV der letzten `days_back` Tage - nur Web-Login noetig. Gibt die Anzahl
    gespeicherter Tage zurueck."""
    if _web_auth is None:
        raise RuntimeError("Nicht verbunden - erst login_web() aufrufen.")
    end = date_type.today()
    start = end - timedelta(days=days_back)
    records = asyncio.run(fetch_daily_records(_web_auth, start.isoformat(), end.isoformat()))

    saved = 0
    for r in records:
        _upsert_merged(date_type.fromisoformat(r.date), resting_hr=r.rhr)
        saved += 1
    return saved


def sync_sleep(days_back: int = 30) -> int:
    """Schlafphasen der letzten `days_back` Tage - braucht login_for_sleep() (mobiler
    Login). Gibt die Anzahl gespeicherter Naechte zurueck."""
    if _mobile_auth is None:
        raise RuntimeError("Nicht fuer Schlafdaten verbunden - erst login_for_sleep() aufrufen.")
    end = date_type.today()
    start = end - timedelta(days=days_back)
    records = asyncio.run(fetch_sleep(_mobile_auth, start.isoformat(), end.isoformat()))

    saved = 0
    for r in records:
        phases = r.phases
        _upsert_merged(
            date_type.fromisoformat(r.date),
            total_sleep_s=r.total_duration_minutes * 60 if r.total_duration_minutes is not None else None,
            deep_sleep_s=phases.deep_minutes * 60 if phases and phases.deep_minutes is not None else None,
            light_sleep_s=phases.light_minutes * 60 if phases and phases.light_minutes is not None else None,
            rem_sleep_s=phases.rem_minutes * 60 if phases and phases.rem_minutes is not None else None,
            awake_s=phases.awake_minutes * 60 if phases and phases.awake_minutes is not None else None,
            nap_s=phases.nap_minutes * 60 if phases and phases.nap_minutes is not None else None,
            avg_hr_sleep=r.avg_hr,
        )
        saved += 1
    return saved
