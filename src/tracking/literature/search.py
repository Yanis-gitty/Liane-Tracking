import time

from tracking.literature import db
from tracking.literature.clients import crossref, openalex, pubmed, semantic_scholar
from tracking.literature.dedup import dedup_papers
from tracking.literature.models import Paper
from tracking.literature.seeds import SEED_PAPERS
from tracking.literature.topics import TOPICS, keyword_matches

CLIENTS = {
    "semantic_scholar": semantic_scholar.search,
    "openalex": openalex.search,
    "pubmed": pubmed.search,
    "crossref": crossref.search,
}

RESULTS_PER_QUERY = 25
SLEEP_BETWEEN_CALLS = 1.0


def insert_seeds() -> dict:
    db.init_db()
    inserted = 0
    with db.connect() as conn:
        for paper in SEED_PAPERS:
            _, was_inserted = db.upsert_paper(conn, paper)
            inserted += int(was_inserted)
    return {"seeds_inserted": inserted, "seeds_total": len(SEED_PAPERS)}


def run_topic_search(topic_key: str) -> dict:
    topic = next(t for t in TOPICS if t.key == topic_key)
    collected: list[Paper] = []
    errors: list[str] = []

    for query in topic.queries:
        for source_name, search_fn in CLIENTS.items():
            try:
                results = search_fn(query, limit=RESULTS_PER_QUERY)
                for paper in results:
                    paper.topics = [topic.key]
                collected.extend(results)
            except Exception as exc:  # noqa: BLE001 - one failing source shouldn't stop the run
                errors.append(f"{source_name}/{query!r}: {exc}")
            time.sleep(SLEEP_BETWEEN_CALLS)

    deduped = dedup_papers(collected)
    inserted = 0
    with db.connect() as conn:
        for paper in deduped:
            _, was_inserted = db.upsert_paper(conn, paper)
            inserted += int(was_inserted)

    return {
        "topic": topic.key,
        "raw_results": len(collected),
        "after_dedup": len(deduped),
        "inserted": inserted,
        "errors": errors,
    }


def run_all_topics() -> list[dict]:
    return [run_topic_search(t.key) for t in TOPICS]


def run_snowball(depth_limit: int = 50) -> dict:
    """Pull references + citations (1 level) for seed papers that have a DOI,
    keeping only entries whose title/abstract match at least one topic's keywords.
    """
    collected: list[Paper] = []
    errors: list[str] = []

    seeds_with_doi = [p for p in SEED_PAPERS if p.doi]
    for seed in seeds_with_doi:
        for fetch_fn in (semantic_scholar.references, semantic_scholar.citations):
            try:
                results = fetch_fn(seed.doi, limit=depth_limit)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{fetch_fn.__name__}({seed.doi}): {exc}")
                continue
            for paper in results:
                text = f"{paper.title} {paper.abstract or ''}"
                matched_topics = [t.key for t in TOPICS if keyword_matches(text, t)]
                if matched_topics:
                    paper.topics = matched_topics
                    paper.origin = "snowball"
                    collected.append(paper)
            time.sleep(SLEEP_BETWEEN_CALLS)

    deduped = dedup_papers(collected)
    inserted = 0
    with db.connect() as conn:
        for paper in deduped:
            _, was_inserted = db.upsert_paper(conn, paper)
            inserted += int(was_inserted)

    return {
        "seeds_used": len(seeds_with_doi),
        "raw_results": len(collected),
        "after_dedup": len(deduped),
        "inserted": inserted,
        "errors": errors,
    }
