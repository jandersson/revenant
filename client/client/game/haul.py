"""A caravan or a guild pack animal walked room by room, waited for at
every step (trade.lic's take_caravan_to): ;trade brings its caravan in
when a lead stops short of the outpost, ;commodities walks the pack
animal the guild lends with a pit's goods (#557).

TELL <it> TO FOLLOW ("You grab hold of your lumbering auroch's harness
and make it follow." for an animal, the driver's order for a caravan),
then each move waits for "Your lumbering auroch ..., following you."
Alfren's Ferry and the Faldesu's are ridden with it aboard (a fare the
purse lacks fetched by ;bank, the caravan told to wait at the dock), the
Obsidian Pass gondola and the Hvaral–Muspar'i sand barge too, and
Arnshal Keep's west gate is passed with the passport shown (one fetched
at Therenborough's Ibec Hall while the caravan waits, #555); a scripted
edge it cannot follow ends the walk before it starts.
"""

import re

from client.game import flight, rides, travel, walker
from client.game.act import ask
from client.game.mapdb import (
    PASSAGE_SECONDS,
    passage_end,
    pause_seconds,
    ride_args,
    ride_of,
    translate_embedded,
)
from client.game.trade import FOLLOW_ORDERED, FOLLOWING

FOLLOW_SECONDS = 30  # a step's wait for the caravan to catch up
# A command sent in roundtime is dropped: "...wait 3 seconds." (an INV
# LIST typed mid-walk took a step's move, 2026-10-15).
# A regex, as waitfor matches: "...wait" unescaped took "city waits" in
# the Road to Shard's description for it (2026-10-15).
WAITED = r"^\.\.\.wait \d+ seconds?\."
# A passage (mapdb.passage_end): the caravan arrives after its end line,
# so 30 seconds gave up on Ker'Leor's brambles (2026-10-17).
FERRY = "ferry"  # a route step the walker rides: Alfren's Ferry, the Faldesu's,
GONDOLA = "gondola"  # the Hibarnhvidar-Ain Ghazal ferry, and the Obsidian Pass gondola
SANDBARGE = "sandbarge"
GATE = "gate"  # Arnshal Keep's, a passport shown
RIDDEN = {  # the map's names
    "ferry": FERRY,
    "faldesu": FERRY,
    "ferry1": FERRY,  # #555: a lead to Ain Ghazal ends at Hibarnhvidar's dock
    "gondola": GONDOLA,
    "sandbarge": SANDBARGE,
    "hvaral_passport": GATE,
}


def steps(route):
    """Each edge of a route as the game commands it sends — FERRY for
    Alfren's Ferry and the Faldesu's, GONDOLA for the gondola, which the
    walker rides (the bank or the cab's direction the argument) — or
    None when one is a scripted edge a caravan cannot follow."""
    out = []
    for _, command in route:
        ride = RIDDEN.get(ride_of(command)) if command.startswith(";e") else None
        if ride:
            out.append((ride, ride_args(command)))
            continue
        sent = translate_embedded(command) if command.startswith(";e") else [command]
        if not sent:
            return None
        out.append(sent)
    return out


def follows(answer):
    """True when the answer has the wording that the caravan follows
    (FOLLOW_ORDERED); any other answer, or none, is a refusal. said()
    never returns an empty line, so its line is not a yes or no (#594)."""
    lowered = str(answer or "").lower()
    return any(needle in lowered for needle in FOLLOW_ORDERED)


def fare(s, db, name, coin):
    """A ferry fare the purse lacked (a run back from Ilithi carries only
    Dokoras: "You haven't got enough kronars to pay for your trip."),
    fetched by ;bank at the nearest teller with the caravan told to wait
    at the dock: True back at the dock with the caravan following."""
    dock = travel.here(s, db)
    ask(s, f"tell {name} to wait")
    if not rides.fetch_fare(s, coin[0] if coin else ""):
        return False
    if travel.here(s, db) != dock and not travel.go(s, {dock}, "the ferry dock", db=db):
        return False
    return follows(ask(s, f"tell {name} to follow"))


def passport(s, db, name):
    """A passport for Arnshal Keep's gate fetched at Therenborough's Ibec
    Hall with the caravan told to wait at the gate (walker.fetch_passport):
    True back at the gate with the caravan following."""
    gate = travel.here(s, db)
    ask(s, f"tell {name} to wait")
    if not walker.fetch_passport(s, db):
        return False
    if travel.here(s, db) != gate and not travel.go(
        s, {gate}, "Arnshal Keep's gate", db=db
    ):
        return False
    return follows(ask(s, f"tell {name} to follow"))


def over_ferry(s, db, name, bank, prefix):
    """The ferry ridden, a refused fare fetched once: GO DOCK, the step
    the caravan (aboard and off with you) is waited for on; None, said,
    when the ride fails."""
    ride = rides.ride_ferry(s, bank)
    if ride.startswith("fare") and fare(s, db, name, ride.split()[1:]):
        ride = rides.ride_ferry(s, bank)
    if ride != "landed":
        s.echo(f"{prefix}: the ferry crossing failed — your {name} is with you")
        return None
    return "go dock"


def over_gondola(s, db, name, direction, prefix):
    """The gondola ridden: OUT, or None, said. The caravan follows into
    the cab, and the cab's direction waits for it (trade.lic's
    ride_gondola)."""
    ride = rides.ride_gondola(
        s,
        direction,
        aboard=lambda: s.waitfor(FOLLOWING, timeout=FOLLOW_SECONDS),
    )
    if ride != "landed":
        s.echo(f"{prefix}: the gondola ride failed ({ride}) — your {name} is with you")
        return None
    return "out"


def over_sandbarge(s, db, name, end, prefix):
    """The sand barge ridden: its leave, or None, said. The caravan rides
    along (trade.lic's ferry_run), told to follow again before the leave,
    as trade.lic does on "A bargeman signals to the driver"."""
    if rides.ride_sandbarge(s, end) != "landed":
        s.echo(f"{prefix}: the sand barge ride failed — your {name} is with you")
        return None
    ask(s, f"tell {name} to follow")
    return rides.SANDBARGE_LEAVE[end]


def through_gate(s, db, name, _, prefix):
    """Arnshal Keep's gate opened by the passport, one fetched when none
    is carried: GO GATE, or None, said."""
    shown = rides.show_passport(s)
    if shown == "passport" and passport(s, db, name):
        shown = rides.show_passport(s)
    if shown != "landed":
        s.echo(f"{prefix}: no passport for Arnshal Keep's gate — your {name} waits")
        return None
    return "go gate"


CROSSINGS = {
    FERRY: over_ferry,
    GONDOLA: over_gondola,
    SANDBARGE: over_sandbarge,
    GATE: through_gate,
}


def step(s, name, commands, passage, prefix):
    """One edge's commands sent and the caravan waited for, a `passage`'s
    end line first; False, said, when it falls behind."""
    for command in commands:
        pause = pause_seconds(command)
        if pause is not None:
            s.sleep(pause)
            continue
        if flight.hostiles_present(s.state):
            # Engaged, a move is refused ("You are engaged to a morah
            # creeper at melee range!", Ker'Leor, 2026-10-17), and the
            # creepers follow: RETREAT twice through the type-ahead
            # first, the escape's burst, the caravan following the move.
            flight.burst(s, command)
            continue
        s.waitrt()
        s.put(command)
    if passage:
        s.waitfor(re.escape(passage), timeout=PASSAGE_SECONDS)
    line = s.waitfor(FOLLOWING, WAITED, timeout=FOLLOW_SECONDS)
    if line is not None and re.search(WAITED, line):
        s.waitrt()
        s.put(commands[-1])
        line = s.waitfor(FOLLOWING, timeout=FOLLOW_SECONDS)
    if line is None:
        s.echo(f"{prefix}: your {name} fell behind after {commands[-1]!r}")
        return False
    return True


def bring(s, db, name, room, prefix):
    """Walk the caravan (or animal) `name` to `room` one room at a time,
    waiting for it to follow each; True there, told to wait. False,
    said under `prefix`, when there is no plain walk, it will not follow,
    a ride fails or it falls behind."""
    here = travel.here(s, db)
    if here == room:
        # A caravan still set to follow from an earlier walk followed
        # the next bank run off Hibarnhvidar's outpost, and the clerk
        # would not load it there (2026-10-16): told to wait, here too.
        ask(s, f"tell {name} to wait")
        return True
    route = db.path(here, [room]) if here is not None else None
    edges = steps(route) if route else None
    if not edges:
        s.echo(f"{prefix}: no plain walk from here — bring your {name} yourself")
        return False
    if not follows(ask(s, f"tell {name} to follow")):
        s.echo(f"{prefix}: your {name} would not follow")
        return False
    for (_, raw), edge in zip(route, edges):
        s.clear()
        crossing = CROSSINGS.get(edge[0])
        if crossing:
            leave = crossing(s, db, name, edge[1], prefix)
            if leave is None:
                return False
            commands, passage = [leave], None
        else:
            commands, passage = edge, passage_end(raw)
        if not step(s, name, commands, passage, prefix):
            return False
        if edge[0] == GATE:
            ask(s, "stow passport")
    ask(s, f"tell {name} to wait")
    return travel.here(s, db) == room
