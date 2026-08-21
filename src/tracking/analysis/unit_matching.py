from tracking.entries.models import ManualEntry

REFERENCE = (
    "Matching-Kriterium fuer 'gleiche Einheit': Kategorie + Wiederholungsdistanz. Die "
    "Wiederholungsanzahl ist bewusst KEIN Matching-Kriterium (6x800 wird mit 8x800 "
    "verglichen), sondern nur Metadatum - Grundlage fuer Einheiten-Vergleich und "
    "Verlaufsgraphen (Phase 4)."
)


def matching_entries(
    entries: list[ManualEntry], category: str, rep_distance_m: int,
    exclude: ManualEntry | None = None,
) -> list[ManualEntry]:
    """Alle Eintraege mit gleicher Kategorie + Wiederholungsdistanz, neueste zuerst."""
    matches = [
        e for e in entries
        if e.category == category and e.rep_distance_m == rep_distance_m and e is not exclude
    ]
    return sorted(matches, key=lambda e: e.date, reverse=True)
