"""Vereinfachte weibliche Koerperillustration (Vorder-/Rueckansicht) zur Muskelgruppen-
Visualisierung (Spezifikation Punkt 3) - bewusst aus einfachen abgerundeten Formen
zusammengesetzt statt einer anatomisch detaillierten Vektorgrafik ("anatomisch vereinfacht,
keine medizinische Detaildarstellung"). Farben pro Muskelgruppe kommen von aussen (siehe
tracking.strength.models.MUSCLE_GROUP_COLORS), damit Legende und Illustration immer
konsistent bleiben.

Rueckansicht zeigt Gesaess/Ruecken (von vorne nicht sichtbar), Vorderansicht zeigt
Brust/Core (von hinten nicht sichtbar) - Beine, Schultern und Arme erscheinen auf beiden
Ansichten, da sie von beiden Seiten sichtbar sind.
"""

NEUTRAL = "#6b6455"  # Kopf/Haende/Fuesse/Huefte-Basis - keine eigene Muskelgruppe

_STROKE = "rgba(0,0,0,0.25)"


def _rrect(x: float, y: float, w: float, h: float, rx: float, fill: str) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{_STROKE}" stroke-width="0.6"/>'


def _ellipse(cx: float, cy: float, rx: float, ry: float, fill: str) -> str:
    return f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{_STROKE}" stroke-width="0.6"/>'


def _head_and_extremities() -> str:
    """Neutrale Koerperteile, identisch auf Vorder-/Rueckansicht."""
    parts = [
        _ellipse(50, 16, 10.5, 11.5, NEUTRAL),  # Kopf
        _rrect(45, 26, 10, 9, 3, NEUTRAL),  # Hals
        _ellipse(19, 121, 5, 6.5, NEUTRAL),  # Hand links
        _ellipse(81, 121, 5, 6.5, NEUTRAL),  # Hand rechts
        _rrect(33, 90, 34, 10, 8, NEUTRAL),  # Huefte-Basis
        _ellipse(39, 205, 7, 4, NEUTRAL),  # Fuss links
        _ellipse(61, 205, 7, 4, NEUTRAL),  # Fuss rechts
    ]
    return "".join(parts)


def _shoulders(color: str) -> str:
    return _ellipse(27, 44, 9.5, 8, color) + _ellipse(73, 44, 9.5, 8, color)


def _arms(color: str) -> str:
    upper = _rrect(16.5, 44, 10, 38, 5, color) + _rrect(73.5, 44, 10, 38, 5, color)
    forearm = _rrect(14.5, 81, 9, 34, 4.5, color) + _rrect(76.5, 81, 9, 34, 4.5, color)
    return upper + forearm


def _legs(color: str) -> str:
    thighs = _rrect(31, 99, 16, 50, 8, color) + _rrect(53, 99, 16, 50, 8, color)
    calves = _rrect(33, 156, 13, 44, 6, color) + _rrect(54, 156, 13, 44, 6, color)
    return thighs + calves


def _front_torso(chest_color: str, core_color: str) -> str:
    chest = _rrect(34, 40, 32, 26, 12, chest_color)
    core = _rrect(38, 63, 24, 30, 9, core_color)
    return chest + core


def _back_torso(back_color: str) -> str:
    return _rrect(32, 40, 36, 32, 12, back_color)


def _glutes(color: str) -> str:
    return _rrect(33, 92, 34, 18, 10, color)


def front_view_svg(colors: dict[str, str], height_px: int = 260) -> str:
    """colors: Muskelgruppe -> bereits aufgeloeste Farbe (aktiv oder MUSCLE_GROUP_INACTIVE_COLOR)."""
    body = (
        _legs(colors["Beine"])
        + _front_torso(colors["Brust"], colors["Core"])
        + _shoulders(colors["Schultern"])
        + _arms(colors["Arme"])
        + _head_and_extremities()
    )
    return (
        f'<svg viewBox="0 0 100 214" width="100%" height="{height_px}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vorderansicht">{body}</svg>'
    )


def back_view_svg(colors: dict[str, str], height_px: int = 260) -> str:
    body = (
        _legs(colors["Beine"])
        + _glutes(colors["Gesäß"])
        + _back_torso(colors["Rücken"])
        + _shoulders(colors["Schultern"])
        + _arms(colors["Arme"])
        + _head_and_extremities()
    )
    return (
        f'<svg viewBox="0 0 100 214" width="100%" height="{height_px}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Rueckansicht">{body}</svg>'
    )
