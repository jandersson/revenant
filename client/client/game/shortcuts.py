"""The ways past the walk: the Estate Holder ring's PUSH and PULL, a
Moon Mage's Teleport to the beam on record, and the Astral Plane to a
learned shard.

Each *_route() answers the walk's steps by its shortcut when that beats
the plain route by the clock, else None. A step that runs a travel
script (leg_of) is run and waited for by ran().
"""

import re
from time import time

from client.game import astral, moonbeam
from client.game.arrival import read_story

# The Estate Holder ring (#521): PUSH from a room outdoors lands on Fang
# Cove's Fate's Fortune Lane (map 8308), PULL from Fang Cove returns to
# the room of the PUSH, each once an hour of real time (Elanthipedia:
# Estate Holder rings). Captured 2026-10-10: both answer "The world grows
# blurry and indistinct for a moment.  You look around and find yourself
# at..." and the room; indoors "You can't do that here."; STUDY says
# "[You are able to PUSH your copper band anytime.]" or "[You will be
# able to PUSH your copper band again about an hour from now.]".
RING_LANDING = 8308
RING_SECONDS = 60.0  # a teleport, but it spends an hour's charge: wins ~300 steps
# A Moon Mage's moonbeam (#522): Teleport back to the beam ;moonbeam
# focused when that beats the walk, ahead of the ring, which has an
# hourly charge (the operator, 2026-10-11). The step runs ;moonbeam
# teleport, which casts only with the beam's moon up and the beam seen
# by Distant Gaze; refused, the beam is closed for the walk.
BEAM_STEP = ";moonbeam teleport"
BEAM_SECONDS = 90.0  # PERCEIVE, Distant Gaze, DISCERN, the pattern, the cast
# A circle-100+ Moon Mage crosses the Astral Plane from any room to a
# shard on record as learned (#516): ;astral <shard>, then on from the
# shard's room. From the mainland the map has no way to Hara'jaal but
# the ships; ;astral besoge reaches Mer'Kresh, the Jolas's port
# (2026-10-11, "no walkable path" from the Crossing).
ASTRAL_SECONDS = 120.0  # Grazhir to Besoge and to Taniendar: 105 s each
# The steps that run a travel script: (script, arguments, what it is).
LEGS = {
    BEAM_STEP: ("moonbeam", ["teleport"], "the moonbeam"),
}
RING_STUDY_SECONDS = 3
_RING_READY = re.compile(r"\[You are able to (PUSH|PULL) your")


def ring_of(state):
    """The worn Estate Holder ring as PUSH takes it ("copper band"), from
    the profile's `estate_ring`; "" without one."""
    name = getattr(state, "name", None)
    if not name:
        return ""
    from client.game.profile import load_profile

    return str(load_profile(name).get("estate_ring") or "").strip().lower()


def ring_pushed_from(s, room=None):
    """The room the ring's last PUSH left (PULL's landing), None when
    unknown; `room` records it, 0 forgets it. On the session's parser
    state, like the gated edges."""
    state = getattr(s, "state", None)
    if room is not None:
        try:
            state.ring_pushed_from = room or None
        except AttributeError:
            pass
    return getattr(state, "ring_pushed_from", None)


def ring_ready(s, ring):
    """The ring's verbs charged now, by STUDY: a subset of {"push", "pull"}."""
    s.waitrt()
    s.put(f"study my {ring}")
    text = read_story(s, RING_STUDY_SECONDS, until=("PULL your",))
    return {verb.lower() for verb in _RING_READY.findall(text)}


def ring_route(s, db, here, goals, route, avoid, closed, **plan):
    """The walk by the Estate Holder ring when it beats `route` (the plain
    one, None when there is none): PUSH to Fang Cove from outside it,
    PULL from inside it back to the last PUSH's room, then on from the
    landing. STUDY is read only when the ring would win, and a verb not
    charged closes it for the walk. None to walk the plain route."""
    ring = ring_of(s.state)
    if not ring:
        return None
    if here in db._fang_cove(RING_LANDING):
        verb, landing = "pull", ring_pushed_from(s)
    else:
        verb, landing = "push", RING_LANDING
        # Fang Cove's exit portal returns you to the town you came in by,
        # and a PUSH is no town: no exit portal is planned after one, or a
        # walk could spend the hour's charge to land where it began.
        plan = {**plan, "portal_town": "(the ring)"}
    if landing not in db.rooms or (here, landing) in closed:
        return None
    tail = db.path(landing, goals, avoid=avoid, closed=closed, **plan)
    if tail is None:
        return None
    cost = RING_SECONDS + db.seconds_of(landing, tail, avoid)
    if route is not None and db.seconds_of(here, route, avoid) <= cost:
        return None
    if verb not in ring_ready(s, ring):
        closed.add((here, landing))
        return None
    return [(landing, f"{verb} my {ring}")] + tail


def beam_route(s, db, here, goals, route, avoid, closed, **plan):
    """The walk by a Teleport to the recorded moonbeam when it beats
    `route` (the plain one, None when there is none): the beam's room,
    then on from it. None to walk without it: no beam on record, one
    past its moon's setting (moonbeam.usable), or the step closed."""
    name = getattr(s.state, "name", None)
    beam = moonbeam.load(name) if name else None
    if not moonbeam.usable(beam, time()):
        return None
    landing = beam.get("room")
    if landing not in db.rooms or landing == here or (here, landing) in closed:
        return None
    tail = db.path(landing, goals, avoid=avoid, closed=closed, **plan)
    if tail is None:
        return None
    cost = BEAM_SECONDS + db.seconds_of(landing, tail, avoid)
    if route is not None and db.seconds_of(here, route, avoid) <= cost:
        return None
    return [(landing, BEAM_STEP)] + tail


def astral_shards(s):
    """The shards on record as learned (;astral list) for a character
    of the 100th circle, whose Moongate opens on Grazhir from any room;
    none for anyone else."""
    name = getattr(s.state, "name", None)
    shards = astral.learned(name) if name else set()
    if not shards:
        return set()
    from client.game.guild import snapshot_circle

    return shards if (snapshot_circle(name) or 0) >= astral.GRAZHIR_CIRCLE else set()


def astral_route(s, db, here, goals, route, avoid, closed, **plan):
    """The walk by ;astral to the learned shard nearest the goal when it
    beats `route` (the plain one, None when there is none); None to walk
    without it. Only a route longer than the crossing itself asks."""
    if route is not None and db.seconds_of(here, route, avoid) <= ASTRAL_SECONDS:
        return None
    best = None
    for shard in sorted(astral_shards(s)):
        room = astral.SHARD_ROOMS.get(shard)
        if room not in db.rooms or room == here or (here, room) in closed:
            continue
        tail = db.path(room, goals, avoid=avoid, closed=closed, **plan)
        if tail is None:
            continue
        cost = ASTRAL_SECONDS + db.seconds_of(room, tail, avoid)
        if best is None or cost < best[0]:
            best = (cost, room, shard, tail)
    if best is None:
        return None
    cost, room, shard, tail = best
    if route is not None and db.seconds_of(here, route, avoid) <= cost:
        return None
    return [(room, f";astral {shard}")] + tail


def leg_of(command):
    """(script, arguments, what it is) for a step that runs a travel
    script — the moonbeam's Teleport, an astral crossing — else None."""
    if command in LEGS:
        return LEGS[command]
    if isinstance(command, str) and command.startswith(";astral "):
        return ("astral", command.split()[1:], "the astral crossing")
    return None


def ran(s, script, args):
    """A travel script run and waited for: True when it moved the
    character (it says itself why not)."""
    before = getattr(s.state, "room_uid", None)
    if not s.run(script, list(args)):
        return False
    try:
        while s.is_running(script):
            s.sleep(1)
    except BaseException:
        s.kill(script)  # a stop of the walk takes the leg with it
        raise
    return getattr(s.state, "room_uid", None) != before
