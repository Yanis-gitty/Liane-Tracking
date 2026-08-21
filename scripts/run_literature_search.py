"""Runs the Phase 1 literature search: seeds + all topics + snowball, live against
Semantic Scholar / OpenAlex / PubMed / CrossRef, and populates data/literature.db.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tracking.literature import db, search  # noqa: E402
from tracking.literature.topics import TOPICS  # noqa: E402


def main() -> None:
    db.init_db()

    print("=== Seeds ===")
    seed_stats = search.insert_seeds()
    print(seed_stats)

    print("\n=== Topic searches ===")
    for topic in TOPICS:
        stats = search.run_topic_search(topic.key)
        print(f"[{topic.key}] raw={stats['raw_results']} after_dedup={stats['after_dedup']} "
              f"inserted={stats['inserted']} errors={len(stats['errors'])}")
        for err in stats["errors"]:
            print(f"    ! {err}")

    print("\n=== Snowballing from seeds ===")
    snowball_stats = search.run_snowball()
    print(snowball_stats)

    print("\n=== Summary ===")
    print(f"Total papers in DB: {db.total_count()}")
    for topic_key, count in sorted(db.count_by_topic().items()):
        print(f"  {topic_key}: {count}")


if __name__ == "__main__":
    main()
