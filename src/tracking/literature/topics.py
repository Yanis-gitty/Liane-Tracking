from dataclasses import dataclass


@dataclass
class Topic:
    key: str
    label: str
    queries: list[str]
    keywords: list[str]  # used to filter snowballed references/citations by relevance


TOPICS: list[Topic] = [
    Topic(
        key="training_volume_periodization",
        label="Trainingsvolumen und -aufteilung 800m/1500m",
        queries=[
            "middle distance running training volume",
            "800m 1500m training periodization",
        ],
        keywords=["training volume", "periodization", "middle distance", "800m", "1500m", "training load distribution"],
    ),
    Topic(
        key="tid",
        label="Trainingsintensitatsverteilung (polarized/pyramidal/threshold)",
        queries=[
            "polarized training intensity distribution endurance",
            "pyramidal threshold training intensity distribution runners",
        ],
        keywords=["polarized", "pyramidal", "threshold training", "training intensity distribution", "TID"],
    ),
    Topic(
        key="anaerobic_speed_reserve",
        label="Anaerobic Speed Reserve und Mittelstreckenleistung",
        queries=[
            "anaerobic speed reserve middle distance running performance",
            "anaerobic speed reserve training prescription",
        ],
        keywords=["anaerobic speed reserve", "ASR", "maximal sprint speed", "middle distance performance"],
    ),
    Topic(
        key="block_periodization",
        label="Block-Periodisierung vs. klassische Periodisierung",
        queries=[
            "block periodization endurance training",
            "block periodization versus traditional periodization athletes",
        ],
        keywords=["block periodization", "traditional periodization", "mesocycle", "concentrated loading"],
    ),
    Topic(
        key="strength_plyometrics",
        label="Krafttraining/Plyometrics fur Ausdauerathleten",
        queries=[
            "strength training endurance runners performance",
            "plyometric training distance runners running economy",
        ],
        keywords=["strength training", "plyometric", "running economy", "explosive training", "resistance training endurance"],
    ),
    Topic(
        key="lactate_threshold",
        label="Laktatschwellen-Modelle (IAT, MLSS, 4mmol/Mader)",
        queries=[
            "lactate threshold determination methods runners",
            "maximal lactate steady state individual anaerobic threshold",
        ],
        keywords=["lactate threshold", "maximal lactate steady state", "MLSS", "individual anaerobic threshold", "4 mmol"],
    ),
    Topic(
        key="hrv_recovery",
        label="HRV-gestutztes Training und Recovery-Monitoring",
        queries=[
            "heart rate variability guided training athletes",
            "HRV recovery monitoring endurance athletes",
        ],
        keywords=["heart rate variability", "HRV", "recovery monitoring", "autonomic", "RMSSD"],
    ),
    Topic(
        key="overtraining",
        label="Ubertraining/Overreaching-Marker (ECSS/ACSM Konsensus)",
        queries=[
            "overtraining syndrome athletes consensus",
            "functional overreaching non-functional overreaching markers",
        ],
        keywords=["overtraining", "overreaching", "underrecovery", "unexplained underperformance", "ECSS", "ACSM"],
    ),
    Topic(
        key="session_rpe_monotony",
        label="Session-RPE, Training Monotony/Strain (Foster)",
        queries=[
            "session RPE training load monitoring",
            "training monotony strain athletes Foster",
        ],
        keywords=["session-RPE", "session RPE", "training monotony", "training strain", "Foster"],
    ),
    Topic(
        key="acwr",
        label="ACWR (Acute:Chronic Workload Ratio) inkl. methodischer Kritik",
        queries=[
            "acute chronic workload ratio injury",
            "acute chronic workload ratio methodological criticism",
        ],
        keywords=["acute:chronic workload ratio", "acute chronic workload ratio", "ACWR", "injury risk workload"],
    ),
]


def keyword_matches(text: str, topic: Topic) -> bool:
    lowered = text.lower()
    return any(kw.lower() in lowered for kw in topic.keywords)
