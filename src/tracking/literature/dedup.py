from rapidfuzz import fuzz

from tracking.literature.models import Paper, normalize_doi

FUZZY_TITLE_THRESHOLD = 92


def dedup_papers(papers: list[Paper]) -> list[Paper]:
    """Collapse near-duplicate papers within a single batch (same DOI, or
    fuzzy-matching title without DOI) before they reach the DB layer.
    Prefers the entry with a DOI and/or a non-empty abstract.
    """
    kept: list[Paper] = []
    for paper in papers:
        if not paper.title:
            continue
        match_idx = _find_match(paper, kept)
        if match_idx is None:
            kept.append(paper)
        else:
            kept[match_idx] = _prefer(kept[match_idx], paper)
    return kept


def _find_match(paper: Paper, kept: list[Paper]) -> int | None:
    for idx, existing in enumerate(kept):
        if paper.doi and existing.doi:
            if normalize_doi(paper.doi) == normalize_doi(existing.doi):
                return idx
            continue
        if fuzz.token_sort_ratio(paper.title, existing.title) >= FUZZY_TITLE_THRESHOLD:
            return idx
    return None


def _prefer(a: Paper, b: Paper) -> Paper:
    def score(p: Paper) -> tuple:
        return (bool(p.doi), bool(p.abstract), p.citation_count or 0)

    winner = a if score(a) >= score(b) else b
    loser = b if winner is a else a
    winner.doi = winner.doi or loser.doi
    winner.abstract = winner.abstract or loser.abstract
    winner.topics = sorted(set(winner.topics) | set(loser.topics))
    return winner
