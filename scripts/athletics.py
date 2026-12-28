"""Walk to the best Athletics spot for your rank and train there:  ;athletics

With no arguments the script reads your rank (asking the game with EXP
ATHLETICS when the exp window is empty), walks to the hardest ladder
rung in reach — the community map knows the rooms — and trains it,
holding at mind-lock (the trainers' common hold, client/game/trainer.py)
and moving up the ladder when gains go stale.
Below rank 50 the rung is a swim: the Arthe Dale swimming hole's four
rooms looped by plain moves, no roll to lose (dr-scripts' athletics.lic
and its base-athletics.yaml, whose Crossing rotation of walls,
embrasures and trees for 50-290 is the ladder's next kind: each stop
walked to and climbed once per pass, no timer wait between rooms).
Standard travel climbs award xp at most once per random 45–60s window
(docs/experience.md), so climb loops are paced to that timer instead
of spammed; `climb practice` rungs are timer-exempt continuous
activities — started once and watched, never spammed (#89) — and
ended with STOP CLIMB at every end of the rung, a ;stop included, so
no command after is refused for a practice still running (#409); a due
interlude (the almanac) gets the same STOP CLIMB first and the practice
starts again after it (#417). A practice answered with CLIMB's help
names no obstacle in the room: the rung is left at once for the
next-best (#471).
The ladder is Zoluren spots per Elanthipedia, encoded with their
map rooms, rank bands, and conditions in client/game/climbs.py; rank 100+
trains in town on the Crossing battlements. Before the first climb the
script STOWs whatever the hands hold (a held item makes every climb
harder; nothing is ever dropped), and auto mode checks ENCUMBRANCE
once and warns when a load would blunt every climb. Also:

    ;athletics list                     show the ladder for your rank
    ;athletics climb x | climb back     train a manual loop right here
    ;athletics return                   finish the climb or swim in hand,
                                        end where you stand

Progress is echoed about every five minutes; pair with ;xp for
history. Danger interrupts training (#72): hostiles in the room mean
break off and climb away until clear, low health means hold until it
recovers, and death stops the script — it never keeps feeding climbs
into an engagement. A spot that keeps re-engaging is contested (#86):
after three hostile break-offs in ten minutes the script gives it up —
spawn areas never empty on their own, so waiting is futile; auto mode
falls back to the next-best rung and manual mode stops with advice.
A rung or rotation stop listing three or more creatures on arrival is
a crowd (dr-scripts' climb? rule): the next-best rung, or the stop
skipped, said either way (#178). Another player in the room is no
reason to skip: a climbing wall is nobody's — the "their room" rule
is the hunt's, about the creatures a room spawns (the operator,
2026-09-23).
Stop with:  ;stop athletics (at once) or ;athletics return (the climb
in hand finished first, the mind-lock pause included)
"""

import re
import sys
import time

from client.game import casting, climbs
from client.game import flight, hands, interlude, loop, probe, trainer, travel
from client.game.act import ask, unknown
from client.game.status import counted

MIND_LOCK = 34  # mindstate 34/34: nothing more fits
PAUSE = 1  # breather between commands (practice + manual loops)
CLIMB_TIMER_PACE = 61  # travel-climb xp awards at most once per random
# 45-60s; landing each climb just past the window makes every climb count
REPORT_EVERY_SECONDS = 300  # progress/staleness cadence, roughly
EST_ROUNDTIME = 4  # rough per-command cost for the cadence estimate
STALE_MINDSTATE = 12  # reports at or below this look like a too-easy spot
STALE_REPORTS = 3  # ... after this many in a row without improvement
HEALTH_FLOOR = 65  # % health: below this, hold training until recovered
ESCAPE_ATTEMPTS = 8  # moves per burst while hostiles hold the room
DANGER_POLL = 5  # seconds between checks while holding
CLEAR_HOLD = 15  # breather after hostiles clear, before resuming
CONTESTED_LIMIT = 3  # hostile break-offs inside the window = contested
CONTESTED_WINDOW = 600  # seconds the break-off count looks back over
CROWDED = 3  # creatures listed in the room on arrival = a crowd (dr-scripts' climb?)

# The rank ladder and its advice rows live in client/game/climbs.py,
# keyed to the community map (#87) — one table for every map-aware
# consumer. Travel rungs carry bottom/top rooms (loop commands are
# read from the map's own edges at runtime, paced to the award
# timer); practice rungs carry the room and the obstacle
# (timer-exempt, tight loop).
AUTO_LADDER = climbs.rungs()

# Real spots the trainer cannot walk a loop for (swims, unmapped).
PRACTICE_SPOTS = climbs.advice()


def parse_commands(args):
    """The |-separated movement commands from the ;athletics arguments."""
    commands = [part.strip() for part in " ".join(args).split("|")]
    return [command for command in commands if command]


def skill_entry(state):
    experience = getattr(state, "experience", None) or {}
    return experience.get("Athletics")


def mindstate(state):
    """Athletics mindstate 0-34, or None when the exp window doesn't
    show it (not learning yet, or no parsed state at all)."""
    entry = skill_entry(state)
    return entry["mindstate"] if entry else None


def current_rank(state):
    entry = skill_entry(state)
    return entry["rank"] if entry else None


# "       Athletics:      3 00.00% clear          (0/34)"
EXP_LINE = re.compile(r"Athletics:\s+(\d+)\s+[\d.]+%")

# "   Encumbrance : Heavily Burdened" — the ENC command's level line.
ENC_LINE = re.compile(r"Encumbrance\s*:\s*(.+)")


def crowd(s):
    """The room's listed creatures when they make a crowd, else []."""
    names = list(getattr(s.state, "room_creatures", None) or [])
    return names if len(names) >= CROWDED else []


def taken_by(s, doing):
    """Why the room is no place to climb on arrival — "<n> creatures here
    (...) — a crowd" for CROWDED or more creatures listed (a climb gets
    interrupted, #178) — or None. Another player in the room is no
    reason: a climbing wall is nobody's, the "their room" rule is about
    the creatures a hunting room spawns (the operator, 2026-09-23,
    after a stop was skipped for a passer-by)."""
    if beasts := crowd(s):
        return f"{len(beasts)} creatures here ({counted(beasts)}) — a crowd, not our"
    return None


def empty_hands(s):
    """Whatever the hands hold goes into a container before the first
    climb: a held item makes every climb harder ("Your oak-hafted
    handaxe makes the climb more difficult", client/game/walker.py),
    and a hunt now ends with the weapon in hand. STOW, never DROP — a
    dropped item is a lost item (the operator, 2026-09-12). A handle
    without hand state is left alone. A weapon the profile names is
    SHEATHEd where it lives — the spear a hunt ended armed with is no
    STOW, and climbed the battlements in hand (2026-10-07, #482)."""
    from client.game.profile import load_profile

    profile = load_profile(getattr(getattr(s, "state", None), "name", "") or "")
    stowed = hands.clear(s, profile, ask=ask)
    if stowed:
        s.echo(
            f"ATHLETICS: stowed your {' and '.join(stowed)} — a held item "
            "makes every climb harder"
        )


def check_burden(s):
    """ENC once at auto-mode start: encumbrance penalizes every climb
    (Elanthipedia, client/game/climbs.py's conditions note), so a loaded
    character gets told before laps are wasted on it. Levels from
    "Somewhat Burdened" up warn; None/Light pass silently."""
    s.put("encumbrance")
    line = s.waitfor(r"Encumbrance\s*:", timeout=5)
    match = ENC_LINE.search(line) if line else None
    if match is None:
        return
    level = match.group(1).strip()
    if "burdened" in level.lower():
        s.echo(
            f"ATHLETICS: you are {level} — encumbrance penalizes every "
            "climb, and a container does not lighten it: bank coins, leave "
            "gear in a vault, wear armor rather than carry it, or raise "
            "Strength or Stamina (;enc shows how far)"
        )


def probe_rank(s):
    """Ask the game for the rank (EXP ATHLETICS) — the fallback when the
    exp window has no Athletics entry because nothing is learning yet."""
    s.put("exp athletics")
    line = s.waitfor(r"Athletics:\s+\d+", timeout=5)
    match = EXP_LINE.search(line) if line else None
    return int(match.group(1)) if match else None


def in_band(rung, rank):
    return rung["low"] <= rank and (rung["high"] is None or rank < rung["high"])


def optimal_rung(rank, exclude=()):
    """The hardest walkable rung in reach: greatest entry rank the
    character clears, later ladder entries winning ties. exclude names
    rungs (by label) found contested this run (#86)."""
    candidates = [
        rung
        for rung in AUTO_LADDER
        if in_band(rung, rank or 0) and rung["label"] not in exclude
    ]
    if not candidates:
        return None
    # A swim in band beats every climb: no roll to lose, no fall, no
    # refusal (dr-scripts' Crossing rule below rank 50, #177).
    swims = [rung for rung in candidates if rung["kind"] == "swim"]
    if swims:
        return swims[-1]
    best_low = max(rung["low"] for rung in candidates)
    return [rung for rung in candidates if rung["low"] == best_low][-1]


def next_rung(rung, rank, exclude=()):
    """The next ladder entry above a rung that the rank can attempt;
    exclude names rungs (by label) already left this run — a missing
    obstacle sent the ladder back down, and moving up again would have
    walked to it once more (two rooms in turn every 30 s, 2026-10-04)."""
    index = AUTO_LADDER.index(rung)
    for candidate in AUTO_LADDER[index + 1 :]:
        if in_band(candidate, rank or 0) and candidate["label"] not in exclude:
            return candidate
    return None


def climb_loop(db, bottom, top):
    """The up/down commands for a travel rung, read from the map's own
    edges; None when the community map no longer has them."""
    up = (db.rooms.get(bottom, {}).get("wayto") or {}).get(str(top))
    down = (db.rooms.get(top, {}).get("wayto") or {}).get(str(bottom))
    if isinstance(up, str) and isinstance(down, str):
        return [up, down]
    return None


def swim_loop(db, rooms):
    """The moves round a swim rung's rooms, read from the map's own
    edges, the last room leading back to the first; None when an edge
    is missing."""
    moves = []
    for here, there in zip(rooms, rooms[1:] + rooms[:1]):
        move = (db.rooms.get(here, {}).get("wayto") or {}).get(str(there))
        if not isinstance(move, str):
            return None
        moves.append(move)
    return moves


def rotation_steps(rung):
    """A rotation rung's stops as {room, command} steps, the justice
    stops left out when settings.json's avoid_justice_climbs is on."""
    from client.settings import setting

    avoid = bool(setting("avoid_justice_climbs"))
    return [
        {"room": room, "command": command}
        for room, command, justice in rung["stops"]
        if not (avoid and justice)
    ]


def rung_plan(db, rung):
    """(commands, pace) for a rung. Practice rungs spam their obstacle
    (award-timer-exempt); travel rungs pace each climb past the timer;
    a swim loops its rooms and a rotation walks its stops, each room's
    timer being its own (no pacing). commands is None when the map lost
    a travel or swim rung's edges. A rotation's commands are {room,
    command} steps — train() walks to the room first."""
    if "practice" in rung:
        return [f"climb practice {rung['practice']}"], PAUSE
    if rung.get("kind") == "swim":
        return swim_loop(db, rung["rooms"]), PAUSE
    if rung.get("kind") == "rotation":
        return rotation_steps(rung), PAUSE
    return climb_loop(db, rung["bottom"], rung["top"]), CLIMB_TIMER_PACE


def rung_goal(rung):
    if rung.get("kind") == "swim":
        return rung["rooms"][0]
    if rung.get("kind") == "rotation":
        return rung["stops"][0][0]
    return rung.get("bottom") or rung["room"]


def step_command(step):
    """The game command of a plain or a {room, command} step."""
    return step["command"] if isinstance(step, dict) else step


def recommendations(rank):
    """Ladder advice lines for a rank: the rungs in reach now, plus the
    next one coming up. An unknown rank gets the starting rungs."""
    ladder = [(r["low"], r["high"], r["label"]) for r in AUTO_LADDER] + PRACTICE_SPOTS
    ladder.sort(key=lambda rung: (rung[0], rung[1] is None, rung[1] or 0))
    if rank is None:
        lines = ["Athletics rank unknown — starting rungs of the ladder:"]
        current = [rung for rung in ladder if rung[0] == 0]
        upcoming = []
    else:
        lines = [f"ladder rungs for rank {rank}:"]
        current = [
            rung
            for rung in ladder
            if rung[0] <= rank and (rung[1] is None or rank < rung[1])
        ]
        upcoming = [rung for rung in ladder if rung[0] > rank]
    for low, high, where in current:
        band = f"{low}+" if high is None else f"{low}-{high}"
        lines.append(f"  [{band}] {where}")
    if upcoming:
        low, _, where = upcoming[0]
        lines.append(f"  next up at rank {low}: {where}")
    return lines


def hostiles_present(state):
    return bool(getattr(state, "hostiles", None))


def health_percent(state):
    vitals = getattr(state, "vitals", None) or {}
    return vitals.get("health")


def is_dead(state):
    indicators = getattr(state, "indicator", None) or {}
    return indicators.get("IconDEAD") == "y"


def danger(state):
    """Why training must stop right now, or None. Checked before every
    climb — the cougar death (#72) happened because nothing was."""
    if is_dead(state):
        return "dead"
    if hostiles_present(state):
        return "hostiles"
    health = health_percent(state)
    if health is not None and health < HEALTH_FLOOR:
        return "hurt"
    return None


def escape(s, commands):
    """The burst-escape (docs/combat.md, field-proven), shared with every
    trainer since #285 (client/game/flight.py): STAND when seated, then
    retreat/retreat/move back to back through the type-ahead, judged by
    the ROOM changing, not by the answer. The climb along the training
    edge is tried first — two retreats reach missile range, where
    climbing is legal with the creature still present, and the
    cave-bear stalemate (#86) is escaped that way — and a compass exit
    next: a climb that fails for footing never changes the room, and
    the goblin outside the western gate re-advanced through eight of
    them while the trainer sat (#286, 2026-09-22)."""
    return flight.flee(
        s, preferred=[step_command(step) for step in commands], attempts=ESCAPE_ATTEMPTS
    )


def handle_danger(s, reason, commands):
    """React to danger; "stop" when training must end (death), None
    once it has passed."""
    if reason == "dead":
        s.echo("ATHLETICS: you are dead — stopping the trainer")
        return "stop"
    if reason == "hostiles":
        s.echo("ATHLETICS: hostiles here — breaking off to get away!")
        while hostiles_present(s.state):
            if is_dead(s.state):
                s.echo("ATHLETICS: you are dead — stopping the trainer")
                return "stop"
            if not escape(s, commands):
                s.echo(
                    "ATHLETICS: can't get clear — still trying (intervene if you can!)"
                )
        s.echo("clear of hostiles — resuming after a breather")
        s.sleep(CLEAR_HOLD)
        return None
    s.echo(f"ATHLETICS: health below {HEALTH_FLOOR}% — holding until it recovers")
    while True:
        if is_dead(s.state):
            s.echo("ATHLETICS: you are dead — stopping the trainer")
            return "stop"
        if hostiles_present(s.state):
            return None  # the caller re-checks and handles the hostiles
        health = health_percent(s.state)
        if health is None or health >= HEALTH_FLOOR:
            s.echo("health recovered — resuming")
            return None
        s.sleep(DANGER_POLL)


def fall_back(s, rank, contested):
    """The next-best uncontested rung for auto mode, or None after
    saying so — a contested spot is left, never waited out (#86)."""
    rung = optimal_rung(rank, exclude=contested)
    if rung is None:
        s.echo(
            "ATHLETICS: every rung in reach is contested — clear one "
            "yourself or train manually (;help athletics)"
        )
        return None
    s.echo("leaving this spot for the next-best rung")
    return rung


def going_stale(report_mindstates):
    """True when the last few reports all sat at a low mindstate without
    improving — the signature of a spot outgrown."""
    if len(report_mindstates) < STALE_REPORTS:
        return False
    recent = [m for m in report_mindstates[-STALE_REPORTS:] if m is not None]
    if len(recent) < STALE_REPORTS:
        return False
    return max(recent) <= STALE_MINDSTATE and recent[-1] <= recent[0]


def report_cadence(commands, pace):
    """Laps between progress reports, aiming at REPORT_EVERY_SECONDS."""
    lap_seconds = len(commands) * (PAUSE + EST_ROUNDTIME) + pace
    return max(1, round(REPORT_EVERY_SECONDS / lap_seconds))


# Practice-activity wordings: climb practice is a CONTINUOUS activity,
# not a per-command action — captured 2026-08-22 at the NE gate
# embrasure (#89), where the old per-second re-send earned a refusal
# per second. The refusal means it is already running. The ends: "You
# finish practicing your climbing skill and take a well-earned break."
# is the game's own (captured 31 times by 2026-10-02), "You stop
# practicing your climbing skills." answers STOP CLIMB (Elanthipedia,
# Climb command, #409).
PRACTICE_ACTIVE = (
    "begin to practice",  # captured
    "continue to practice",  # captured
    "should stop practicing",  # captured: refused — already running
)
PRACTICE_ENDED = ("you stop practicing", "finish practicing", "no longer practicing")
PRACTICE_STOP = "stop climb"  # ends the activity (#409)
PRACTICE_STOP_WAIT = 3  # seconds for its answer before moving on
# STOP CLIMB's answer (captured 2026-10-03: "You stop practicing your
# climbing skills."), and the forms a stop with no practice may take.
PRACTICE_STOPPED = r"(?i)you stop practicing|no longer practicing|n't practicing"
# Seconds between re-sends while it looks active: past any practice, so
# the game's end line restarts it and a re-send only covers a missed one;
# at 120 it came due in a practice's last second and was refused (#464).
PRACTICE_REASSERT = 180
# The game's own verdict on a practice obstacle (dr-scripts' flags,
# #177; wordings as its Flags name them, unobserved here): too hard
# means one rung down, no challenge means the next rung up — at once,
# not after minutes of stale reports.
PRACTICE_TOO_HARD = ("climb is too difficult",)
PRACTICE_TOO_EASY = ("no challenge at all",)
# CLIMB's help is the answer when the room has no such obstacle
# (captured 2026-10-04, `climb practice wall` at the NE gate
# battlements, #471): the rung is left at once.
PRACTICE_MISSING = ("climb practice (target)",)


def practice_seen(s, practicing):
    """Scan queued game lines for the practice activity's state (#89):
    (practicing, verdict) — the verdict "too_hard" or "too_easy" when
    the game passed one on the obstacle, "missing" when the room has
    no such obstacle, else None."""
    verdict = None
    while True:
        line = s.get(timeout=0)
        if line is None:
            return practicing, verdict
        lowered = line.lower()
        if any(needle in lowered for needle in PRACTICE_TOO_HARD):
            verdict = "too_hard"
        elif any(needle in lowered for needle in PRACTICE_TOO_EASY):
            verdict = "too_easy"
        elif any(needle in lowered for needle in PRACTICE_MISSING):
            verdict = "missing"
            practicing = False  # nothing started
        if any(needle in lowered for needle in PRACTICE_ACTIVE):
            practicing = True
        elif any(needle in lowered for needle in PRACTICE_ENDED):
            practicing = False


def stale_result(s, reports, stop_when_stale):
    """The shared going-stale reaction: "stale" for auto mode, ladder
    advice (and a fresh count) for manual mode, None otherwise."""
    if not going_stale(reports):
        return None
    if stop_when_stale:
        return "stale"
    s.echo("gains look stale here — this spot may be outgrown:")
    for line in recommendations(current_rank(s.state)):
        s.echo(line)
    reports.clear()
    return None


def end_practice(s, stopping=False):
    """STOP CLIMB at the end of a practice rung (#409): the activity
    outlives the script otherwise, and every cast and walk after
    answers "You should stop practicing your Athletics skill before
    you do that." A cleanup put, so it goes out after a ;stop too; the
    answer is waited for unless the script is stopping (every read
    raises then). The queue is cleared first and the wait is for the
    stop's own words: a practice that had ended on its own left "You
    finish practicing your climbing skill..." queued, the wait took it,
    and the STOP's "You stop practicing your climbing skills." became
    the next task's first answer — ;hunt's DISCERN (2026-10-03, #447)."""
    if not stopping:
        probe.clear(s)
    hands.cleanup(s, PRACTICE_STOP)
    if stopping:
        return
    if s.waitfor(PRACTICE_STOPPED, timeout=PRACTICE_STOP_WAIT) is None:
        s.echo(
            "ATHLETICS: STOP CLIMB got no answer — if the next command is "
            "refused for practicing, send it by hand"
        )


class Training:
    """One train() call: how the commands are cycled, whether a practice
    is believed running, and the counts its reports and verdicts read."""

    def __init__(self, s, commands, stop_when_stale, pace, practice, db, walk, filler):
        self.s = s
        self.commands = commands
        self.stop_when_stale = stop_when_stale
        self.pace = pace
        self.practice = practice
        self.db = db
        self.walk = walk
        self.filler = filler
        self.practicing = False
        self.last_assert = 0.0
        self.laps = 0
        self.reports = []
        self.breaks = []  # monotonic stamps of hostile break-offs (#86)
        self.started = self.last_report = time.monotonic()
        self.report_every = report_cadence(commands, pace)


def train(
    s,
    commands,
    stop_when_stale=False,
    pace=PAUSE,
    practice=False,
    db=None,
    walk=None,
    filler=None,
):
    """Cycle the movement commands, pausing at mind-lock, and at every
    end of a practice rung — the target, a typed return, a danger, the
    rung outgrown, a ;stop — STOP CLIMB while the activity is believed
    running (#409). Returns "return", "danger", "contested" when hostiles
    keep breaking the training (#86), "too_hard" or "missing" for a
    practice the game refuses, and with stop_when_stale "stale" so auto
    mode can advance; manual mode otherwise runs until stopped (echoing
    ladder advice when gains stall). pace is the award-timer wait
    (CLIMB_TIMER_PACE for travel climbs, PAUSE for timer-exempt practice
    and manual loops). With practice, the command starts a continuous
    activity (#89) and is watched, not repeated."""
    training = Training(s, commands, stop_when_stale, pace, practice, db, walk, filler)
    try:
        while True:
            ended = wait_for_drain(training) or lap(training) or report_lap(training)
            if ended:
                return ended
    finally:
        if practice and training.practicing and not getattr(s, "dead", False):
            end_practice(s, stopping=sys.exc_info()[0] is not None)


def wait_for_drain(training):
    """At mind-lock, the common hold (client/game/trainer.py) until the
    pool drains; "return" for a typed return. A danger falls through to
    the lap's own check, and the hold resumes after it."""
    s = training.s
    current = mindstate(s.state)
    if current is None or current < MIND_LOCK:
        return None
    if not trainer.hold_at_lock(s, "ATHLETICS", "Athletics", again="climbing again"):
        if loop.wants_stop(s):
            return returned(s)
    training.reports.clear()  # a lock is the opposite of stale
    return None


def lap(training):
    """Every command once, then the award-timer wait; a danger cuts the
    lap short, the next one starting over with fresh state. The reason
    training ends, or None."""
    s = training.s
    for command in training.commands:
        if training.practicing and interlude.due(s):
            # A due chore with the practice running is refused line by
            # line — "You should stop practicing your Athletics skill
            # before you do that." to GET, STUDY and STOW (#417): STOP
            # CLIMB first; the loop re-asserts the practice after.
            end_practice(s)
            training.practicing = False
        if loop.wants_stop(s):
            return returned(s)
        reason = danger(s.state)
        if reason:
            return break_off(training, reason)
        if training.practice:
            ended = watch_practice(training, command)
            if ended:
                return ended
        else:
            climb(training, command)
    return wait_award_timer(training)


def break_off(training, reason):
    """The danger handled: "danger" when it ends the training,
    "contested" for a spot that keeps re-engaging (#86), None once it
    has passed."""
    s = training.s
    if training.practicing and reason != "dead":
        # The escape's STAND, RETREATs and move would be
        # refused for the practice still running (#409).
        end_practice(s)
        training.practicing = False
    if handle_danger(s, reason, training.commands) == "stop":
        return "danger"
    if reason == "hostiles" and contested(training):
        return "contested"
    training.practicing = False  # the escape moved us; practice ended
    return None


def contested(training):
    """This hostile break-off counted: True, said, at CONTESTED_LIMIT of
    them inside CONTESTED_WINDOW."""
    now = time.monotonic()
    training.breaks = [t for t in training.breaks if now - t < CONTESTED_WINDOW]
    training.breaks.append(now)
    if len(training.breaks) < CONTESTED_LIMIT:
        return False
    training.s.echo(
        "ATHLETICS: this spot is contested — "
        f"{CONTESTED_LIMIT} hostile break-offs in "
        f"{CONTESTED_WINDOW // 60} minutes, and spawn "
        "areas never empty on their own"
    )
    return True


def watch_practice(training, command):
    """One look at the continuous activity (#89) through the game's own
    lines, the command sent again only when it ended or every
    PRACTICE_REASSERT seconds. The game's verdict that ends the rung, or
    None."""
    s = training.s
    training.practicing, verdict = practice_seen(s, training.practicing)
    if verdict == "too_hard":
        s.echo("ATHLETICS: the game calls this climb too difficult")
        return "too_hard"
    if verdict == "missing":
        s.echo(f"ATHLETICS: no such obstacle here — {command!r} got CLIMB's help")
        return "missing"
    if verdict == "too_easy":
        s.echo("ATHLETICS: the game calls this climb no challenge")
        if training.stop_when_stale:
            return "stale"
        for line in recommendations(current_rank(s.state)):
            s.echo(line)
    now = time.monotonic()
    if not training.practicing or now - training.last_assert >= PRACTICE_REASSERT:
        s.put(command)
        training.last_assert = now
        training.practicing = True  # optimistic; the next scan corrects
    s.waitrt()
    s.sleep(PAUSE)
    return None


def climb(training, command):
    """One movement command; a rotation's stop is walked to first (#177)
    and skipped when it cannot be reached or a crowd holds it."""
    s = training.s
    if isinstance(command, dict):
        if not at_stop(training, command):
            return
        command = command["command"]
    s.put(command)
    s.waitrt()
    s.sleep(PAUSE)


def at_stop(training, stop):
    """True once the walk has reached a rotation stop free of a crowd."""
    s = training.s
    if training.walk is None or not travel.go(
        s, [stop["room"]], stop["command"], db=training.db, walk=training.walk
    ):
        s.echo(f"ATHLETICS: could not reach room {stop['room']} — skipping it")
        return False
    s.sleep(1)  # the room's players arrive with the room
    if why := taken_by(s, "at this stop"):
        s.echo(f"ATHLETICS: {why}s, skipping it")
        return False
    return True


def wait_award_timer(training):
    """The award-timer wait, once per lap back at its start room: repeat
    climbs inside the window grant nothing but cost nothing, so closing
    the loop early loses no experience and never leaves the trainer
    idling deep in a spawn room. Trouble is met within a poll instead of
    a full window. "return" for a typed return, else None."""
    s = training.s
    remaining = training.pace - PAUSE
    if remaining > 0 and training.filler is not None:
        training.filler(s)  # buffs and training casts ride the wait (#177)
    while remaining > 0:
        s.sleep(min(DANGER_POLL, remaining))
        remaining -= DANGER_POLL
        if loop.wants_stop(s):
            return returned(s)
        if danger(s.state):
            break  # the next lap's check handles it now
    return None


def report_lap(training):
    """The lap counted and the progress said when a report is due;
    stale_result's verdict on it, or None."""
    s = training.s
    training.laps += 1
    if training.practice:
        # A practice "lap" is one one-second watch-poll, not a
        # climb — report by clock, worded as what it is (#89).
        now = time.monotonic()
        if now - training.last_report < REPORT_EVERY_SECONDS:
            return None
        training.last_report = now
        done = f"practicing {max(1, round((now - training.started) / 60))}m"
    elif training.laps % training.report_every == 0:
        done = f"{training.laps} laps"
    else:
        return None
    current = mindstate(s.state)
    shown = f"{current}/34" if current is not None else "not learning yet"
    s.echo(f"{done} — Athletics mindstate {shown}")
    training.reports.append(current)
    return stale_result(s, training.reports, training.stop_when_stale)


def returned(s):
    """The graceful end a typed `;athletics return` asks for: the climb
    or swim in hand has had its roundtime; the script ends where the
    character stands (nothing to walk home to, nothing left in hand)."""
    s.echo("returning — the climb in hand is done; ending here")
    return "return"


def wait_filler(s):
    """What the award-timer wait does instead of idling: the profile's
    buffs kept up and its training casts (client/game/casting.py, the
    hunt's helpers), or None when the profile names no buff."""
    from client.game.profile import load_profile

    profile = load_profile(getattr(s.state, "name", None) or "")
    if not profile["buffs"]:
        return None
    state = casting.CastState()

    def report(what, answer):
        unknown(s, "ATHLETICS", what, answer)

    def fill(s):
        # DISCERN once before the first cast, as the hunt does: the
        # ramp's ceiling is the game's own estimate (#264: heroic
        # strength at 18 mana here, the hunt's cap 16, a backfire).
        casting.discern_slots(s, profile, state, ask, "ATHLETICS", report)
        casting.cast_buffs(s, profile, state, ask, "ATHLETICS", report)

    return fill


class Ladder:
    """An auto run: the rung in hand, the rungs given up, and the map
    and walker that reach them."""

    def __init__(self, s, db, walk, rank, filler):
        self.s = s
        self.db = db
        self.walk = walk
        self.rank = rank
        self.filler = filler
        self.rung = optimal_rung(rank)
        self.given_up = set()  # rung labels left this run (#86)


def map_and_walker(s, db, walk):
    """The community map, freshened, and its walker, where none is given."""
    if db is None or walk is None:
        from client.game.mapdb import MapDB, ensure_fresh
        from client.game.walker import walk as real_walk

        if db is None:
            ensure_fresh(s.echo)
        db = db or MapDB.load()
        walk = walk or real_walk
    return db, walk


def auto_train(s, db=None, walk=None):
    """The no-arguments mode: walk to the optimal rung and train it,
    moving up the ladder when a rung goes stale."""
    db, walk = map_and_walker(s, db, walk)
    rank = current_rank(s.state)
    if rank is None:
        rank = probe_rank(s)
    empty_hands(s)
    check_burden(s)
    ladder = Ladder(s, db, walk, rank, wait_filler(s))
    if ladder.rung is None:
        s.echo(f"no ladder rung fits rank {rank} — train manually (;help athletics)")
        return
    while ladder.rung is not None:
        commands, pace = reach_rung(ladder)
        if commands is None:
            return
        if spot_taken(ladder):
            give_up(ladder)
            continue
        result = train_rung(ladder, commands, pace)
        if result in ("danger", "return"):
            return
        ladder.rank = current_rank(s.state) or ladder.rank
        if result in ("contested", "too_hard", "missing"):
            give_up(ladder)
        elif not move_up(ladder, commands, pace):
            return


def reach_rung(ladder):
    """The walk to the rung in hand: its (commands, pace), or (None,
    None), said, when the map lost it or the walk failed."""
    s, rung = ladder.s, ladder.rung
    band = (
        f"{rung['low']}+" if rung["high"] is None else f"{rung['low']}-{rung['high']}"
    )
    s.echo(f"rank {ladder.rank}: heading to [{band}] {rung['label']}")
    commands, pace = rung_plan(ladder.db, rung)
    if commands is None:
        s.echo(f"the map lost the climb edge for {rung['label']} — try ;go2 update")
        return None, None
    if not travel.go(
        s, [rung_goal(rung)], rung["label"], db=ladder.db, walk=ladder.walk
    ):
        s.echo("could not reach the spot — stopping (;go2 there and use manual mode?)")
        return None, None
    return commands, pace


def spot_taken(ladder):
    """True, said, when a crowd holds the rung on arrival (#178)."""
    s = ladder.s
    s.sleep(1)  # the room's players arrive with the room
    # A rotation's stops are judged one by one inside the lap (a
    # crowded stop, "at this stop — a crowd, not ours, skipping it");
    # a crowded first stop is not the rung lost. It was, on
    # 2026-09-23 15:05, when a player at the first embrasure still
    # counted: Cecil went to the rank-30 mine ladder for the whole
    # task, 4/34 in 12 laps at rank 70.
    if ladder.rung.get("kind") == "rotation":
        return False
    why = taken_by(s, "training here")
    if why:
        s.echo(f"ATHLETICS: {why} spot")
    return bool(why)


def give_up(ladder):
    """The rung in hand left for the next-best one, None when no rung
    is left."""
    ladder.given_up.add(ladder.rung["label"])
    ladder.rung = fall_back(ladder.s, ladder.rank, ladder.given_up)


def train_rung(ladder, commands, pace):
    """The rung trained until train() has a reason to leave it."""
    style = (
        "timer-exempt practice"
        if pace == PAUSE
        else f"paced {pace}s to the award timer"
    )
    shown = " | ".join(
        f"{c['command']} @{c['room']}" if isinstance(c, dict) else c for c in commands
    )
    ladder.s.echo(f"training: {shown} ({style})")
    return train(
        ladder.s,
        commands,
        stop_when_stale=True,
        pace=pace,
        practice="practice" in ladder.rung,
        db=ladder.db,
        walk=ladder.walk,
        filler=ladder.filler,
    )


def move_up(ladder, commands, pace):
    """The next rung after a stale one; with none in reach the same
    rung carried on. False when the run ends."""
    s = ladder.s
    advanced = next_rung(ladder.rung, ladder.rank, exclude=ladder.given_up)
    if advanced is None:
        s.echo("gains are stale but no harder rung is in reach yet — carrying on")
        result = train(s, commands, pace=pace, practice="practice" in ladder.rung)
        if result != "contested":
            return False
        give_up(ladder)
        return True
    s.echo("this rung is outgrown — moving up the ladder")
    ladder.given_up.add(ladder.rung["label"])  # outgrown: never fallen back to
    ladder.rung = advanced
    return True


def main(s):
    if s.args and s.args[0] == "list":
        rank = current_rank(s.state)
        if rank is None:
            rank = probe_rank(s)
        for line in recommendations(rank):
            s.echo(line)
        return
    commands = parse_commands(s.args)
    if commands:
        empty_hands(s)
        if train(s, commands) == "contested":
            s.echo(
                "ATHLETICS: stopping — spawn areas never empty on their "
                "own; clear the spot or pick another (;athletics list)"
            )
        return
    auto_train(s)
