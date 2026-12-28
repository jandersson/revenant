"""The dashboard's charts and its palette: each takes one query's rows
from data.py and gives a figure; app.py lays them out."""

import zlib
from datetime import datetime, timedelta

import plotly.graph_objects as go
from plotly.subplots import make_subplots


# Revenant's identity: dark surfaces and amber chrome, matching the GUI.
# Series colors are NOT the brand pastels — they are a categorical set
# validated for the dark surface (dataviz six checks: lightness band,
# chroma floor, CVD separation, normal-vision floor, contrast).
SURFACE = "#17171d"  # page and figure paper
PANEL = "#1e1e26"  # plot area, table chrome
GRID = "#2a2a34"
INK = "#c8c8d0"
MUTED = "#8a8a96"
ACCENT = "#d8b465"  # revenant amber: chrome only, never a series color
COLORWAY = [
    "#3987e5",
    "#d95926",
    "#199e70",
    "#c98500",
    "#d55181",
    "#008300",
    "#9085e9",
    "#e66767",
]


def themed(figure, title):
    """The shared chart chrome: dark surfaces, recessive grid, validated
    colorway. Specific figures set their own axes first; this merges."""
    figure.update_layout(
        title={"text": title, "font": {"color": INK, "size": 15}, "x": 0.02},
        paper_bgcolor=SURFACE,
        plot_bgcolor=PANEL,
        font={"color": INK},
        colorway=COLORWAY,
        margin={"l": 50, "r": 16, "t": 44, "b": 36},
    )
    figure.update_xaxes(gridcolor=GRID, linecolor=GRID, zerolinecolor=GRID)
    figure.update_yaxes(gridcolor=GRID, linecolor=GRID, zerolinecolor=GRID)
    return figure


REXP_SHADE = "rgba(216, 180, 101, 0.18)"  # the RT gold, faint
OPEN_DAYS = 3  # the range both time charts open on; "all" is a click away


def recent_range(times):
    """The x range a time chart opens on: its last OPEN_DAYS, or the
    whole history when it is shorter. None without data (autorange).
    One stray old tick otherwise squashed a week's training against
    the right edge. ISO UTC strings compare as time."""
    if not times:
        return None
    newest = max(times)
    start = (datetime.fromisoformat(newest) - timedelta(days=OPEN_DAYS)).isoformat()
    return [max(start, min(times)), newest]


STRIP_HEIGHT = 64  # px per skill in the mindstate strips
RANGE_SELECTOR = {
    "bgcolor": PANEL,
    "activecolor": GRID,
    "font": {"color": INK},
    "x": 1.0,
    "xanchor": "right",
    "y": 1.02,
    "yanchor": "bottom",
    "buttons": [
        {"count": 1, "label": "1d", "step": "day", "stepmode": "backward"},
        {"count": 3, "label": "3d", "step": "day", "stepmode": "backward"},
        {"step": "all"},
    ],
}


def skill_color(skill):
    """A skill's line colour, the same whatever else is selected: by
    sort position, Trading changed colour with every selection. Each
    strip is labelled, so two skills sharing a colour mislead no one."""
    return COLORWAY[zlib.crc32(skill.encode()) % len(COLORWAY)]


def mindstate_figure(series, character, windows=()):
    """Mindstate over time as small multiples: one strip per skill on a
    shared time axis, named at its right end, with 1d/3d/all range
    buttons. In one plot ten lines crossed, and a rise in one read as a
    fall in another of nearly the same colour; no palette keeps more
    than three crossing lines apart (the dataviz all-pairs check).
    `windows` are (start, end) ISO pairs shaded gold in every strip:
    when rested experience was burning, ranks came three times as fast
    (#106), so a slope inside a window is not the same slope outside
    one. The legend names the shading once."""
    title = f"Mindstate over time — {character}" if character else "Mindstate over time"
    skills = sorted(series)
    if not skills:
        return themed(go.Figure(), title)
    figure = make_subplots(
        rows=len(skills),
        cols=1,
        shared_xaxes=True,
        vertical_spacing=8 / (len(skills) * STRIP_HEIGHT),
    )
    for row, skill in enumerate(skills, start=1):
        points = series[skill]
        figure.add_trace(
            go.Scatter(
                x=points["times"],
                y=points["mindstate"],
                name=skill,
                mode="lines",
                line={"color": skill_color(skill), "width": 1.5},
                hovertemplate="%{y} mindstate, rank %{customdata}<extra>%{fullData.name}</extra>",
                customdata=points["rank"],
                showlegend=False,
            ),
            row=row,
            col=1,
        )
        figure.add_annotation(
            text=skill,
            xref="x domain",
            yref="y domain",
            x=1,
            y=0.5,
            xanchor="left",
            xshift=8,
            showarrow=False,
            font={"color": INK, "size": 12},
            row=row,
            col=1,
        )
    for start, end in windows:
        figure.add_vrect(
            x0=start,
            x1=end,
            fillcolor=REXP_SHADE,
            line_width=0,
            layer="below",
            row="all",
            col=1,
        )
    if windows:
        figure.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                name="Rested 3x",
                mode="markers",
                marker={"symbol": "square", "size": 14, "color": REXP_SHADE},
                hoverinfo="skip",
            ),
            row=1,
            col=1,
        )
    times = [moment for points in series.values() for moment in points["times"]]
    figure.update_xaxes(type="date", range=recent_range(times))
    figure.update_xaxes(title_text="Time (UTC)", row=len(skills), col=1)
    figure.update_yaxes(range=[0, 34], tickvals=[34], fixedrange=True)
    figure.update_layout(
        xaxis={"rangeselector": RANGE_SELECTOR},
        height=len(skills) * STRIP_HEIGHT + 110,
        legend={"x": 1.0, "xanchor": "left", "y": 1.02, "yanchor": "bottom"},
    )
    themed(figure, title)
    figure.update_layout(margin={"r": 130})
    return figure


def moving_figure(series, character):
    """Skills moving over time — the measure a training run is judged
    by: how many skills have something in their pool, one reading a
    minute, with the same 1d/3d/all buttons as the mindstate plot."""
    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=series["times"],
            y=series["moving"],
            name="Skills moving",
            mode="lines",
            line={"width": 2},
            customdata=series["tracked"],
            hovertemplate="%{y} of %{customdata} skills moving<extra></extra>",
        )
    )
    top = max(series["tracked"], default=0)
    figure.update_layout(
        xaxis={
            "title": "Time (UTC)",
            "type": "date",
            "range": recent_range(series["times"]),
            "rangeselector": RANGE_SELECTOR,
        },
        yaxis={"title": "Skills with a pool", "range": [0, top or None]},
        showlegend=False,
        height=260,
    )
    return themed(
        figure,
        f"Skills moving — {character}" if character else "Skills moving",
    )


def series_figure(times, named_values, title, y_title):
    """One small single-axis chart (never dual-axis): one line per
    (name, values); a lone series shows no legend — the title names it."""
    figure = go.Figure()
    for name, values in named_values:
        figure.add_trace(
            go.Scatter(
                x=times,
                y=values,
                name=name,
                mode="lines+markers",
                line={"width": 2},
                marker={"size": 8},
            )
        )
    figure.update_layout(
        xaxis={"title": "", "type": "date"},
        yaxis={"title": y_title, "rangemode": "tozero"},
        showlegend=len(named_values) > 1,
        height=230,
    )
    return themed(figure, title)


def rexp_figure(history, character):
    """Rested experience banked and usable, in hours, over the sheet
    snapshots (#106)."""
    return series_figure(
        history["times"],
        [("Stored", history["stored"]), ("Usable this cycle", history["usable"])],
        f"Rested experience — {character}" if character else "Rested experience",
        "hours",
    )


def value_lines(series):
    """A line per name in `series` ({name: {"times", "values"}})."""
    figure = go.Figure()
    for name in sorted(series):
        points = series[name]
        figure.add_trace(
            go.Scatter(
                x=points["times"],
                y=points["values"],
                name=name,
                mode="lines+markers",
                line={"width": 2},
                marker={"size": 8},
            )
        )
    return figure


def wealth_figure(history, character):
    """The coin carried over time, a line per currency."""
    figure = value_lines(history)
    figure.update_layout(
        xaxis={"title": "Time (UTC)", "type": "date"},
        yaxis={"title": "Copper", "rangemode": "tozero"},
        height=240,
    )
    return themed(figure, f"Carried coin — {character}")


def stats_figure(series, character):
    """Per-stat progression: one line per stat, shared axis."""
    figure = value_lines(series)
    figure.update_layout(
        xaxis={"title": "Time (UTC)", "type": "date"},
        yaxis={"title": "Stat value"},
        height=280,
    )
    return themed(
        figure, f"Stats over time — {character}" if character else "Stats over time"
    )


def dock_figure(series, character):
    """The compact dock plot: one character's recent mindstate, chrome
    stripped and margins trimmed for a 300-500px dock (issue #59)."""
    figure = go.Figure()
    for skill in sorted(series):
        points = series[skill]
        figure.add_trace(
            go.Scatter(
                x=points["times"], y=points["mindstate"], name=skill, mode="lines"
            )
        )
    figure.update_layout(
        title={"text": f"{character} — mindstate", "font": {"size": 13}},
        margin={"l": 30, "r": 8, "t": 34, "b": 22},
        paper_bgcolor=SURFACE,
        plot_bgcolor=PANEL,
        font={"color": INK, "size": 10},
        yaxis={"range": [0, 34], "gridcolor": GRID},
        xaxis={"gridcolor": GRID},
        legend={"orientation": "h", "y": -0.15},
        showlegend=len(series) <= 8,
    )
    return figure
