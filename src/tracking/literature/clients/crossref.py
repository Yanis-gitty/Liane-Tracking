import re

from tracking.config import CONTACT_EMAIL
from tracking.literature.clients.common import get_with_retry
from tracking.literature.models import Paper

BASE = "https://api.crossref.org/works"
_TAG_RE = re.compile(r"<[^>]+>")


def search(query: str, limit: int = 25) -> list[Paper]:
    params = {"query.bibliographic": query, "rows": limit}
    if CONTACT_EMAIL:
        params["mailto"] = CONTACT_EMAIL
    resp = get_with_retry(BASE, params=params)
    items = resp.json().get("message", {}).get("items", [])
    return [_to_paper(item) for item in items]


def _to_paper(item: dict) -> Paper:
    titles = item.get("title") or []
    authors = [
        " ".join(filter(None, [a.get("given"), a.get("family")]))
        for a in item.get("author", []) or []
    ]
    year = None
    date_parts = (item.get("published") or {}).get("date-parts")
    if date_parts and date_parts[0]:
        year = date_parts[0][0]

    container = item.get("container-title") or []
    abstract = item.get("abstract")
    if abstract:
        abstract = _TAG_RE.sub("", abstract).strip()

    return Paper(
        title=titles[0] if titles else "",
        authors=authors,
        year=year,
        venue=container[0] if container else None,
        source="crossref",
        abstract=abstract,
        url=item.get("URL"),
        doi=item.get("DOI"),
        citation_count=item.get("is-referenced-by-count"),
    )
