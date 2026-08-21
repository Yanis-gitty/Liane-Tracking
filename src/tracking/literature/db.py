import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from tracking.config import LITERATURE_DB_PATH
from tracking.literature.models import Paper, normalize_doi, normalize_title

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doi TEXT UNIQUE,
    title_key TEXT,
    title TEXT NOT NULL,
    authors_json TEXT NOT NULL,
    year INTEGER,
    venue TEXT,
    source TEXT NOT NULL,
    abstract TEXT,
    url TEXT,
    citation_count INTEGER,
    topics_json TEXT NOT NULL,
    origin TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_papers_title_key ON papers(title_key);

CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5(
    title, abstract, authors,
    content='papers', content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS papers_ai AFTER INSERT ON papers BEGIN
    INSERT INTO papers_fts(rowid, title, abstract, authors)
    VALUES (new.id, new.title, new.abstract, new.authors_json);
END;

CREATE TRIGGER IF NOT EXISTS papers_ad AFTER DELETE ON papers BEGIN
    INSERT INTO papers_fts(papers_fts, rowid, title, abstract, authors)
    VALUES ('delete', old.id, old.title, old.abstract, old.authors_json);
END;

CREATE TRIGGER IF NOT EXISTS papers_au AFTER UPDATE ON papers BEGIN
    INSERT INTO papers_fts(papers_fts, rowid, title, abstract, authors)
    VALUES ('delete', old.id, old.title, old.abstract, old.authors_json);
    INSERT INTO papers_fts(rowid, title, abstract, authors)
    VALUES (new.id, new.title, new.abstract, new.authors_json);
END;
"""


@contextmanager
def connect(db_path: Path = LITERATURE_DB_PATH):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path = LITERATURE_DB_PATH) -> None:
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)


def find_by_dedup_key(conn: sqlite3.Connection, paper: Paper) -> sqlite3.Row | None:
    if paper.doi:
        row = conn.execute(
            "SELECT * FROM papers WHERE doi = ?", (normalize_doi(paper.doi),)
        ).fetchone()
        if row:
            return row
    return conn.execute(
        "SELECT * FROM papers WHERE title_key = ?", (normalize_title(paper.title),)
    ).fetchone()


def upsert_paper(conn: sqlite3.Connection, paper: Paper) -> tuple[int, bool]:
    """Insert a paper if not already present (by DOI or normalized title).

    Returns (paper_id, inserted). If it already exists, merges the new topic
    tags into the existing record instead of duplicating.
    """
    existing = find_by_dedup_key(conn, paper)
    if existing:
        merged_topics = sorted(set(json.loads(existing["topics_json"])) | set(paper.topics))
        conn.execute(
            "UPDATE papers SET topics_json = ? WHERE id = ?",
            (json.dumps(merged_topics), existing["id"]),
        )
        return existing["id"], False

    cur = conn.execute(
        """
        INSERT INTO papers (doi, title_key, title, authors_json, year, venue, source,
                             abstract, url, citation_count, topics_json, origin)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            normalize_doi(paper.doi) if paper.doi else None,
            normalize_title(paper.title),
            paper.title,
            json.dumps(paper.authors),
            paper.year,
            paper.venue,
            paper.source,
            paper.abstract,
            paper.url,
            paper.citation_count,
            json.dumps(sorted(set(paper.topics))),
            paper.origin,
        ),
    )
    return cur.lastrowid, True


def search_fts(query: str, limit: int = 25, db_path: Path = LITERATURE_DB_PATH) -> list[sqlite3.Row]:
    with connect(db_path) as conn:
        return conn.execute(
            """
            SELECT p.* FROM papers_fts
            JOIN papers p ON p.id = papers_fts.rowid
            WHERE papers_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (query, limit),
        ).fetchall()


def count_by_topic(db_path: Path = LITERATURE_DB_PATH) -> dict[str, int]:
    counts: dict[str, int] = {}
    with connect(db_path) as conn:
        for row in conn.execute("SELECT topics_json FROM papers"):
            for topic in json.loads(row["topics_json"]):
                counts[topic] = counts.get(topic, 0) + 1
    return counts


def total_count(db_path: Path = LITERATURE_DB_PATH) -> int:
    with connect(db_path) as conn:
        return conn.execute("SELECT COUNT(*) AS c FROM papers").fetchone()["c"]


def list_by_topic(topic_key: str, limit: int = 3, db_path: Path = LITERATURE_DB_PATH) -> list[sqlite3.Row]:
    """Top Papers zu einem Thema, bevorzugt Seeds/hoch zitierte Arbeiten - fuer
    Situationen, in denen die LLM-Einordnung konkrete Paper zu einer aktuellen
    Trainingsphase/Kennzahl referenzieren soll (statt nur generischer Verweise)."""
    with connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM papers").fetchall()
    matches = [r for r in rows if topic_key in json.loads(r["topics_json"])]
    matches.sort(key=lambda r: (r["origin"] != "seed", -(r["citation_count"] or 0)))
    return matches[:limit]
