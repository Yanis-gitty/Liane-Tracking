from datetime import date as date_type

import requests

from tracking.config import WEATHER_LAT, WEATHER_LON
from tracking.entries.models import Weather

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

_WEATHERCODE_TEXT = {
    0: "klar", 1: "ueberwiegend klar", 2: "teilweise bewoelkt", 3: "bedeckt",
    45: "Nebel", 48: "Reifnebel",
    51: "leichter Nieselregen", 53: "Nieselregen", 55: "starker Nieselregen",
    61: "leichter Regen", 63: "Regen", 65: "starker Regen",
    71: "leichter Schneefall", 73: "Schneefall", 75: "starker Schneefall",
    80: "Regenschauer", 81: "Regenschauer", 82: "heftige Regenschauer",
    95: "Gewitter",
}


def fetch_weather(for_date: date_type, lat: str | float | None = None,
                   lon: str | float | None = None) -> Weather | None:
    """Historisches Tageswetter ueber die keylose Open-Meteo Archive-API.
    Gibt None zurueck (statt zu werfen), wenn Standort fehlt oder der Abruf
    scheitert - das Wetterfeld ist optional/automatisch und darf einen
    manuellen Eintrag nicht blockieren.
    """
    lat = lat or WEATHER_LAT
    lon = lon or WEATHER_LON
    if not lat or not lon:
        return None

    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": for_date.isoformat(),
        "end_date": for_date.isoformat(),
        "daily": "temperature_2m_mean,relative_humidity_2m_mean,wind_speed_10m_mean,weathercode",
        "timezone": "auto",
    }
    try:
        resp = requests.get(ARCHIVE_URL, params=params, timeout=15)
        resp.raise_for_status()
        daily = resp.json().get("daily", {})
        code = _first(daily.get("weathercode"))
        return Weather(
            temp_c=_first(daily.get("temperature_2m_mean")),
            humidity_pct=_first(daily.get("relative_humidity_2m_mean")),
            wind_kmh=_first(daily.get("wind_speed_10m_mean")),
            conditions=_WEATHERCODE_TEXT.get(int(code)) if code is not None else None,
        )
    except Exception:  # noqa: BLE001 - best-effort automatic field
        return None


def _first(values: list | None):
    if not values:
        return None
    return values[0]
