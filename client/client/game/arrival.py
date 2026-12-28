"""One move sent and its answer read, for the walker, its rides and
;hunt: await_arrival() waits for the compass frame that means the move
landed, reading the story for what turned it back; engaged_move() goes
as RETREAT, RETREAT and the move where creatures engage; stand() reads
STAND's answer. The wordings are the game's, captured.
"""

import re
from time import monotonic


ARRIVAL_TIMEOUT = 15  # seconds for the compass frame after a move

# The felled tree, captured 2026-09-11 (#157): a climb beyond the
# character's Athletics — worse armed and armored — is turned back
# with these two lines and no room change. The first names what
# hinders; "Your oak-hafted handaxe and plate vambraces make the climb
# more difficult." The second is the refusal.
# Going up: "...your footing is questionable. Reluctantly, you climb
# back down." Going down (captured 2026-09-12 on the Arthe Dale oak):
# "You attempt to climb down the tree, but you can't seem to find
# purchase." and "You start down the tree, but you find it hard going.
# Rather than risking a fall, you make your way back up." — unknown,
# they read as a stall and drew the retreat burst in a tree house.
# A third descent wording came on the next walk: "Trying to judge the
# climb, you peer over the edge.  A wave of dizziness hits you, and you
# back away from the tree."
CLIMB_REFUSALS = (
    "footing is questionable",
    "climb back down",
    "can't seem to find purchase",  # a room's description says "find purchase" too (#564)
    "make your way back up",
    "back away from the",  # "...from the tree" / "...from the branch" (Obsidian Pass, 2026-09-18)
    # The Segoltha's bank at Haven's End (2026-10-15, #564): unknown, both
    # waited out the arrival timeout and the bank was climbed again.
    "steepness is intimidating",
    "slip after a few feet",
)
# The arrival's room title: what follows it is the new room's text, and
# a refusal wording in a description is no answer (#564: "...until they
# find purchase in a clump of moss" on Derelict Road read as a turned-back
# climb, the move went twice, and a wrong edge went to the local map).
ROOM_TITLE = re.compile(r"^\[[^\]]+\]$")
# A climb (or a stow) attempted sitting — what a turned-back climb
# leaves you — answers with these (captured on the retry, 2026-09-11);
# the same retry, which STANDs first, is the remedy.
POSTURE_REFUSALS = ("You must be standing", "You must stand first")
# A plain move sent kneeling — a prayer leaves you so — answers "You
# can't do that while kneeling!" (captured 2026-09-19 in the Tower of
# Honor's chapel, #220); the sitting and lying wordings are assumed.
# STAND and one retry, not the engaged-stall burst.
KNEELING_REFUSALS = ("while kneeling", "while sitting", "while lying down")
# A move sent engaged: "You are engaged to a yellow-bristled gremlin at
# melee range!" (Crannach, 2026-10-13) and "You can't do that while
# engaged!" (the Glaren Kweld grass). Read as the stall it is at once,
# not after ARRIVAL_TIMEOUT's fifteen seconds among the attackers.
ENGAGED_REFUSALS = ("You are engaged to", "while engaged")
# A move that throws the character down instead: "You slip in the mud and
# fall flat on your back!" on Reshalia Trade Road's farmland (Crannach,
# 2026-10-11 and three times on 2026-10-12, #528). It read as a stall, the
# RETREAT burst drew "You must stand first.", and the step was closed as
# turned back. The same STAND and one retry as a kneeling refusal.
FALLS = ("fall flat on your back",)
# STAND's answers, captured: "You stand back up.", "You are already
# standing.", and two refusals — "You are overburdened and cannot
# manage to stand." (Roundtime 9-10 s; #411, a box run that sat on
# overburdened) and "You are so unbalanced you cannot manage to
# stand." Balance comes back in seconds; a load does not.
STAND_ANSWERS = ("You stand back up", "already standing", "cannot manage to stand")
STAND_REFUSED = ("cannot manage to stand",)
STAND_SECONDS = 2.0  # the answer window
BALANCE_WAIT = 3  # seconds before the one retry an unbalanced STAND gets
# An exit the map has and the game has not: the Riverbank Mudflats'
# "go panel" answered "I could not find what you were referring to."
# (2026-09-18) — a hidden way, or a map edge that is wrong. Closed for
# the walk like a gated way, and the route planned again.
# A guard who wants coin first: Ratha's Uasin Dock ramp answered a
# character with no gold lirum 'A guard frowns at you.' and 'A guard
# whispers, "HEH!  Come back when you got hard coin!"' and kept him up
# top — read as an off-course arrival until #518 (2026-10-10). Closed
# for the walk; ;harajaal pays him.
WAY_REFUSALS = (
    "could not find what you were referring",
    "You can't go there",
    "Come back when you got hard coin",
    "You can't do that here",  # the Estate Holder ring's PUSH indoors (#521)
)
# A way the game closes to the character — a circle or guild gate the
# map cannot know: the Paladins' Guild's back trail from the Northeast
# Customs answered a circle-2 Paladin "You're not experienced enough to
# go there." and left him where he stood (captured 2026-09-18, #209).
# Not a stall: no retreat, no retry — the edge is closed for the run
# and the route planned again without it. The same trail answers a guild
# it keeps out "Barbarians are not allowed to go there." (captured
# 2026-09-26, a circle-1 Barbarian walked toward the Paladins' Guild: a
# stall, a RETREAT burst, the trail again, "stalled at step 148").
GATE_REFUSALS = ("not experienced enough to go there", "not allowed to go there")
# A shop's door at night (captured 2026-10-09 23:35 at Throne City's
# Seven Star Exchange and Pawn, #512): "You stop as you realize that the
# marble house is closed for the night." — it opened at sunrise, about
# twenty minutes on. Not a stall and no way round: the walk ends, said,
# and night_shut() tells the caller, who may wait for the morning.
SHUT_AT_NIGHT = ("closed for the night",)


# A move sent into roundtime — a hidden path's SEARCH still running —
# answers "...wait 7 seconds." and nothing moves (captured 2026-09-28 at
# the Foothills' Stony Incline, #367): the roundtime is slept out and
# the move sent again, never the stall's retreat burst.
ROUNDTIME_WAIT = re.compile(r"\.\.\.wait (\d+) seconds?")
ROUNDTIME_RETRIES = 3
_HINDERS = re.compile(r"Your (.+?) makes? the climb more difficult")


def hindering_nouns(text):
    """The nouns of the items a "make the climb more difficult" line
    names — "oak-hafted handaxe and plate vambraces" → handaxe,
    vambraces — the words STOW takes."""
    match = _HINDERS.search(text)
    if not match:
        return []
    items = re.split(r",\s*|\s+and\s+", match.group(1))
    return [item.split()[-1] for item in items if item.strip()]


DIRECTIONS = {
    "n": "north",
    "s": "south",
    "e": "east",
    "w": "west",
    "ne": "northeast",
    "nw": "northwest",
    "se": "southeast",
    "sw": "southwest",
    "up": "up",
    "down": "down",
    "out": "out",
}


def read_story(s, seconds, until=(), streams=("",)):
    """The story text that arrives within `seconds`, ending early once
    a piece holds any of `until`."""
    deadline = monotonic() + seconds
    seen = []
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        item = s.get(timeout=min(remaining, 0.5), streams=streams)
        if item is None:
            continue
        text = item[1] if isinstance(item, tuple) else item
        seen.append(text)
        if any(needle in text for needle in until):
            break
    return "".join(seen)


def engaged_move(s, move):
    """One move where creatures engage (the Glaren Kweld grass, a river's
    swims), True on arrival: with hostiles in the room, or the move
    stalled, it goes as RETREAT, RETREAT and the move back to back. Sent
    into roundtime ("...wait 1 seconds.", a stroke one second after the
    last in the Faldesu, 2026-10-11), it waits that out and goes again."""
    s.waitrt()
    drop_frames(s)
    if getattr(s.state, "hostiles", None):
        s.put("retreat")
        s.put("retreat")
    outcome, _, _ = send_move(s, move)
    if outcome == "stalled":
        s.put("retreat")
        s.put("retreat")
        s.put(move)
        outcome, _, _ = await_arrival(s)
    return outcome == "arrived"


def step_out(s):
    """One move out of the room: OUT where the compass offers it, else
    its first exit; True on arrival."""
    ways = list(getattr(s.state, "compass", None) or [])
    if not ways:
        return False
    s.waitrt()
    drop_frames(s)
    s.put("out" if "out" in ways else DIRECTIONS.get(ways[0], ways[0]))
    outcome, _, _ = await_arrival(s)
    return outcome == "arrived"


def open_ways(s):
    """The room's exits in full ("north"), from the parser's compass."""
    return {DIRECTIONS.get(way, way) for way in getattr(s.state, "compass", None) or []}


def await_arrival(s, timeout=ARRIVAL_TIMEOUT):
    """Wait for the compass frame that means the move landed, reading
    the story meanwhile for a climb turned back or a way closed to the
    character. ("arrived" | "refused" | "closed" | "stalled", the
    hindering item nouns a refusal named, the story text seen — the
    climb log keeps the wording, #159)."""
    deadline = monotonic() + timeout
    hindering = []
    seen = []
    landed = False  # the new room's title came: only the compass is awaited
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            return "stalled", hindering, "".join(seen)
        item = s.get(timeout=remaining, streams=None)
        if item is None:
            return "stalled", hindering, "".join(seen)
        stream, text = item
        if stream == "compass":
            return "arrived", hindering, "".join(seen)
        if stream:
            continue  # a dock's stream: not the story
        seen.append(text)
        landed = landed or bool(ROOM_TITLE.match(text.strip()))
        if landed:
            continue
        hindering.extend(hindering_nouns(text))
        if any(needle in text for needle in CLIMB_REFUSALS + POSTURE_REFUSALS):
            return "refused", hindering, "".join(seen)
        if any(needle in text for needle in SHUT_AT_NIGHT):
            return "shut", hindering, "".join(seen)
        if any(needle in text for needle in GATE_REFUSALS + WAY_REFUSALS):
            return "closed", hindering, "".join(seen)
        if any(needle in text for needle in KNEELING_REFUSALS + FALLS):
            return "posture", hindering, "".join(seen)
        if any(needle in text for needle in ENGAGED_REFUSALS):
            return "stalled", hindering, "".join(seen)
        if ROUNDTIME_WAIT.search(text):
            return "roundtime", hindering, "".join(seen)


def drop_frames(s):
    """Discard any stale compass frames, so the next one that arrives
    pairs with the move about to go out — a spurious frame must never
    desync the walk (the double-frame bug, structurally prevented)."""
    while s.get(timeout=0, streams=("compass",)) is not None:
        pass


def send_move(s, move):
    """The move sent and its answer read (await_arrival's); sent into
    roundtime (#367) it sleeps that out and goes again."""
    s.put(move)
    answer = await_arrival(s)
    for _ in range(ROUNDTIME_RETRIES):
        outcome, _, wording = answer
        if outcome != "roundtime":
            break
        match = ROUNDTIME_WAIT.search(wording)
        s.sleep(int(match.group(1)) + 0.5 if match else 1)
        s.waitrt()
        s.put(move)
        answer = await_arrival(s)
    return answer


def answer_line(wording, needles):
    """The story line that holds one of `needles` — the game's answer —
    else the first line: a bystander's "Sekhhtha goes west." arrived
    before "You're not experienced enough to go there." and stood in
    for it in the echo (2026-09-27, #359)."""
    lines = wording.strip().splitlines() or ["?"]
    return next(
        (line for line in lines if any(needle in line for needle in needles)),
        lines[0],
    )


def stand(s):
    """STAND with the answer read (#411): (True, "") once standing —
    "You stand back up.", "You are already standing.", or nothing in
    the window — else (False, the refusal's line). An unbalanced
    refusal gets one retry after BALANCE_WAIT; an overburdened one
    does not, the load has to go first."""
    line = ""
    for attempt in range(2):
        s.put("stand")
        wording = read_story(s, STAND_SECONDS, until=STAND_ANSWERS)
        s.waitrt()
        if not any(needle in wording for needle in STAND_REFUSED):
            return True, ""
        line = answer_line(wording, STAND_REFUSED)
        if "unbalanced" in wording and attempt == 0:
            s.sleep(BALANCE_WAIT)
            continue
        break
    return False, line


def stand_advice(refusal):
    """What to do about a STAND the game refused."""
    if "overburdened" in refusal:
        return "bank or stow the load first"
    if "unbalanced" in refusal:
        return "your balance has to come back first"
    return "the walk cannot start"
