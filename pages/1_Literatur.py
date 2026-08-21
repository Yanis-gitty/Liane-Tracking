import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import json

import streamlit as st

from tracking.literature import db
from tracking.literature.topics import TOPICS

st.set_page_config(page_title="Literatur", page_icon="📚", layout="wide")
st.title("Literaturdatenbank")

db.init_db()
total = db.total_count()
st.caption(f"{total} Papers in der Datenbank")

topic_counts = db.count_by_topic()
with st.expander("Ueberblick nach Thema"):
    for topic in TOPICS:
        st.write(f"**{topic.label}**: {topic_counts.get(topic.key, 0)} Papers")

query = st.text_input("Volltextsuche (Titel/Abstract/Autoren)", "")
limit = st.slider("Max. Ergebnisse", 5, 100, 25)

if query.strip():
    try:
        results = db.search_fts(query.strip() + "*", limit=limit)
    except Exception as exc:
        st.error(f"Suchfehler: {exc}")
        results = []

    st.write(f"{len(results)} Treffer")
    for row in results:
        authors = ", ".join(json.loads(row["authors_json"])[:4])
        topics = ", ".join(json.loads(row["topics_json"]))
        with st.container(border=True):
            st.markdown(f"**{row['title']}** ({row['year'] or 'o.J.'})")
            st.caption(f"{authors} - {row['venue'] or row['source']}")
            if row["abstract"]:
                st.write(row["abstract"][:500] + ("..." if len(row["abstract"]) > 500 else ""))
            meta_cols = st.columns(4)
            meta_cols[0].caption(f"Quelle: {row['source']}")
            meta_cols[1].caption(f"Origin: {row['origin']}")
            meta_cols[2].caption(f"Themen: {topics}")
            if row["doi"]:
                meta_cols[3].markdown(f"[DOI: {row['doi']}](https://doi.org/{row['doi']})")
            elif row["url"]:
                meta_cols[3].markdown(f"[Link]({row['url']})")
else:
    st.info("Suchbegriff eingeben, um die Literaturdatenbank zu durchsuchen (FTS5, Praefix-Suche aktiv).")
