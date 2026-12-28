"""The beholder dashboard: skill experience history in the browser.

Charts how many skills are moving (a pool above 0) at every ;xp tick —
the measure a training run is judged by — and plots mindstate and
rank over time per character and skill, with a
sortable table of the latest learning queue — the historical companion
to the GUI's live Experience dock — and a Circle-gates table computing
what blocks the next circle from the latest ;sheet snapshot. Data
comes from the SQLite log the ;xp and ;sheet scripts write
(~/.revenant/history.db; override REVENANT_HISTORY_DB). Run with `uv run
beholder` and open http://127.0.0.1:8050.
"""

import argparse
import sqlite3
from datetime import datetime, timedelta, timezone

import dash_ag_grid as dag
from dash import Dash, Input, Output, dcc, html

from beholder import data
from beholder.figures import (
    INK,
    MUTED,
    SURFACE,
    dock_figure,
    mindstate_figure,
    moving_figure,
    rexp_figure,
    series_figure,
    stats_figure,
    wealth_figure,
)

# The circle-gates view computes with the client package's requirement
# tables; a standalone beholder install without it just hides the view.
try:
    from client.game import circles
except ImportError:  # pragma: no cover — the workspace always has it
    circles = None

# Age is the current Elanthian year minus the birth year, so the panel
# needs the calendar; without it the identity line simply omits age.
try:
    from client.game import eltime
except ImportError:  # pragma: no cover — the workspace always has it
    eltime = None

REFRESH_MS = 60_000  # matches the ;xp snapshot interval


def grid(grid_id, columns, filterable=False):
    """One themed data grid. dash-ag-grid replaced the deprecated
    dash_table.DataTable (#39): sorting is native by default, filtering
    is per-column, and the dark chrome lives in assets/beholder.css
    (the .ag-theme-alpine-dark overrides). Callbacks feed `rowData`."""
    return dag.AgGrid(
        id=grid_id,
        columnDefs=[
            {
                "field": column["id"],
                "headerName": column["name"],
                "filter": filterable,
                # The first column carries the names (skills, stats) —
                # give it double width so they don't truncate.
                "flex": 2 if column is columns[0] else 1,
            }
            for column in columns
        ],
        className="ag-theme-alpine-dark",
        dashGridOptions={"domLayout": "autoHeight"},
    )


TABLE_COLUMNS = [
    {"name": "Skill", "id": "skill_name"},
    {"name": "Rank", "id": "rank"},
    {"name": "Percent", "id": "percent"},
    {"name": "Mindstate", "id": "mindstate"},
]

STAT_COLUMNS = [
    {"name": "Stat", "id": "stat"},
    {"name": "Value", "id": "value"},
    {"name": "\u0394", "id": "gained"},
]

SHEET_COLUMNS = [
    {"name": "Skill", "id": "skill_name"},
    {"name": "Rank", "id": "rank"},
    {"name": "Percent", "id": "percent"},
    {"name": "\u0394 rank", "id": "gained"},
]

SPELL_COLUMNS = [
    {"name": "Spell", "id": "name"},
    {"name": "Abbrev", "id": "abbrev"},
    {"name": "Kind", "id": "kind"},
    {"name": "Chapter", "id": "chapter"},
]

WEALTH_COLUMNS = [
    {"name": "Kind", "id": "kind"},
    {"name": "Bank", "id": "bank"},
    {"name": "Currency", "id": "currency"},
    {"name": "Copper", "id": "copper"},
]

CIRCLE_COLUMNS = [
    {"name": "Set", "id": "category"},
    {"name": "Requirement", "id": "label"},
    {"name": "Skill", "id": "skill"},
    {"name": "Have", "id": "have"},
    {"name": "Need", "id": "need"},
]


def circle_gates(character):
    """Rows and note for the circle-gates view: what the guildleader
    would say gates the next circle, from the latest ;sheet snapshot."""
    if circles is None or not character:
        return [], ""
    snapshot = query(data.sheet_snapshot, character, default=None)
    if snapshot is None:
        return [], "No sheet snapshot yet — run ;sheet once in revenant."
    logged_at, circle, guild, ranks = snapshot
    if circle is None or guild is None:
        return [], "Snapshot predates circle/guild tracking — run ;sheet once."
    unmet = circles.gates(ranks, circle, guild)
    if unmet is None:
        return [], circles.explain_no_gates(guild).capitalize() + "."
    note = (
        f"{guild}, circle {circle} → {circle + 1} — "
        f"from the sheet snapshot at {logged_at}"
    )
    if not unmet:
        return [], f"Nothing gates the next circle. {note}"
    # The table's skill column carries a tied slot as one choice (#195).
    rows = [
        {key: value for key, value in gate.items() if key != "tied"}
        | {"skill": circles.holders(gate) or "—"}
        for gate in unmet
    ]
    return rows, note


def query(fn, *args, default):
    """Run one data query on a fresh connection; `default` when the
    database is missing or has no mindstate table (;xp has never run)."""
    try:
        connection = data.connect()
    except sqlite3.OperationalError:
        return default
    try:
        return fn(connection, *args)
    except sqlite3.OperationalError:
        return default
    finally:
        connection.close()


def serve_layout():
    """Built per page load, so a refresh sees new characters."""
    names = query(data.characters, default=[])
    character = query(data.latest_character, default=None)
    hint = (
        ""
        if names
        else f"No history yet in {data.database_path()} — run ;xp in revenant first."
    )
    return html.Div(
        [
            html.H2("Beholder"),
            html.P(hint, id="empty-hint"),
            html.Label("Character"),
            dcc.Dropdown(id="char-dropdown", options=names, value=character),
            dcc.Graph(id="moving-plot"),
            html.Label("Skills"),
            dcc.Dropdown(id="skills-dropdown", multi=True),
            dcc.Graph(id="mindstate-plot"),
            html.P(id="as-of"),
            grid("exp-table", TABLE_COLUMNS, filterable=True),
            html.H3("Circle gates"),
            html.P(id="circle-note"),
            grid("circle-table", CIRCLE_COLUMNS),
            html.H3("Character sheet"),
            html.P(id="identity-note"),
            html.P(id="sheet-note", style={"color": MUTED}),
            html.Div(
                [
                    html.Div(
                        grid("stats-table", STAT_COLUMNS),
                        style={"flex": "0 0 18rem"},
                    ),
                    html.Div(
                        [
                            dcc.Graph(id="circle-plot"),
                            dcc.Graph(id="tdp-plot"),
                            dcc.Graph(id="rexp-plot"),
                        ],
                        style={"flex": "1", "minWidth": "0"},
                    ),
                ],
                style={"display": "flex", "gap": "1rem", "alignItems": "flex-start"},
            ),
            dcc.Graph(id="stats-plot"),
            html.H3("Spells"),
            html.P(id="spells-note", style={"color": MUTED}),
            grid("spells-table", SPELL_COLUMNS, filterable=True),
            html.H3("Wealth"),
            html.P(id="wealth-note", style={"color": MUTED}),
            html.Div(
                [
                    html.Div(
                        grid("wealth-table", WEALTH_COLUMNS),
                        style={"flex": "0 0 18rem"},
                    ),
                    html.Div(
                        dcc.Graph(id="wealth-plot"),
                        style={"flex": "1", "minWidth": "0"},
                    ),
                ],
                style={"display": "flex", "gap": "1rem", "alignItems": "flex-start"},
            ),
            html.H3("Full skill roster"),
            grid("sheet-table", SHEET_COLUMNS, filterable=True),
            dcc.Interval(id="refresh", interval=REFRESH_MS),
        ],
        style={"maxWidth": "60rem", "margin": "0 auto", "fontFamily": "sans-serif"},
    )


def page(inner):
    """Pin the page to revenant's dark surface regardless of the
    browser's light/dark preference."""
    return html.Div(
        inner,
        style={
            "backgroundColor": SURFACE,
            "color": INK,
            "minHeight": "100vh",
            "padding": "1rem",
        },
    )


app = Dash(__name__, title="Beholder")
app.layout = lambda: page(serve_layout())


@app.server.route("/dock")
def dock():
    """The embeddable compact view: ?character=X&hours=6, both optional
    (latest-logged character, six hours). Self-refreshes every minute."""
    import plotly.io
    from flask import request

    character = request.args.get("character")
    if not character:
        character = query(data.latest_character, default=None)
    try:
        hours = float(request.args.get("hours", 6))
    except ValueError:
        hours = 6.0
    body = None
    if character:
        since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        series = query(data.history_since, character, since, default={})
        if series:
            body = plotly.io.to_html(
                dock_figure(series, character),
                include_plotlyjs=True,
                full_html=False,
                default_height="100vh",
            )
    if body is None:
        who = character or "anyone"
        body = (
            f"<p style='color:#8a8a96;font-family:sans-serif;padding:1rem'>"
            f"No recent history for {who} — climb something.</p>"
        )
    return (
        "<!DOCTYPE html><html><head>"
        '<meta http-equiv="refresh" content="60">'
        "<style>html,body{margin:0;background:#17171d;height:100%}</style>"
        f"</head><body>{body}</body></html>"
    )


@app.callback(
    Output("skills-dropdown", "options"),
    Output("skills-dropdown", "value"),
    Input("char-dropdown", "value"),
)
def update_skill_choices(character):
    """Offer every skill with history; preselect the ones that learned
    in the character's last day, else the latest tick's: every skill
    ;xp logged, since it writes them all each minute."""
    if not character:
        return [], []
    options = query(data.skills, character, default=[])
    chosen = query(data.skills_learning, character, default=[])
    if not chosen:
        latest = query(data.latest_snapshot, character, default=[])
        chosen = [row["skill_name"] for row in latest]
    return options, chosen


@app.callback(
    Output("exp-table", "rowData"),
    Output("as-of", "children"),
    Input("char-dropdown", "value"),
    Input("refresh", "n_intervals"),
)
def update_table(character, _tick):
    if not character:
        return [], ""
    latest = query(data.latest_snapshot, character, default=[])
    as_of = f"as of {latest[0]['logged_at']}" if latest else ""
    return latest, as_of


@app.callback(
    Output("circle-table", "rowData"),
    Output("circle-note", "children"),
    Input("char-dropdown", "value"),
    Input("refresh", "n_intervals"),
)
def update_circle_gates(character, _tick):
    return circle_gates(character)


@app.callback(
    Output("sheet-note", "children"),
    Output("stats-table", "rowData"),
    Output("sheet-table", "rowData"),
    Output("circle-plot", "figure"),
    Output("tdp-plot", "figure"),
    Output("rexp-plot", "figure"),
    Output("stats-plot", "figure"),
    Input("char-dropdown", "value"),
    Input("refresh", "n_intervals"),
)
def update_sheet(character, _tick):
    """The character-sheet view (#61): newest roster and stats with
    deltas since the previous ;sheet snapshot, and progression over
    time — circle & favors, TDPs, rested experience, per-stat lines."""
    no_rexp = {"times": [], "stored": [], "usable": [], "refresh": []}
    empty = (
        series_figure([], [], "Circle & favors", ""),
        series_figure([], [], "TDPs", ""),
        rexp_figure(no_rexp, character),
        stats_figure({}, character),
    )
    if not character:
        return "", [], [], *empty
    sheet = query(data.sheet_with_deltas, character, default=None)
    if sheet is None:
        return (
            "No sheet snapshot yet — run ;sheet once in revenant.",
            [],
            [],
            *empty,
        )
    logged_at, roster = sheet
    stats_now = query(data.stats_with_deltas, character, default=None)
    header = query(data.sheet_snapshot, character, default=None)
    lead = ""
    if header and header[1] is not None:
        lead = f"{header[2]}, circle {header[1]} — "
    note = f"{lead}snapshot at {logged_at}; \u0394 is change since the previous one"
    progression = query(
        data.sheet_history,
        character,
        default={"times": [], "circle": [], "tdps": [], "favors": []},
    )
    stat_series = query(data.stats_history, character, default={})
    rested = query(data.rexp_history, character, default=no_rexp)
    return (
        note,
        stats_now[1] if stats_now else [],
        roster,
        series_figure(
            progression["times"],
            [("Circle", progression["circle"]), ("Favors", progression["favors"])],
            "Circle & favors",
            "",
        ),
        series_figure(
            progression["times"], [("TDPs", progression["tdps"])], "TDPs", ""
        ),
        rexp_figure(rested, character),
        stats_figure(stat_series, character),
    )


@app.callback(
    Output("spells-note", "children"),
    Output("spells-table", "rowData"),
    Input("char-dropdown", "value"),
    Input("refresh", "n_intervals"),
)
def update_spells(character, _tick):
    """Known spells, cantrips and feats from the newest SPELL snapshot,
    with the slots left (#136)."""
    if not character:
        return "", []
    known = query(data.spells, character, default={"rows": [], "slots": None})
    if not known["rows"] and known["slots"] is None:
        return "No SPELL snapshot yet — ;sheet records one every three hours.", []
    counts = {}
    for row in known["rows"]:
        counts[row["kind"]] = counts.get(row["kind"], 0) + 1
    summary = ", ".join(f"{count} {kind}" for kind, count in sorted(counts.items()))
    slots = known["slots"]
    note = summary + (f"; {slots} spell slot(s) free" if slots is not None else "")
    return note, known["rows"]


@app.callback(
    Output("wealth-note", "children"),
    Output("wealth-table", "rowData"),
    Output("wealth-plot", "figure"),
    Input("char-dropdown", "value"),
    Input("refresh", "n_intervals"),
)
def update_wealth(character, _tick):
    """Carried coin and debt from the latest ;sheet snapshot, with the
    carried history charted per currency (in copper)."""
    empty = series_figure([], [], "Carried coin", "copper")
    if not character:
        return "", [], empty
    current = query(data.wealth_current, character, default=None)
    if current is None:
        return "No wealth snapshot yet — run ;sheet once in revenant.", [], empty
    logged_at, rows = current
    history = query(data.wealth_history, character, default={})
    return f"snapshot at {logged_at}", rows, wealth_figure(history, character)


@app.callback(
    Output("moving-plot", "figure"),
    Input("char-dropdown", "value"),
    Input("refresh", "n_intervals"),
)
def update_moving(character, _tick):
    """The skills-moving chart, from every ;xp tick of the character."""
    empty = {"times": [], "moving": [], "tracked": []}
    if not character:
        return moving_figure(empty, character)
    return moving_figure(query(data.skills_moving, character, default=empty), character)


@app.callback(
    Output("mindstate-plot", "figure"),
    Input("char-dropdown", "value"),
    Input("skills-dropdown", "value"),
    Input("refresh", "n_intervals"),
)
def update_plot(character, skill_names, _tick):
    if not character or not skill_names:
        return mindstate_figure({}, character)
    series = query(data.history, character, skill_names, default={})
    windows = query(data.rexp_windows, character, default=[])
    return mindstate_figure(series, character, windows)


def describe_identity(row, now=None):
    """The identity line: race, gender, guild, circle, age, birthday.

    Only what the snapshot actually holds — rows taken before the
    identity columns existed carry NULLs, and a standalone beholder has
    no eltime to date the year with, so both simply drop their part
    rather than showing blanks.
    """
    if not row:
        return ""
    bits = [row["character_name"]]
    for key in ("race", "gender", "guild"):
        if row.get(key):
            bits.append(str(row[key]))
    if row.get("circle") is not None:
        bits.append(f"circle {row['circle']}")
    year = row.get("birth_year")
    if year is not None:
        # Year 0 is a real birth date, not a missing one (#115): a
        # character that never finished creation is as old as the
        # calendar, and that is worth showing, not hiding.
        if eltime is not None:
            current = eltime.elanthian_now(now).year
            bits.append(f"age {current - year}")
        bits.append(f"born {row['birth_day']}/{row['birth_month']} of {year}")
    return " · ".join(bits)


@app.callback(
    Output("identity-note", "children"),
    Input("char-dropdown", "value"),
    Input("refresh", "n_intervals"),
)
def update_identity(character, _tick):
    """Who the character is, from the newest ;sheet snapshot (#116)."""
    if not character:
        return ""
    row = query(data.identity, character, default=None)
    if not row:
        return ""
    return describe_identity(row)


def main(argv=None):
    argparser = argparse.ArgumentParser(description=__doc__)
    argparser.add_argument("--host", default="127.0.0.1")
    argparser.add_argument("--port", type=int, default=8050)
    argparser.add_argument("--debug", action="store_true")
    args = argparser.parse_args(argv)
    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
