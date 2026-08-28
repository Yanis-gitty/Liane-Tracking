from datetime import datetime
from pathlib import Path

from fitparse import FitFile

from tracking.garmin import fitparse_compat  # noqa: F401 - Import patcht fitparse beim Laden, siehe Modul-Docstring dort
from tracking.garmin.models import Activity, HRSample, Lap

_SEMICIRCLE_TO_DEGREES = 180 / (2 ** 31)


def import_fit_file(path: str | Path) -> Activity:
    """Fallback-Import fuer manuell aus Garmin Connect exportierte .FIT-Dateien
    (kein Login noetig). Extrahiert Pace/HF/GPS/Hoehenmeter aus den 'record'-
    Nachrichten und Lap-Zusammenfassungen aus den 'lap'-Nachrichten.
    """
    path = Path(path)
    fitfile = FitFile(str(path))

    samples: list[HRSample] = []
    for record in fitfile.get_messages("record"):
        fields = {f.name: f.value for f in record}
        lat = fields.get("position_lat")
        lon = fields.get("position_long")
        speed = fields.get("enhanced_speed") or fields.get("speed")
        cadence = fields.get("cadence")
        fractional_cadence = fields.get("fractional_cadence") or 0
        samples.append(HRSample(
            timestamp=fields.get("timestamp") or datetime.now(),
            heart_rate=fields.get("heart_rate"),
            pace_s_per_km=(1000 / speed) if speed else None,
            altitude_m=fields.get("enhanced_altitude") or fields.get("altitude"),
            lat=lat * _SEMICIRCLE_TO_DEGREES if lat is not None else None,
            lon=lon * _SEMICIRCLE_TO_DEGREES if lon is not None else None,
            # FIT speichert Cadence pro Bein in Umdrehungen/Minute; *2 fuer Schritte/Minute
            # (Konvention, mit der auch Garmin Connect's eigene "Run Cadence" rechnet).
            cadence_spm=(cadence + fractional_cadence) * 2 if cadence is not None else None,
        ))

    laps: list[Lap] = []
    for i, lap_msg in enumerate(fitfile.get_messages("lap")):
        fields = {f.name: f.value for f in lap_msg}
        distance = fields.get("total_distance") or 0.0
        duration = fields.get("total_timer_time") or 0.0
        laps.append(Lap(
            index=i,
            distance_m=distance,
            duration_s=duration,
            avg_hr=fields.get("avg_heart_rate"),
            max_hr=fields.get("max_heart_rate"),
            avg_pace_s_per_km=(duration / (distance / 1000)) if distance else None,
        ))

    session_fields: dict = {}
    for session_msg in fitfile.get_messages("session"):
        session_fields = {f.name: f.value for f in session_msg}
        break

    start_time = session_fields.get("start_time") or (samples[0].timestamp if samples else datetime.now())

    # Cadence-Feldnamen variieren je nach Geraet/fitparse-Version; hier best-effort ohne
    # eine reale .FIT-Datei zur Verifikation griffbereit (im Gegensatz zur Garmin-Connect-
    # API, die live gegen echte Daten geprueft wurde) - bei Bedarf mit echter Datei pruefen.
    avg_cadence = session_fields.get("avg_running_cadence") or session_fields.get("avg_cadence")
    max_cadence = session_fields.get("max_running_cadence") or session_fields.get("max_cadence")

    return Activity(
        external_id=path.stem,
        start_time=start_time,
        activity_type=session_fields.get("sport", "unknown"),
        distance_m=session_fields.get("total_distance") or 0.0,
        duration_s=session_fields.get("total_timer_time") or 0.0,
        name=path.stem,
        avg_hr=session_fields.get("avg_heart_rate"),
        max_hr=session_fields.get("max_heart_rate"),
        elevation_gain_m=session_fields.get("total_ascent"),
        avg_run_cadence=avg_cadence * 2 if avg_cadence is not None else None,
        max_run_cadence=max_cadence * 2 if max_cadence is not None else None,
        avg_stride_length_mm=session_fields.get("avg_stride_length"),
        laps=laps,
        samples=samples,
        source="fit_file",
    )
