from datetime import date as date_type

from tracking.config import SEASON_PHASES


def phase_for(for_date: date_type) -> dict | None:
    for phase in SEASON_PHASES:
        if phase["start"] <= for_date <= phase["end"]:
            return phase
    return None


def days_until_next_phase(for_date: date_type) -> tuple[dict, int] | None:
    upcoming = [p for p in SEASON_PHASES if p["start"] > for_date]
    if not upcoming:
        return None
    next_phase = min(upcoming, key=lambda p: p["start"])
    return next_phase, (next_phase["start"] - for_date).days
