"""Reines HTML/CSS-Rendering fuer die Wochenansicht - kein DB-Zugriff, gut testbar
(gleiches Prinzip wie die reinen Funktionen in analysis/). Kein natives Streamlit-
Kalender-Widget vorhanden, daher serverseitig gerendertes HTML wie schon fuer die
Karten/den Header in tracking.ui.
"""

from datetime import date as date_type
from datetime import timedelta

from tracking.scheduling.models import ENTRY_TYPE_COLORS, CalendarEntry

WEEKDAY_NAMES = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTH_ABBR = ["", "Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]

GRID_START_HOUR = 6   # Raster beginnt bei 06:00 - ausserhalb 06-22 Uhr wird ohnehin nichts eingetragen
GRID_END_HOUR = 22    # ... und endet bei 22:00 (16 Stunden Spanne)
GRID_SPAN_MIN = (GRID_END_HOUR - GRID_START_HOUR) * 60
PX_PER_HOUR = 40
MIN_EVENT_HEIGHT_PCT = 2.2  # damit sehr kurze Termine noch sichtbar/klickbar bleiben


def _fmt_day(d: date_type) -> str:
    return f"{d.day}. {MONTH_ABBR[d.month]}."


def _minutes_since_grid_start(t) -> float:
    total = (t.hour - GRID_START_HOUR) * 60 + t.minute
    return max(0.0, min(float(GRID_SPAN_MIN), total))


def event_position_pct(entry: CalendarEntry) -> tuple[float, float]:
    """(top_pct, height_pct) innerhalb des Tages-Rasters (01:00-24:00)."""
    start_min = _minutes_since_grid_start(entry.start_time)
    end_min = _minutes_since_grid_start(entry.end_time)
    if end_min <= start_min:
        end_min = min(float(GRID_SPAN_MIN), start_min + 15)  # Sicherheitsnetz gegen Endzeit <= Startzeit
    top_pct = start_min / GRID_SPAN_MIN * 100
    height_pct = max(MIN_EVENT_HEIGHT_PCT, (end_min - start_min) / GRID_SPAN_MIN * 100)
    return round(top_pct, 3), round(height_pct, 3)


def build_week_grid_html(entries: list[CalendarEntry], week_start: date_type) -> str:
    """week_start muss ein Montag sein. Termine werden nicht kollisionsfrei
    nebeneinander angeordnet (bewusste Vereinfachung, siehe Plan) - bei
    Ueberschneidung liegen sie in voller Spaltenbreite uebereinander."""
    days = [week_start + timedelta(days=i) for i in range(7)]
    entries_by_day: dict[date_type, list[CalendarEntry]] = {d: [] for d in days}
    for e in entries:
        if e.date in entries_by_day:
            entries_by_day[e.date].append(e)

    grid_height_px = (GRID_END_HOUR - GRID_START_HOUR) * PX_PER_HOUR

    hour_labels = "".join(
        f'<div class="cal-hour-label" style="top:{(h - GRID_START_HOUR) / (GRID_END_HOUR - GRID_START_HOUR) * 100:.3f}%">'
        f'{h:02d}:00</div>'
        for h in range(GRID_START_HOUR, GRID_END_HOUR + 1)
    )
    gridlines = "".join(
        f'<div class="cal-gridline" style="top:{(h - GRID_START_HOUR) / (GRID_END_HOUR - GRID_START_HOUR) * 100:.3f}%"></div>'
        for h in range(GRID_START_HOUR, GRID_END_HOUR + 1)
    )

    day_cols = []
    today = date_type.today()
    for weekday_name, d in zip(WEEKDAY_NAMES, days):
        is_today = d == today
        header_class = "cal-day-header cal-day-header-today" if is_today else "cal-day-header"
        events_html = []
        for e in sorted(entries_by_day[d], key=lambda x: x.start_time):
            top_pct, height_pct = event_position_pct(e)
            color = ENTRY_TYPE_COLORS.get(e.entry_type, "#a855f7")
            time_str = f"{e.start_time.strftime('%H:%M')} - {e.end_time.strftime('%H:%M')}"
            subtitle = e.notes.strip().splitlines()[0] if e.notes.strip() else ""
            events_html.append(
                f'<a href="?edit_entry={e.id}" class="cal-event" style="top:{top_pct}%; '
                f'height:{height_pct}%; background:{color};">'
                f'<div class="cal-event-time">{time_str}</div>'
                f'<div class="cal-event-title">{e.title}</div>'
                + (f'<div class="cal-event-sub">{subtitle}</div>' if subtitle else "")
                + '</a>'
            )
        day_cols.append(f"""
        <div class="cal-day-col">
            <div class="{header_class}">{weekday_name}<br><span class="cal-day-date">{_fmt_day(d)}</span></div>
            <div class="cal-day-body" style="height:{grid_height_px}px">
                {gridlines}
                {"".join(events_html)}
            </div>
        </div>
        """)

    legend = "".join(
        f'<span class="cal-legend-item"><span class="cal-legend-dot" style="background:{color}"></span>{label}</span>'
        for label, color in [
            ("Training", ENTRY_TYPE_COLORS["training"]),
            ("Wettkampf", ENTRY_TYPE_COLORS["wettkampf"]),
            ("Uni", ENTRY_TYPE_COLORS["uni"]),
            ("Termin", ENTRY_TYPE_COLORS["termin"]),
        ]
    )

    html = f"""
    <style>
    .cal-grid {{ display: flex; align-items: flex-start; }}
    .cal-hour-col {{ width: 46px; flex-shrink: 0; position: relative; }}
    .cal-hour-col-spacer {{ height: 48px; }}
    .cal-hour-label {{
        position: absolute; right: 6px; transform: translateY(-50%);
        font-size: 0.7rem; color: #898781;
    }}
    .cal-day-col {{ flex: 1; min-width: 0; border-left: 1px solid rgba(255,255,255,0.08); }}
    .cal-day-header {{
        height: 48px; display: flex; flex-direction: column; align-items: center; justify-content: center;
        font-size: 0.8rem; color: #c3c2b7; text-align: center; line-height: 1.3;
        border-bottom: 1px solid rgba(255,255,255,0.08);
    }}
    .cal-day-header-today {{ color: #a855f7; font-weight: 700; }}
    .cal-day-date {{ font-weight: 700; }}
    .cal-day-body {{ position: relative; }}
    .cal-gridline {{ position: absolute; left: 0; right: 0; border-top: 1px solid rgba(255,255,255,0.06); }}
    a.cal-event, a.cal-event:link, a.cal-event:visited, a.cal-event:hover {{
        position: absolute; left: 2px; right: 2px; border-radius: 6px; padding: 3px 6px;
        overflow: hidden; text-decoration: none !important; color: #ffffff !important; display: block;
        box-shadow: 0 1px 3px rgba(0,0,0,0.4); border: 1px solid rgba(255,255,255,0.15);
    }}
    .cal-event-time, .cal-event-title, .cal-event-sub {{ text-decoration: none !important; color: #ffffff !important; }}
    .cal-event-time {{ font-size: 0.65rem; opacity: 0.85; }}
    .cal-event-title {{ font-size: 0.72rem; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .cal-event-sub {{ font-size: 0.65rem; opacity: 0.85; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .cal-legend {{ margin-top: 0.8rem; display: flex; gap: 1.2rem; flex-wrap: wrap; }}
    .cal-legend-item {{ font-size: 0.8rem; color: #c3c2b7; display: inline-flex; align-items: center; gap: 0.4rem; }}
    .cal-legend-dot {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}
    </style>
    <div class="cal-grid">
        <div class="cal-hour-col">
            <div class="cal-hour-col-spacer"></div>
            <div class="cal-day-body" style="height:{grid_height_px}px">{hour_labels}</div>
        </div>
        {"".join(day_cols)}
    </div>
    <div class="cal-legend">{legend}</div>
    """
    # st.markdown() interpretiert Zeilen mit >=4 Leerzeichen Einrueckung als CommonMark-
    # Codeblock statt als rohes HTML - jede Zeile wird deshalb linksbuendig gemacht,
    # bevor sie an st.markdown(unsafe_allow_html=True) geht.
    return "\n".join(line.strip() for line in html.split("\n"))
