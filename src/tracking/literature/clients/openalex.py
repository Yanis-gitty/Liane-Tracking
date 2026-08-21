from tracking.config import CONTACT_EMAIL
from tracking.literature.clients.common import get_with_retry
from tracking.literature.models import Paper

BASE = "https://api.openalex.org/works"


def search(query: str, limit: int = 25) -> list[Paper]:
    params = {"search": query, "per-page": limit}
    if CONTACT_EMAIL:
        params["mailto"] = CONTACT_EMAIL
    resp = get_with_retry(BASE, params=params)
    data = resp.json()
    return [_to_paper(item) for item in data.get("results", [])]


def _to_paper(item: dict) -> Paper:
    primary_location = item.get("primary_location") or {}
    source = primary_location.get("source") or {}
    doi = item.get("doi")
    if doi:
        doi = doi.replace("https://doi.org/", "")

    return Paper(
        title=item.get("title") or item.get("display_name") or "",
        authors=[
            (a.get("author") or {}).get("display_name", "")
            for a in item.get("authorships") or []
        ],
        year=item.get("publication_year"),
        venue=source.get("display_name"),
        source="openalex",
        abstract=_reconstruct_abstract(item.get("abstract_inverted_index")),
        url=item.get("id"),
        doi=doi,
        citation_count=item.get("cited_by_count"),
    )


def _reconstruct_abstract(inverted_index: dict | None) -> str | None:
    if not inverted_index:
        return None
    positions: dict[int, str] = {}
    for word, idx_list in inverted_index.items():
        for idx in idx_list:
            positions[idx] = word
    if not positions:
        return None
    return " ".join(positions[i] for i in sorted(positions))
