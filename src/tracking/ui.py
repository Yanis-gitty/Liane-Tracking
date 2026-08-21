"""Gemeinsames Karten-/Style-System fuer das Dark-Theme-Redesign (Referenzbild
Bilder/Beispielbild Design.png). st.container(key=...) erzeugt laut installiertem
streamlit==1.61.0 (elements/layouts.py) automatisch die CSS-Klasse st-key-<key>
auf dem Wrapper-Div - darauf zielt das injizierte CSS.
"""

import base64
from contextlib import contextmanager
from pathlib import Path

import streamlit as st

ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"

CARD_BG = "#151a24"
CARD_BORDER = "rgba(255,255,255,0.06)"


def inject_theme_css() -> None:
    st.markdown(
        f"""
        <style>
        [class*="st-key-card_"] {{
            background: {CARD_BG};
            border-radius: 12px;
            padding: 1.1rem 1.3rem;
            border: 1px solid {CARD_BORDER};
            margin-bottom: 0.9rem;
        }}
        [class*="st-key-card_"] [data-testid="stMetricValue"] {{
            font-size: 1.6rem;
        }}
        .ttrack-card-label {{
            font-size: 0.75rem;
            letter-spacing: 0.04em;
            color: #898781;
            text-transform: uppercase;
            font-weight: 600;
            margin-bottom: 0.3rem;
        }}
        .ttrack-stat-value {{
            font-size: 1.7rem;
            font-weight: 700;
            line-height: 1.2;
        }}
        .ttrack-stat-sub {{
            font-size: 0.8rem;
            color: #898781;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


@contextmanager
def card(key: str):
    with st.container(key=f"card_{key}"):
        yield


def card_label(text: str) -> None:
    st.markdown(f'<div class="ttrack-card-label">{text}</div>', unsafe_allow_html=True)


def stat(value: str, sub: str | None = None, color: str = "#ffffff") -> None:
    html = f'<div class="ttrack-stat-value" style="color:{color}">{value}</div>'
    if sub:
        html += f'<div class="ttrack-stat-sub">{sub}</div>'
    st.markdown(html, unsafe_allow_html=True)


def _b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def _flatten_html(html: str) -> str:
    """st.markdown() interpretiert Zeilen mit >=4 Leerzeichen Einrueckung als CommonMark-
    Codeblock statt als rohes HTML - jede Zeile wird deshalb linksbuendig gemacht, bevor
    sie an st.markdown(unsafe_allow_html=True) geht."""
    return "\n".join(line.strip() for line in html.split("\n"))


def header_image_html(image_path: Path, title_lines: list[str], height_px: int = 380) -> str:
    """Vollbreites Header-Bild mit dunklem Verlaufs-Overlay (unten -> oben) und
    Titeltext links oben, per Base64-Data-URI eingebettet (Streamlit hat keinen
    eigenen statischen Datei-Server fuer beliebige HTML-<img>-Referenzen)."""
    b64 = _b64(image_path)
    title_html = "".join(f'<div class="ttrack-header-line">{line}</div>' for line in title_lines)
    html = f"""
    <style>
    .ttrack-header {{
        position: relative;
        width: 100%;
        height: {height_px}px;
        border-radius: 12px;
        background-image: url("data:image/jpeg;base64,{b64}");
        background-size: cover;
        background-position: center 38%;
        margin-bottom: 1rem;
        overflow: hidden;
    }}
    .ttrack-header::after {{
        content: "";
        position: absolute;
        inset: 0;
        background: linear-gradient(0deg, rgba(0,0,0,0.85) 0%, rgba(0,0,0,0.35) 45%, rgba(0,0,0,0.05) 75%);
    }}
    .ttrack-header-title {{
        position: absolute;
        left: 1.5rem;
        bottom: 1.3rem;
        z-index: 1;
        color: #ffffff;
    }}
    .ttrack-header-line {{
        font-weight: 800;
        font-size: 1.8rem;
        line-height: 1.15;
        text-transform: uppercase;
        text-shadow: 0 2px 8px rgba(0,0,0,0.5);
    }}
    .ttrack-header-sub {{
        font-size: 1.1rem;
        color: #a855f7;
        font-weight: 600;
        margin-top: 0.3rem;
    }}
    </style>
    <div class="ttrack-header">
        <div class="ttrack-header-title">
            {title_html}
        </div>
    </div>
    """
    return _flatten_html(html)


def sidebar_portrait_html(image_path: Path, name: str, subtitle: str) -> str:
    b64 = _b64(image_path)
    html = f"""
    <style>
    .ttrack-portrait-row {{
        display: flex;
        align-items: center;
        gap: 0.7rem;
        margin: 0.4rem 0 1rem 0;
    }}
    .ttrack-portrait-img {{
        width: 48px;
        height: 48px;
        border-radius: 50%;
        object-fit: cover;
        object-position: center 30%;
        flex-shrink: 0;
    }}
    .ttrack-portrait-name {{
        font-weight: 700;
        font-size: 0.95rem;
        color: #ffffff;
        line-height: 1.2;
    }}
    .ttrack-portrait-sub {{
        font-size: 0.78rem;
        color: #a855f7;
    }}
    </style>
    <div class="ttrack-portrait-row">
        <img class="ttrack-portrait-img" src="data:image/jpeg;base64,{b64}" />
        <div>
            <div class="ttrack-portrait-name">{name}</div>
            <div class="ttrack-portrait-sub">{subtitle}</div>
        </div>
    </div>
    """
    return _flatten_html(html)


def sidebar_action_photo_html(image_path: Path) -> str:
    b64 = _b64(image_path)
    html = f"""
    <style>
    .ttrack-sidebar-action {{
        width: 100%;
        height: 130px;
        border-radius: 10px;
        background-image: url("data:image/jpeg;base64,{b64}");
        background-size: cover;
        background-position: center 30%;
        margin-top: 0.5rem;
    }}
    </style>
    <div class="ttrack-sidebar-action"></div>
    """
    return _flatten_html(html)
