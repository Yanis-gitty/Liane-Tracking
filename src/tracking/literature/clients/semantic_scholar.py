from tracking.literature.clients.common import get_with_retry
from tracking.literature.models import Paper

BASE = "https://api.semanticscholar.org/graph/v1"
FIELDS = "title,abstract,authors,year,venue,externalIds,citationCount,url"


def search(query: str, limit: int = 25) -> list[Paper]:
    resp = get_with_retry(
        f"{BASE}/paper/search",
        params={"query": query, "limit": limit, "fields": FIELDS},
    )
    data = resp.json()
    return [_to_paper(item) for item in data.get("data") or []]


def references(doi: str, limit: int = 50) -> list[Paper]:
    resp = get_with_retry(
        f"{BASE}/paper/DOI:{doi}/references",
        params={"limit": limit, "fields": FIELDS},
    )
    data = resp.json()
    return [_to_paper(item["citedPaper"]) for item in data.get("data") or [] if item.get("citedPaper")]


def citations(doi: str, limit: int = 50) -> list[Paper]:
    resp = get_with_retry(
        f"{BASE}/paper/DOI:{doi}/citations",
        params={"limit": limit, "fields": FIELDS},
    )
    data = resp.json()
    return [_to_paper(item["citingPaper"]) for item in data.get("data") or [] if item.get("citingPaper")]


def _to_paper(item: dict) -> Paper:
    external_ids = item.get("externalIds") or {}
    return Paper(
        title=item.get("title") or "",
        authors=[a.get("name", "") for a in item.get("authors") or []],
        year=item.get("year"),
        venue=item.get("venue"),
        source="semantic_scholar",
        abstract=item.get("abstract"),
        url=item.get("url"),
        doi=external_ids.get("DOI"),
        citation_count=item.get("citationCount"),
    )
