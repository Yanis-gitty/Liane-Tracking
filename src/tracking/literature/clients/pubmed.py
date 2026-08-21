import xml.etree.ElementTree as ET

from tracking.config import CONTACT_EMAIL
from tracking.literature.clients.common import get_with_retry
from tracking.literature.models import Paper

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def search(query: str, limit: int = 25) -> list[Paper]:
    ids = _esearch(query, limit)
    if not ids:
        return []
    return _efetch(ids)


def _esearch(query: str, limit: int) -> list[str]:
    params = {"db": "pubmed", "term": query, "retmax": limit, "retmode": "json"}
    if CONTACT_EMAIL:
        params["email"] = CONTACT_EMAIL
    resp = get_with_retry(f"{BASE}/esearch.fcgi", params=params)
    return resp.json().get("esearchresult", {}).get("idlist", [])


def _efetch(ids: list[str]) -> list[Paper]:
    params = {"db": "pubmed", "id": ",".join(ids), "retmode": "xml", "rettype": "abstract"}
    if CONTACT_EMAIL:
        params["email"] = CONTACT_EMAIL
    resp = get_with_retry(f"{BASE}/efetch.fcgi", params=params)
    root = ET.fromstring(resp.content)
    return [_to_paper(article) for article in root.findall(".//PubmedArticle")]


def _to_paper(article: ET.Element) -> Paper:
    medline = article.find("MedlineCitation")
    article_el = medline.find("Article") if medline is not None else None

    title = ""
    if article_el is not None and article_el.find("ArticleTitle") is not None:
        title = "".join(article_el.find("ArticleTitle").itertext())

    abstract_parts = []
    if article_el is not None:
        for ab in article_el.findall("Abstract/AbstractText"):
            abstract_parts.append("".join(ab.itertext()))
    abstract = " ".join(abstract_parts) if abstract_parts else None

    authors = []
    if article_el is not None:
        for author in article_el.findall("AuthorList/Author"):
            last = author.findtext("LastName", "")
            fore = author.findtext("ForeName", "")
            name = f"{fore} {last}".strip()
            if name:
                authors.append(name)

    year = None
    venue = None
    if article_el is not None:
        journal = article_el.find("Journal")
        if journal is not None:
            venue = journal.findtext("Title")
            year_text = journal.findtext("JournalIssue/PubDate/Year")
            if year_text and year_text.isdigit():
                year = int(year_text)

    doi = None
    for id_el in article.findall(".//ArticleId"):
        if id_el.get("IdType") == "doi":
            doi = id_el.text

    pmid = medline.findtext("PMID") if medline is not None else None
    url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None

    return Paper(
        title=title,
        authors=authors,
        year=year,
        venue=venue,
        source="pubmed",
        abstract=abstract,
        url=url,
        doi=doi,
    )
