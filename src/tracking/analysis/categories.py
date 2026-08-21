from enum import Enum


class TrainingCategory(str, Enum):
    DAUERLAUF = "dauerlauf"
    SCHWELLE = "schwelle"
    VO2MAX = "vo2max"
    LAKTATBILDUNG = "laktatbildung"


CATEGORY_LABELS = {
    TrainingCategory.DAUERLAUF: "Dauerlauf",
    TrainingCategory.SCHWELLE: "Schwelle",
    TrainingCategory.VO2MAX: "VO2max",
    TrainingCategory.LAKTATBILDUNG: "Anaerobe Laktatbildung",
}

# Zentrale Farbdefinition - von der UI (Buttons/Filter) und allen Charts (Marker/Legende)
# genutzt, damit eine Kategorie ueberall dieselbe Farbe hat. Dark-Theme-Werte (App laeuft
# seit dem Redesign nur noch im Dark Theme, siehe .streamlit/config.toml) - dieselben Hues
# wie zuvor, nur auf dark-surface-taugliche Helligkeitsstufen gehoben (die urspruenglichen,
# fuer hellen Hintergrund gewaehlten Werte waeren auf dunklem Grund zu dunkel/kontrastarm).
CATEGORY_COLORS = {
    TrainingCategory.DAUERLAUF: "#008300",      # gruen
    TrainingCategory.SCHWELLE: "#3987e5",       # blau
    TrainingCategory.VO2MAX: "#9085e9",         # lila
    TrainingCategory.LAKTATBILDUNG: "#d95926",  # orange
}

# Diese drei Kategorien bestehen aus Wiederholungslaeufen -> Wiederholungsdistanz-Feld
# und automatische Intervall-Extraktion sind fuer sie relevant (Dauerlauf nicht).
REP_DISTANCE_CATEGORIES = {
    TrainingCategory.SCHWELLE,
    TrainingCategory.VO2MAX,
    TrainingCategory.LAKTATBILDUNG,
}

REP_DISTANCE_OPTIONS_M = [400, 800, 1000, 1200, 2000, 3200]

# Farbige Marker fuer Text-UI (Liste, Pills-Label) - dieselbe Farbzuordnung wie
# CATEGORY_COLORS, nur als Unicode-Symbol statt Hexcode fuer Stellen ohne CSS/Plotly.
CATEGORY_MARKERS = {
    TrainingCategory.DAUERLAUF: "🟩",
    TrainingCategory.SCHWELLE: "🟦",
    TrainingCategory.VO2MAX: "🟪",
    TrainingCategory.LAKTATBILDUNG: "🟧",
}
