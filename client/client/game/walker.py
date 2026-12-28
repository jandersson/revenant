"""Shared room location and walking for scripts (;go2, ;athletics, ...).

locate() turns parsed game state into a community-map room id; walk()
drives the character along a BFS route from the map database, verifying
arrival room by room. Extracted from ;go2 (this is ;go2's engine) so
any script can travel. A climb the game turns back for footing (#157)
gets one retry standing with the hindering items stowed, then stops
with what would help; an engagement gets the retreat burst, unless
the room's only exit is "out" — a bank or shop, where nothing engages
and a retreat has nowhere to go (#171) (docs/movement.md); a move sent
into roundtime ("...wait 7 seconds.") waits it out and goes again, and
a hidden way's SEARCH is repeated until it finds something (#367). A
ferry edge
(the map's bescort 'faldesu' crossing, #205) is ridden: GO FERRY when
the ferry is at the dock, the wait for it when not, the crossing, then
GO DOCK as the step's move — after dr-scripts' bescort take_rh_ferry,
the wordings captured on the first ride (2026-09-18): the fare is 30
lirums, put on the Therengian debt when there are none on you. A
captain who turns you away for the fare has ;bank keep=200 fetch it,
with lirums=200 when lirums are the coin named (#507), and the walk
planned again from the teller, once a walk (#455). Hara'jaal's Glaren
Kweld grass, one title on dozens of rooms, is crossed bescort's way
(ride_grass, #519). An Estate Holder ring in the profile is PUSHed to
Fang Cove, or PULLed back from it, when that beats the walk (ring_route,
#521); ahead of it, a Moon Mage's beam on record is Teleported to the
same way (beam_route, #522: ;moonbeam teleport), and a circle-100+ Moon
Mage crosses the Astral Plane to a learned shard (astral_route, #516:
;astral <shard>). With the Athletics, the Faldesu and the Segoltha are swum
bescort's way instead of ferried (ride_faldesu_swim, ride_segoltha).
The sand barge between Hvaral and Muspar'i is ridden (ride_sandbarge),
and Arnshal Keep's west gate shown a passport, one fetched at
Therenborough's Ibec Hall when there is none or it expired (#555).
"""

from client.client_logger import ClientLogger
from client.game import astral, climblog, records, rides, shortcuts
from client.game.arrival import (
    DIRECTIONS,
    FALLS,
    GATE_REFUSALS,
    KNEELING_REFUSALS,
    WAY_REFUSALS,
    answer_line,
    await_arrival,
    drop_frames,
    read_story,
    send_move,
    stand,
    stand_advice,
    step_out,
)
from client.game.arrival import engaged_move  # noqa: F401
from client.game.rides import (  # noqa: F401
    SANDBARGE_LEAVE,
    fetch_fare,
    in_grass,
    ride_ferry,
    ride_gondola,
    ride_sandbarge,
    show_passport,
)
from client.game.mapdb import (
    ICE_ROAD,
    PASSAGE_SECONDS,
    normalize_title,
    passage_end,
    pause_seconds,
    portal_town_of,
    ride_args,
    ride_of,
    split_move,
    translate_embedded,
    walkable,
)

module_logger = ClientLogger()
# The moves whose off-course arrival is written to the local map (#364).
COMPASS_MOVES = frozenset(
    (
        "north",
        "south",
        "east",
        "west",
        "northeast",
        "northwest",
        "southeast",
        "southwest",
        "n",
        "s",
        "e",
        "w",
        "ne",
        "nw",
        "se",
        "sw",
    )
)
PASSPORT_OFFICE = 3147  # Ibec Hall, Passport Office
PASSPORT_ASKED = ("The licenser takes", "Having a passport will allow")


def night_shut(s, title=None):
    """The shop the last walk found closed for the night (#512), None when
    it did not; `title` records it (False clears it). On the session's
    parser state, like the gated edges, for the script that walked."""
    state = getattr(s, "state", None)
    if title is not None:
        try:
            state.night_shut = title or None
        except AttributeError:
            pass
    return getattr(state, "night_shut", None)


def fang_cove_entry(s, town=None):
    """The town the character last entered Fang Cove from ("Crossing"),
    None when unknown; `town` records it. The game keeps it, and its
    EXIT portal returns you there, a mammoth ride later included (#515);
    so the walker keeps it on the session's parser state and, per
    character, beside the training plan, which a restart leaves (#523:
    after one, an exit planned for the Crossing landed in Ratha)."""
    state = getattr(s, "state", None)
    if town:
        try:
            state.fang_cove_entry = town
        except AttributeError:
            pass  # a state that takes no new attribute: the file still has it
        _entry_file(state, town)
    return getattr(state, "fang_cove_entry", None) or _entry_file(state)


def _entry_file(state, town=None):
    """The character's recorded entry town, None without one; `town`
    writes it. No name, no file."""
    name = getattr(state, "name", None)
    if not name:
        return None
    from client.game.training import training_dir

    path = training_dir() / f"{str(name).lower()}.fangcove.json"
    if town:
        records.write(path, {"entry": town})
        return town
    return (records.read(path) or {}).get("entry")


def landed_town(db, here, dest, landing):
    """The town an exit portal set you down in when the planned edge
    (`here` to `dest`) was one and `landing` is where the game put you:
    the meeting portal of that room names it (Ratha's Port Walk:
    "UserVars.premiumPortal = 'Ratha'"); None for any other edge."""
    if not db.graph.has_edge(here, dest):
        return None
    gate = db.graph.edges[here, dest].get("gate")
    if gate is None or not gate.portal:
        return None
    for command in (db.rooms.get(landing, {}).get("wayto") or {}).values():
        town = portal_town_of(command)
        if town:
            return town
    return None


# A gate's refusal outlives its walk (#394): ;train's walks to Cecil's
# rest room tried the Promenade twice an evening, each answered "not
# experienced enough" (2026-09-29). The edges are planned around by
# every walk after the refusal until a relaunch forgets them — a circle
# gained mid-session included. They live on the session's parser state,
# not in this module: one edit to any reloadable module reloads them all
# as fresh copies, and the walk home tried the Promenade again after
# every code change (2026-10-04). A climb refused for Athletics and a
# way the map has wrong stay closed for their walk alone.
def gated(s):
    """The (room, dest) edges a gate has refused this character in the
    session: the set itself, for the walk to add to — kept on the
    session's parser state (`gated_edges`), which every script shares
    and no module reload replaces."""
    state = getattr(s, "state", None)
    if state is None:
        return set()
    edges = getattr(state, "gated_edges", None)
    if edges is None:
        edges = set()
        try:
            state.gated_edges = edges
        except AttributeError:
            pass  # a state that takes no new attribute: this walk alone
    return edges


# A hidden way's SEARCH finds it only now and then: the Stony Incline's
# path showed on the ninth ("You don't find anything of interest here."
# eight times, then "There seems to be some sort of path leading to the
# east.", 2026-09-28, #367), so the SEARCH is repeated until the answer
# is not the empty one.
SEARCH_EMPTY = ("don't find anything of interest",)
SEARCH_FOUND = ("seems to be",)
SEARCH_TRIES = 15
SEARCH_ANSWER_SECONDS = 4
REROUTES = 3  # closed ways worked around on one walk before giving up


def locate(db, state):
    """The map id of the current room.

    The game's <nav rm> uid is the exact fix and wins whenever the map
    knows it, bar a sub-room that reports its enclosing room's uid
    (uid_room); titles collide (roads repeat the same title), so the
    title+exits guess, the description breaking a tie, is only the
    fallback. None when position is unknown."""
    if state is None or in_plane(state):
        return None
    by_uid = uid_room(db, state)
    if by_uid is not None:
        return by_uid
    title = getattr(state, "room_title", None)
    if not title:
        return None
    candidates = db.rooms_titled(title)
    if not candidates:
        return None
    return _disambiguate(db, candidates, state.compass, getattr(state, "room_desc", ""))


def in_plane(state):
    """True in the Astral Plane: the game sends no room uid there, so the
    parser's is the last mapped room's ("[Astral Plane, Pillar of
    Fortune] (5123)", a Reshalia Trade Road room, 2026-10-12, #528) and
    a walk planned from it sent compass moves and a ring PUSH from a
    pillar. The map's pillar rooms are an old layout; nowhere is known."""
    return astral.IN_PLANE in str(getattr(state, "room_title", "") or "")


NEAR_STEPS = 3  # how far from the uid's room a sub-room is looked for


def uid_room(db, state):
    """The map room the game's <nav rm> uid names, the title permitting;
    None when the map does not know the uid. Inside a sub-room the game
    reports the enclosing room's uid — Fang Cove's Advanced Anatomy tent
    shows the lane's (2026-10-04, #466) — so when the uid's room is
    titled otherwise, the nearest room carrying the game's title, a few
    steps out, is where the character stands. Titles only: descriptions
    change with the time of day and with events."""
    if in_plane(state):
        return None
    uid = getattr(state, "room_uid", None)
    mapped = db.room_by_uid(uid) if uid else None
    title = getattr(state, "room_title", None)
    if mapped is None or not title or _titled(db, mapped, title):
        return mapped
    near = _titled_near(db, mapped, title)
    return near if near is not None else mapped


def _titled(db, room_id, title):
    titles = db.rooms.get(room_id, {}).get("title") or []
    return normalize_title(title) in {normalize_title(t) for t in titles}


def _titled_near(db, start, title):
    """The room nearest `start`, within NEAR_STEPS of its exits, titled
    `title`; None without one."""
    seen, frontier = {start}, [start]
    for _ in range(NEAR_STEPS):
        following = []
        for room_id in frontier:
            for dest in db.rooms.get(room_id, {}).get("wayto") or {}:
                try:
                    dest = int(dest)
                except ValueError:
                    continue
                if dest in seen or dest not in db.rooms:
                    continue
                if _titled(db, dest, title):
                    return dest
                seen.add(dest)
                following.append(dest)
        frontier = following
    return None


def _disambiguate(db, candidates, compass, description=""):
    """Same title, several rooms: prefer the one whose exits match ours,
    then, still tied, one whose map description is the game's — any of
    the map's versions (day, night), or one the game's opens with (an
    event's line after it). 361 title-and-exits twins on the map have a
    room with no uid; their descriptions tell 244 apart (2026-10-13)."""
    if len(candidates) == 1:
        return candidates[0]
    here_exits = {DIRECTIONS.get(direction, direction) for direction in compass or ()}
    here = " ".join(str(description or "").split())

    def exits_of(room_id):
        wayto = db.rooms[room_id].get("wayto") or {}
        return {
            command
            for command in wayto.values()
            if isinstance(command, str) and command in DIRECTIONS.values()
        }

    def described(room_id):
        versions = (
            " ".join(str(v).split()) for v in db.rooms[room_id].get("description") or []
        )
        return bool(here) and any(
            v and (here == v or here.startswith(v)) for v in versions
        )

    return max(
        candidates,
        key=lambda room_id: (len(here_exits & exits_of(room_id)), described(room_id)),
    )


# Rooms whose exits shift under the map, avoided by every walk whatever
# avoid_rooms says: Ratha's Bazaar is "a maze, with constantly shifting
# routes" (Elanthipedia: Ratha Bazaar), its exits refused "You can't go
# there." one after another (#517).
SHIFTING_ROOMS = ("Ratha, Bazaar",)


def avoided_rooms(db, entries):
    """The room ids an avoid list names — each entry resolved like a
    ;go2 target (tag, room id, or title substring) — and the shifting
    rooms. The standing list lives in settings ("avoid_rooms"); scripts
    resolve it once per db."""
    rooms = set()
    for entry in [*SHIFTING_ROOMS, *(entries or [])]:
        rooms.update(db.resolve(str(entry)))
    return rooms


def search_hidden(s, command):
    """SEARCH for a hidden way until the answer is not the empty one,
    SEARCH_TRIES at most (#367): True when found. The move after it
    tells the rest — a way still hidden answers "could not find"."""
    for _ in range(SEARCH_TRIES):
        s.waitrt()
        s.put(command)
        answer = read_story(s, SEARCH_ANSWER_SECONDS, until=SEARCH_EMPTY + SEARCH_FOUND)
        if not any(needle in answer for needle in SEARCH_EMPTY):
            return True
    s.echo(f"{SEARCH_TRIES} searches found no hidden way here")
    return False


def fetch_passport(s, db):
    """A passport from the licenser at Ibec Hall in Therenborough
    (PASSPORT_OFFICE), walked to and asked twice, bescort's way: True once
    GET MY PASSPORT holds a good one (stowed again), False, said."""
    s.echo("fetching a passport at Therenborough's Ibec Hall, then the way again")
    if not walk(s, db, {PASSPORT_OFFICE}, "Ibec Hall's passport office"):
        return False
    for _ in range(2):
        s.waitrt()
        s.put("ask licenser about passport")
        read_story(s, rides.PASSPORT_SECONDS, until=PASSPORT_ASKED)
    if rides.show_passport(s) != "landed":
        s.echo("the licenser gave no passport — ASK LICENSER ABOUT PASSPORT by hand")
        return False
    s.put("stow passport")
    return True


def note_climb(s, command, outcome, wording, room):
    """Every climb the walker sends goes into history.db's climbs table
    with what the state knows for free (#159): up, the refusal's kind,
    or a stall. Other moves are not climbs and are not logged."""
    if not command.lower().startswith("climb"):
        return
    if outcome == "arrived":
        kind = "up"
    elif outcome == "refused":
        kind = climblog.refusal_kind(wording) or "other"
    else:
        kind = "stalled"
    climblog.log_walk(s, command, kind, wording, room=room)


def retry_climb(s, command, hindering):
    """The one retry a turned-back climb gets: the refusal's roundtime
    waited out, STAND (a failed climb sits you down, and the posture
    indicator lands a beat after the refusal text — reading it at once
    said "standing" and both STOWs answered "You must stand first.",
    captured 2026-09-11; standing already, STAND is harmless), the
    hindering items stowed (a worn piece answers STOW with a refusal,
    harmless), the climb again. Returns await_arrival's answer."""
    s.waitrt()
    stood, _ = stand(s)
    steps = ["stood up" if stood else "could not stand"]
    for noun in hindering:
        s.put(f"stow my {noun}")
        s.waitrt()
    if hindering:
        steps.append("stowed " + ", ".join(hindering))
    s.echo(f"the climb was turned back — {', '.join(steps)}, trying it once more")
    drop_frames(s)
    s.put(command)
    return await_arrival(s)


def character_ranks(state):
    """The exp window's {skill: rank} from the parser's state, {} before
    the window has said anything — what the router's gates read (#214);
    a skill the window has not listed counts as rank 0 there."""
    experience = getattr(state, "experience", None) or {}
    return {
        skill: row.get("rank", 0)
        for skill, row in experience.items()
        if isinstance(row, dict)
    }


def character_premium(state):
    """True when the character's profile says the account has Premium
    (`premium`): the meeting portals into Fang Cove are open to it."""
    name = getattr(state, "name", None)
    if not name:
        return False
    from client.game.profile import load_profile

    return bool(load_profile(name).get("premium"))


def on_foot(s, db, start, goals, avoid=()):
    """The map's route from `start` to `goals` under the character's own
    gates, as walk() plans it, with no astral, ring or beam to fall back
    on; None when there is none (#541: Fang's Shadow refused a Moongate
    and the gremlin hunt had no other way out, 2026-10-13)."""
    return db.path(
        start,
        set(goals),
        avoid=frozenset(avoid),
        closed=set(gated(s)),
        ranks=character_ranks(s.state),
        premium=character_premium(s.state),
        portal_town=fang_cove_entry(s),
    )


def _explain_no_path(s, db, here, goals, avoid, closed, ranks, describe, premium=False):
    """Say why no route exists: the gate the character does not pass on
    the only way (#214), else the scripted-edge answer of old."""
    ungated = db.path(here, goals, avoid=avoid, closed=closed, gates=False)
    if ungated:
        shut = [
            gate
            for _, _, gate in db.route_gates(here, ungated)
            if not gate.met(ranks, premium=premium)
        ]
        if shut:
            asks = ", ".join(gate.describe() for gate in shut)
            held = ", ".join(
                f"{gate.skill} {ranks.get(gate.skill, 0)}"
                for gate in shut
                if gate.skill
            )
            s.echo(
                f"no way to {describe} within your reach — the route needs {asks}"
                + (f" (you have {held})" if held else "")
            )
            return
    s.echo(f"no walkable path to {describe} (a scripted-only edge may be needed)")


def _dead_end(db, here, closed):
    """True when the map lists no walkable way out of `here` that this
    walk has not found closed."""
    wayto = (db.rooms.get(here) or {}).get("wayto") or {}
    return not any(
        walkable(command) and (here, int(dest)) not in closed
        for dest, command in wayto.items()
    )


def leave_dead_end(s, db, here):
    """Leave a room the map lists without exits by the compass — the
    Shrine of Ushnish, entered by `go shrine` and never mapped back
    (#229): OUT first, then each direction, until a move lands in a
    room the map knows. That room's id, or None when no exit landed.
    A landing is written to the local map overlay so the next walk
    plans through it."""
    compass = list(getattr(s.state, "compass", None) or [])
    exits = sorted(compass, key=lambda direction: direction != "out")
    title = ((db.rooms.get(here) or {}).get("title") or ["?"])[0]
    for direction in exits:
        command = DIRECTIONS.get(direction, direction)
        s.echo(f"the map knows no way out of {title} — trying {command.upper()}")
        s.waitrt()
        drop_frames(s)
        s.put(command)
        outcome, _, _ = await_arrival(s)
        if outcome != "arrived":
            continue
        there = locate(db, s.state)
        if there is None or db.same_place(there, here):
            continue
        db.record_edge(here, there, command)
        s.echo(f"map: {here} {command} -> {there} recorded locally")
        return there
    return None


def walk(s, db, goals, describe="destination", avoid=(), max_steps=None):
    """Walk to the nearest goal room (_walk); the ice road's skates come
    off however the walk ends, a ;stop included."""
    try:
        return _walk(s, db, goals, describe, avoid, max_steps)
    finally:
        try:
            rides.take_off_skates(s)
        except BaseException:  # noqa: BLE001 - a stopping script sends nothing more
            pass


def _walk(s, db, goals, describe="destination", avoid=(), max_steps=None):
    """Walk to the nearest goal room; True on arrival (or already there).

    Rooms in `avoid` are routed around when a clean detour exists;
    a route forced through them is announced before the first step.
    A gated edge the character's ranks cannot pass — the map's Ruby
    timeto values (#214) — is never planned, and a walk whose only way
    is gated stops before its first step saying which gate.
    Echoes progress and failure detail the way ;go2 always has: stalls
    and off-course rooms stop the walk rather than guessing onward."""
    here = _set_out(s, db)
    if here is None:
        return False
    goals = set(goals)
    avoid = frozenset(avoid)
    # (room, dest) edges the game refused this walk (#209), and those a
    # gate refused the character before in the session (#394).
    closed = set(gated(s))
    ranks = character_ranks(s.state)
    premium = character_premium(s.state)  # the meeting portals into Fang Cove
    fetched = False  # a refused fare's coins fetched this walk (#455)
    for _ in range(REROUTES + 1):
        route = _plan(s, db, here, goals, avoid, closed, ranks, premium)
        if route is None:
            if _dead_end(db, here, closed):
                # A room the map lists without exits (#229): out by the
                # compass, then plan again from wherever that landed.
                left = leave_dead_end(s, db, here)
                if left is not None:
                    here = left
                    continue
            _explain_no_path(
                s, db, here, goals, avoid, closed, ranks, describe, premium
            )
            return False
        if not route:
            return True
        if max_steps and len(route) > max_steps:
            # Checked on every plan, a replan included: ;soul's altar walk
            # was 53 steps when it set out, and after two closed ways the
            # nearest altar was Shard's, 261 steps over the ferry and the
            # gondola (2026-09-28, #364).
            s.echo(
                f"the way to {describe} is {len(route)} steps — past the "
                f"{max_steps}-step limit; stopping here"
            )
            return False
        _warn_avoided(s, db, route, avoid)
        s.echo(f"walking {len(route)} steps to {describe}")
        outcome = _Route(s, db, here, closed, fetched).follow(route)
        if outcome == "fetched":
            fetched = True
        elif outcome != "closed":
            return outcome
        here = locate(db, s.state)
        if here is None:
            s.echo("current room unknown after the refusal — stopping here")
            return False
    s.echo(f"{REROUTES} ways closed to you on one walk — stopping here")
    return False


def _set_out(s, db):
    """The room the walk starts from, the character standing in it; None,
    said, when it cannot start."""
    if s.dead:
        s.echo("you are DEAD — corpses don't travel; deathwatch has it (#91)")
        return None
    night_shut(s, False)  # this walk's own verdict, not the last one's
    if rides.lost_in_grass(db, s.state):
        # Every grass room shares a title; NORTHEAST reaches the rock (#519).
        s.echo("in the Glaren Kweld grass, off the map — northeast to the rock first")
        if not rides.grass_northeast(s, lambda: not rides.lost_in_grass(db, s.state)):
            s.echo("still lost in the grass — stopping here")
            return None
    here = locate(db, s.state)
    if here is None:
        title = getattr(s.state, "room_title", None) if s.state else None
        if title and not db.rooms_titled(title):
            s.echo(f"room {title!r} is not in the map database")
        else:
            s.echo("current room unknown yet — 'look' once and retry")
        return None
    # Standing first when the parser says otherwise: a ;go2 sent kneeling
    # after a prayer was answered "You can't do that while kneeling!" and
    # went nowhere (#220). _Route.get_up covers a posture the state has
    # not caught up with.
    posture = _posture(s)
    if posture and posture != "standing":
        stood, refusal = stand(s)
        if not stood:
            # #411: "You are overburdened and cannot manage to stand." —
            # the walk used to say "stood up first" and fail seated.
            s.echo(f"cannot stand to walk ({refusal!r}) — {stand_advice(refusal)}")
            return None
        s.echo(f"stood up first (you were {posture})")
    return here


def _posture(s):
    return getattr(getattr(s, "status", None), "posture", None)


def _plan(s, db, here, goals, avoid, closed, ranks, premium):
    """The map's route, or the shortcut that beats it: a beam, an astral
    crossing, the ring, in that order; None without any way."""
    plan = {"ranks": ranks, "premium": premium, "portal_town": fang_cove_entry(s)}
    route = db.path(here, goals, avoid=avoid, closed=closed, **plan)
    for shortcut in (
        shortcuts.beam_route,
        shortcuts.astral_route,
        shortcuts.ring_route,
    ):
        if by_it := shortcut(s, db, here, goals, route, avoid, closed, **plan):
            return by_it
    return route


def _warn_avoided(s, db, route, avoid):
    crossed = [dest for dest, _ in route if dest in avoid]
    if crossed:
        s.echo(
            f"warning: no clean detour — the route crosses "
            f"{len(crossed)} avoided room(s), first {_title(db, crossed[0])}"
        )


def _title(db, room):
    return (db.rooms[room].get("title") or ["?"])[0]


class _Route:
    """One planned route walked from `here`: follow() is True on arrival,
    False on a stop, "closed" when the game refused an edge — added to
    `closed` for the caller to plan again without it (#209) — and
    "fetched" when a ferry refused the fare and ;bank fetched it (#455),
    unless one was `fetched` already this walk. The other methods answer
    None to go on, else what follow() ends with."""

    def __init__(self, s, db, here, closed, fetched=True):
        self.s, self.db, self.here = s, db, here
        self.closed, self.fetched = closed, fetched
        self.number = 0  # the step in hand: its number, room, map command, move
        self.dest = self.command = self.move = None
        self.outcome, self.hindering, self.wording = None, [], ""

    def follow(self, route):
        s = self.s
        for self.number, (self.dest, self.command) in enumerate(route, 1):
            if s.dead:
                s.echo(
                    f"died en route at step {self.number} — stopping; "
                    "deathwatch takes it"
                )
                return False
            leg = shortcuts.leg_of(self.command)
            end = self.take_leg(*leg) if leg else self.take_step()
            if end is not None:
                return end
        s.waitrt()
        return True

    def close(self):
        self.closed.add((self.here, self.dest))
        return "closed"

    # --- a step that runs a travel script

    def take_leg(self, script, args, what):
        s = self.s
        arrived = self.leg_lands(script, args)
        if not arrived and in_plane(s.state):
            # Stopped inside the plane (#528): ;astral goes on from
            # where it stands, once; never a step on foot from there.
            s.echo(f"{what} stopped in the Astral Plane — going on from there")
            arrived = self.leg_lands(script, args)
            if not arrived and in_plane(s.state):
                s.echo(
                    f"left in the Astral Plane — ;astral {' '.join(args)} "
                    "finishes the crossing; stopping here"
                )
                return False
        if arrived:
            self.here = self.dest
            return None
        self.close()
        if script == "astral":
            # A room magic will not form in refuses every crossing
            # ("Something in the area interferes with your spell
            # preparations.", Chabalu's Exotics, 2026-10-11: three
            # shards tried from it): none again from here, and a
            # step out so the next room plans one afresh.
            self.closed.update(
                (self.here, room) for room in astral.SHARD_ROOMS.values()
            )
            step_out(s)
        s.echo(f"{what} did not take you — on foot from here")
        return "closed"

    def leg_lands(self, script, args):
        return shortcuts.ran(self.s, script, args) and self.db.same_place(
            uid_room(self.db, self.s.state), self.dest
        )

    # --- a step on foot, or a ride and the move off it

    def take_step(self):
        s = self.s
        if self.here in ICE_ROAD and self.dest in ICE_ROAD:
            rides.put_on_skates(s)  # the profile's skates, if any, for the road
        else:
            rides.take_off_skates(s)
        # A scripted edge translates to several game commands; the move
        # lands in the destination room and gets the arrival check, and
        # a STAND or LOOK after it goes out once there (split_move).
        commands = translate_embedded(self.command) or [self.command]
        if ride := ride_of(self.command):
            commands, end = self.ride(ride)
            if end is not None:
                return end
        before, self.move, after = split_move(commands)
        self.lead_in(before)
        drop_frames(s)
        self.read(send_move(s, self.move))
        for recover in (
            self.get_up,
            self.shut_for_the_night,
            self.turned_away,
            self.climb_again,
            self.break_away,
        ):
            end = recover()
            if end is not None:
                return end
        if self.outcome != "arrived":
            s.echo(f"stalled at step {self.number} ({self.move!r}) — stopping here")
            return False
        self.follow_up(after)
        # A step of several moves passes rooms of its own: its landing is
        # never written to the map (off_course).
        return self.check_course(any(map(_is_compass_move, before)))

    def read(self, answer):
        """A move's answer taken, its climb logged."""
        self.outcome, self.hindering, self.wording = answer
        note_climb(self.s, self.move, self.outcome, self.wording, self.dest)

    def resend(self):
        self.s.put(self.move)
        self.read(await_arrival(self.s))

    def ride(self, ride):
        """A ride edge (#205, #211): the ride first, then the move off it
        is the step's own, with the compass sync and check. (that move's
        commands, None), or (None, what ends the route)."""
        s = self.s
        argument = ride_args(self.command)
        handler, leave = rides.RIDE_HANDLERS[ride]
        ridden = handler(s, argument)
        fare, _, coin = ridden.partition(" ")
        if fare == "fare" and not self.fetched and rides.fetch_fare(s, coin):
            return None, "fetched"  # planned again from where ;bank left you
        if ridden == "passport" and not self.fetched and fetch_passport(s, self.db):
            return None, "fetched"  # planned again from Ibec Hall
        if ridden == "caravan":
            # Refused while the caravan is out: for every walk this
            # session, the way a gate's refusal is (#394).
            gated(s).add((self.here, self.dest))
            return None, self.close()
        if ridden != "landed":
            return None, False
        if isinstance(leave, dict):
            leave = leave[argument]
        elif callable(leave):
            leave = leave(s)
        return (leave if isinstance(leave, list) else [leave]), None

    def lead_in(self, before):
        """The step's commands ahead of its move. Each leading move of
        several (the Marsh's `move 'south'` three times over, 1376 ->
        1370) waits for its own room, or the last one's arrival read
        paired with an earlier frame — "in room 14743, expected 1370", a
        wrong edge written to the local map and the walk planned from a
        room it had left (2026-10-11)."""
        s = self.s
        s.waitrt()
        for command in before:
            if (wait := pause_seconds(command)) is not None:
                s.sleep(wait)  # the map's own pace (the ice road's pause 11)
                continue
            if command.split()[0].lower() == "search":
                search_hidden(s, command)
            elif _is_compass_move(command):
                drop_frames(s)
                s.put(command)
                await_arrival(s)
            else:
                s.put(command)
            s.waitrt()

    # --- the ways a move fails, in the order they are tried

    def get_up(self):
        """Kneeling (a prayer), sitting or lying: STAND and one retry
        (#220); the engaged-stall burst would not help."""
        s = self.s
        if self.outcome == "stalled" and _posture(s) not in (None, "standing"):
            self.outcome = "posture"  # down by a wording FALLS does not know yet
        if self.outcome != "posture":
            return None
        first = answer_line(self.wording, KNEELING_REFUSALS + FALLS)
        s.waitrt()
        stood, refusal = stand(s)
        if not stood:
            s.echo(
                f"step {self.number}: cannot stand ({refusal!r}) — "
                f"{stand_advice(refusal)}; stopping here"
            )
            return False
        s.echo(f"step {self.number}: stood up first ({first!r})")
        self.resend()
        if self.outcome == "posture":
            s.echo(f"step {self.number}: still cannot move ({first!r}) — stopping here")
            return False
        return None

    def shut_for_the_night(self):
        """A shop's door at night (#512): no way round, no stall — said,
        marked for the caller, and the walk ends."""
        if self.outcome != "shut":
            return None
        title = _title(self.db, self.dest)
        self.s.echo(f"{title} is closed for the night — it opens at sunrise")
        night_shut(self.s, title)
        return False

    def turned_away(self):
        """A gate, or a way the game does not have: planned round."""
        if self.outcome != "closed":
            return None
        first = answer_line(self.wording, GATE_REFUSALS + WAY_REFUSALS)
        kept = ""
        if any(needle in self.wording for needle in GATE_REFUSALS):
            gated(self.s).add((self.here, self.dest))
            kept = ", and on every walk this session"
        self.s.echo(
            f"the way to {_title(self.db, self.dest)} is closed to you ({first!r}) "
            f"— going round{kept}"
        )
        return self.close()

    def climb_again(self):
        """A climb turned back (#157): one retry standing and unburdened;
        refused again, the edge is closed for this walk and the route
        planned without it (#211: the way under the gondola is six climbs
        the gondola avoids)."""
        if self.outcome != "refused":
            return None
        s, hindering = self.s, self.hindering
        self.read(retry_climb(s, self.move, hindering))
        if self.outcome == "refused":
            load = ", ".join(dict.fromkeys(hindering + self.hindering))
            s.echo(
                f"the climb at step {self.number} ({self.move!r}) is beyond "
                "your Athletics"
                + (f" with your {load}" if load else "")
                + " — shed the load, train it (;athletics), or take the "
                "long way — going round if the map has one"
            )
            return self.close()
        if self.outcome == "arrived" and hindering:
            s.echo(
                f"made it with your {', '.join(hindering)} stowed — "
                "get what you need back out"
            )
        return None

    def break_away(self):
        """Engaged: moves and climbs refuse until retreated out to missile
        range (docs/combat.md) — burst retreat/retreat/step through the
        type-ahead and give the step one retry. Unconditionally: hostile
        state can be empty while engaged (#88 — the #85 wipe left a walker
        stalled at melee with a clean hostiles dict, and it walked away
        from the fight by exiting), and a retreat while unengaged is
        harmless — except where the only exit is "out" (a bank's lobby, a
        shop, #171): nothing engages there and a retreat answers "You are
        already as far away as you can get!", so the step gets its one
        retry alone."""
        if self.outcome != "stalled":
            return None
        s = self.s
        if list(getattr(s.state, "compass", None) or []) != ["out"]:
            s.put("retreat")
            s.put("retreat")
        self.resend()
        if self.outcome not in ("refused", "closed"):
            return None
        # The retry was turned back in words (a climb's refusal that came
        # late, or a way closed): planned again without the edge (#211).
        s.echo(
            f"step {self.number} ({self.move!r}) is turned back for you — "
            "going round if the map has a way"
        )
        return self.close()

    # --- once there

    def follow_up(self, after):
        s = self.s
        if end := passage_end(self.command):
            # The first room is the passage's, not the edge's end (Dusty
            # Road in Ker'Leor's brambles, "off course at step 77",
            # 2026-10-18): the arrival is read when the passage ends, and
            # the edge's room comes just after the end line (the walk east).
            read_story(s, PASSAGE_SECONDS, until=(end,))
            await_arrival(s)
        for command in after:
            s.waitrt()
            if (wait := pause_seconds(command)) is not None:
                # on skates the road needs none
                if not rides.skating_fast(s, self.wording):
                    s.sleep(wait)
                continue
            s.put(command)
        fang_cove_entry(s, portal_town_of(self.command))
        if self.command.startswith("push my "):
            shortcuts.ring_pushed_from(s, self.here)  # where a PULL returns (#521)
        elif self.command.startswith("pull my "):
            shortcuts.ring_pushed_from(s, 0)

    def check_course(self, passed_rooms):
        """The nav uid is exact when the map knows it; title comparison is
        the fallback for unmapped-uid rooms. A twin of the planned room is
        the planned room: the map lists some places twice, only one entry
        carrying the game's uid (#137)."""
        s, db = self.s, self.db
        mapped = uid_room(db, s.state)  # a tent's uid is its lane's (#466)
        if mapped is not None and not db.same_place(mapped, self.dest):
            return self.off_course(mapped, passed_rooms)
        expected = db.rooms[self.dest].get("title") or []
        actual = s.state.room_title
        if mapped is None and expected and actual:
            wanted = {normalize_title(title) for title in expected}
            if normalize_title(actual) not in wanted:
                s.echo(
                    f"off course at step {self.number}: in {actual!r}, expected "
                    f"{expected[0]!r} — stopping here"
                )
                return False
        self.here = self.dest  # the planned room, or its twin: the same place
        return None

    def off_course(self, mapped, passed_rooms):
        """The map's edge led somewhere else — Varlet's Run's north is
        Goodwhate Pike 864 in the game, 863 on the map; Glaysker Lane's
        `go shop` is Feta's Kitchen, not the Shrine of Ushnish
        (2026-09-20, #232): the edge is closed for this walk, the room it
        does lead to is written to the local map in its place, and the
        route is planned again from the room the game says we are in."""
        s, db, here = self.s, self.db, self.here
        # Written to the local map only for a plain compass move
        # that changed room: the Crossing temple's staircase, its
        # clockwise/widdershins ring and its `go` doors pass rooms
        # in one move, and the arrival read there wrote "5751 down
        # -> 5752" and then "-> 5750", which sent a later walk
        # over the ferry and the gondola to Shard (2026-09-28,
        # #364). Anything else is closed for this walk only.
        if _is_compass_move(self.move) and not passed_rooms and mapped != here:
            db.record_edge(here, mapped, self.move)
            note = f"the map now says {here} {self.move} -> {mapped}"
        else:
            note = "left off the map (a stair, a ring or a named way)"
        if town := landed_town(db, here, self.dest, mapped):
            # An exit portal that knew better than the record (#523).
            fang_cove_entry(s, town)
            note = f"Fang Cove's exit returns you to {town}"
        s.echo(
            f"off course at step {self.number}: in room {mapped} "
            f"({s.state.room_title!r}), expected {self.dest} — {note}; "
            "planning again from here"
        )
        return self.close()


def _is_compass_move(command):
    return command.strip().lower() in COMPASS_MOVES
