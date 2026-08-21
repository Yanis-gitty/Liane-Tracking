from dataclasses import dataclass, field
from datetime import date as date_type

from tracking.entries.models import Weather

DISTANCE_LABELS = [
    "200m", "300m", "400m", "600m", "800m", "1000m", "1500m", "2000m", "5km", "10km", "Volkslaeufe",
]


@dataclass
class Split:
    distance_m: float
    time_s: float


@dataclass
class Competition:
    date: date_type
    distance_label: str  # Wert aus DISTANCE_LABELS
    time_s: float
    note: str = ""
    distance_m: float | None = None
    splits: list[Split] = field(default_factory=list)
    weather: Weather | None = None
    surface: str | None = None  # Tartan/Kunststoff/outdoor vs. Halle
    placement: str | None = None
    field_size: int | None = None
    garmin_activity_id: str | None = None

    @property
    def is_negative_split(self) -> bool | None:
        """True = zweite Haelfte schneller (negativ gesplittet), False = positiv gesplittet,
        None wenn zu wenige Splits vorhanden sind, um es zu beurteilen."""
        if len(self.splits) < 2:
            return None
        mid = len(self.splits) // 2
        first_half, second_half = self.splits[:mid], self.splits[mid:]
        first_dist = sum(s.distance_m for s in first_half)
        second_dist = sum(s.distance_m for s in second_half)
        if not first_dist or not second_dist:
            return None
        first_pace = sum(s.time_s for s in first_half) / first_dist
        second_pace = sum(s.time_s for s in second_half) / second_dist
        return second_pace < first_pace
