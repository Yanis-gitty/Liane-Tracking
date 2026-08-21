"""Feste Text-Bausteine fuer die Belastungssteuerung/TID/Sleep/Readiness-Abschnitte:
je Kennzahl eine statische Erklaerung, eine aus Rohwerten zusammengesetzte
tagesaktuelle Begruendung, und eine regelbasierte Handlungsempfehlung. Alles
Lookup-Tabellen/feste Satzbausteine - nichts wird generiert.
"""

from collections.abc import Callable

RECOMMENDATION_DISCLAIMER = " (regelbasierte Einordnung, kein Ersatz fuer Trainerentscheidungen)"

STATIC_EXPLANATIONS = {
    "acwr": "Das Akute-Chronische-Belastungsverhaeltnis (ACWR) setzt deine Trainingslast "
            "der letzten 7 Tage (akut) ins Verhaeltnis zum Schnitt der letzten 28 Tage "
            "(chronisch) - beide aus Session-RPE mal Trainingsdauer pro Tag berechnet "
            "(Foster 2001). Ein Wert von 1.0 heisst: die aktuelle Woche entspricht genau "
            "deinem gewohnten Schnitt. 0.8-1.3 gilt als Sweet-Spot (Belastung passt zur "
            "bisherigen Gewoehnung); deutlich darueber (>1.5) bedeutet einen schnellen "
            "Belastungsanstieg, deutlich darunter kann auf ungewollten Trainingsrueckgang "
            "hindeuten.",
    "monotony": "Trainingsmonotonie (Foster 1998) misst, wie gleichfoermig deine taegliche "
                "Belastung ueber die letzten 7 Tage war: Durchschnittliche Tageslast "
                "geteilt durch deren Streuung (Standardabweichung). Ein hoher Wert heisst, "
                "harte und leichte Tage unterscheiden sich kaum - selbst bei moderater "
                "Gesamtbelastung fehlt dann die Erholungsvariabilitaet zwischen den "
                "Einheiten. Werte ueber 2.0 gelten als Risikomarker fuer Uebertraining, "
                "Erkrankung oder Verletzung, da gleichfoermige Reize ohne Schwankung die "
                "Anpassungsfaehigkeit ueberfordern koennen.",
    "tagesbelastung": "Die Tagesbelastung fasst kardiovaskulaere und muskulaere "
                       "Beanspruchung eines einzelnen Trainingstages auf einer 0-21-Skala "
                       "zusammen (angelehnt an WHOOP Strain): 0 = keine nennenswerte "
                       "Belastung, 21 = die hoechste in deiner eigenen 90-Tage-Historie "
                       "gemessene Belastung. Die Skala ist relativ zu dir selbst, nicht "
                       "absolut zwischen Athlet:innen vergleichbar - sie nutzt dieselbe "
                       "Session-RPE-mal-Dauer-Tageslast wie ACWR/Monotony, hier als "
                       "Perzentilrang innerhalb der letzten 90 Tage statt als Verhaeltniszahl.",
    "tid": "Zeigt, wie viel Zeit in den drei Intensitaetszonen verbracht wurde, verglichen "
           "mit dem 80/20-Polarized-Zielmodell (Seiler 2010).",
}

_ACWR_ZONE_PHRASES = {
    "unter Sweet-Spot (evtl. Trainingsreiz zu gering)": "niedrig (unter dem Sweet-Spot)",
    "Sweet-Spot (0.8-1.3)": "im Sweet-Spot",
    "erhoehtes Risiko (1.3-1.5)": "erhoeht",
    "hohes Risiko (>1.5)": "deutlich erhoeht",
}


def reasoning_for_acwr(acwr_result: dict) -> str:
    acute = acwr_result.get("acute_avg_daily_load")
    chronic = acwr_result.get("chronic_avg_daily_load")
    zone = acwr_result.get("zone", "")
    phrase = _ACWR_ZONE_PHRASES.get(zone, zone)
    if not acute or not chronic:
        return f"ACWR ist {phrase} - noch nicht genug Daten fuer eine detaillierte Begruendung."
    pct = (acute - chronic) / chronic * 100
    direction = "ueber" if pct >= 0 else "unter"
    return (f"ACWR ist {phrase}, weil die letzten 7 Tage im Schnitt {abs(pct):.0f}% "
            f"{direction} dem 28-Tage-Schnitt lagen.")


def reasoning_for_monotony(monotony_result: dict) -> str:
    monotony = monotony_result.get("monotony")
    if monotony is None:
        return "Monotony aktuell nicht berechenbar (zu wenig Streuung oder fehlende Daten)."
    if monotony > 2.0:
        return (f"Monotony ist erhoeht ({monotony}), weil die taegliche Belastung der "
                "letzten 7 Tage kaum variiert hat.")
    return f"Monotony ist unauffaellig ({monotony}) - die Belastung wechselt sich sinnvoll mit leichteren Tagen ab."


def reasoning_for_tagesbelastung(value: float | None) -> str:
    if value is None:
        return "Tagesbelastung aktuell nicht berechenbar."
    if value >= 15:
        return f"Tagesbelastung {value}/21 - eine der hoechsten Belastungen der letzten 90 Tage."
    if value >= 8:
        return f"Tagesbelastung {value}/21 - moderate Belastung im Vergleich zu den letzten 90 Tagen."
    return f"Tagesbelastung {value}/21 - niedrige Belastung im Vergleich zu den letzten 90 Tagen."


def reasoning_for_tid(tid_result: dict) -> str:
    dev = tid_result.get("deviation_pct_points")
    if not dev:
        return "Noch keine Trainingsintensitaetsverteilung berechenbar."
    worst_zone = max(dev, key=lambda z: abs(dev[z]))
    delta = dev[worst_zone]
    direction = "ueber" if delta > 0 else "unter"
    return f"{worst_zone} weicht am staerksten vom Ziel ab ({abs(delta):.1f}pp {direction} dem Polarized-Zielwert)."


# (Bereich, Bedingung(context) -> bool, Empfehlungstext) - erster Treffer je Bereich gewinnt.
# Empfehlungen zur Bestaetigung vorgeschlagen, siehe Plan - hier zentral erweiterbar.
RECOMMENDATION_RULES: list[tuple[str, Callable[[dict], bool], str]] = [
    ("readiness", lambda c: c.get("score") is not None and c["score"] < 20,
     "Heute Pause oder nur sehr lockere Bewegung; bei anhaltenden Beschwerden Ruecksprache mit Physio/Arzt"),
    ("readiness", lambda c: c.get("score") is not None and 20 <= c["score"] < 40
     and c.get("acwr_zone") == "hohes Risiko (>1.5)",
     "Intensitaet reduzieren, lockeren Dauerlauf statt geplanter Intervalle"),
    ("readiness", lambda c: c.get("score") is not None and c["score"] >= 80,
     "Geplante Einheit wie vorgesehen durchfuehren"),
    ("readiness", lambda c: c.get("score") is not None,
     "Training wie geplant, auf Warnsignale waehrend der Einheit achten"),

    ("belastung", lambda c: c.get("acwr_zone") == "hohes Risiko (>1.5)",
     "Belastungsanstieg bremsen, naechste harte Einheit verschieben"),
    ("belastung", lambda c: (c.get("monotony") or 0) > 2.0
     and c.get("acwr_zone") != "unter Sweet-Spot (evtl. Trainingsreiz zu gering)",
     "Mehr Abwechslung: harte/leichte Tage staerker unterscheiden"),
    ("belastung", lambda c: c.get("acwr_zone") == "Sweet-Spot (0.8-1.3)" and (c.get("monotony") or 0) <= 2.0,
     "Belastungssteuerung im gruenen Bereich, wie geplant weitermachen"),

    ("tid", lambda c: c.get("deviations") and max((abs(v) for v in c["deviations"].values()), default=0) > 5,
     "Mehr lockere Kilometer statt Tempo einbauen, Richtung 80/20"),
    ("tid", lambda c: c.get("deviations") and all(abs(v) <= 5 for v in c["deviations"].values()),
     "Verteilung passt zum Polarized-Modell, so beibehalten"),

    ("sleep", lambda c: (c.get("performance") is not None and c["performance"] < 70)
     and (c.get("prev_day_strain") or 0) > 14,
     "Heute auf intensive Einheiten verzichten, Regeneration priorisieren"),
    ("sleep", lambda c: c.get("performance") is not None and c["performance"] >= 95,
     "Schlaf aktuell kein limitierender Faktor"),
]


def get_recommendation(bereich: str, context: dict) -> str | None:
    for rule_bereich, predicate, text in RECOMMENDATION_RULES:
        if rule_bereich != bereich:
            continue
        if predicate(context):
            return text + RECOMMENDATION_DISCLAIMER
    return None
