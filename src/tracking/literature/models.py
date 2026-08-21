from dataclasses import dataclass, field
from typing import Literal

Origin = Literal["seed", "search", "snowball"]


@dataclass
class Paper:
    title: str
    authors: list[str]
    year: int | None
    venue: str | None
    source: str
    abstract: str | None
    url: str | None
    doi: str | None = None
    citation_count: int | None = None
    topics: list[str] = field(default_factory=list)
    origin: Origin = "search"

    def dedup_key(self) -> str:
        if self.doi:
            return f"doi:{normalize_doi(self.doi)}"
        return f"title:{normalize_title(self.title)}"


def normalize_doi(doi: str) -> str:
    doi = doi.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if doi.startswith(prefix):
            doi = doi[len(prefix):]
    return doi


def normalize_title(title: str) -> str:
    return "".join(ch.lower() for ch in title if ch.isalnum())
