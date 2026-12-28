"""The rides on the walker's way: ferries, barges, ships, the mammoths,
the Obsidian Pass gondola, the river swims, Hara'jaal's grass, a gate's
passport and the ice road's skates.

A map edge that runs one of bescort's routes (mapdb.ride_of) names its
handler in RIDE_HANDLERS: handler(s, argument) boards and crosses, and
answers "landed" with the step's own move off it still the walker's to
send, or what stopped it: "stuck", "unknown", "caravan", "passport",
"fare <coin>", "no <craft>". The fare a captain refused is fetched by
fetch_fare() (;bank).
"""

import re
from time import monotonic

from client.game import money
from client.game.arrival import (
    WAY_REFUSALS,
    answer_line,
    await_arrival,
    engaged_move,
    open_ways,
    read_story,
)
from client.game.mapdb import normalize_title


# The Faldesu ferry (#205), after bescort's take_rh_ferry, captured on
# the first ride (2026-09-18, North Road, Ferry → Riverhaven). GO FERRY
# with the ferry out: "[Assuming you mean the ferry His Daring
# Exploit.]" / "I could not find what you were referring to."; then
# "You can see the ferry "Her Opulence" approaching the dock." and "The
# ferry "Her Opulence" pulls up to the dock." GO FERRY with it in: "The
# Captain stops you and requests a transportation fee of 30 lirums as
# you board the craft." and the room is the ferry ([Her Opulence],
# "Obvious paths: none", a compass frame) — boarding is the room
# change, not a wording. With no lirums on you: "Hey," he says, "You
# haven't got enough lirums to pay for your trip.  Come back when you
# can afford the fare." / "The Captain frowns.  "But I see you're
# pretty young and don't have the sense to keep enough coins on ya fer
# emergencies, so I'll just add it to yer debt." / "[Your debt to the
# province of Therengia is being increased by 30 lirums.]" — and you
# are aboard all the same (the refusal that leaves you on the dock, for
# a character the captain does not call young, was captured at the
# Riverhaven dock on 2026-09-26 with 13 lirums on hand: "[Assuming you
# mean the ferry His Daring Exploit.]", the fee line, then the "Hey,"
# line above — and nothing more, the character still on the dock).
# Aboard: "Next departure in one minute!", "All ashore who's going
# ashore!", "Cast off!", "You feel the ferry shudder slightly as it
# shoves off.", the quarter-way lines, "You are nearing the docks.",
# then "The ferry "Her Opulence" reaches the dock and its crew ties the
# ferry off." GO DOCK lands on [Riverhaven, Ferry Dock].
FERRY_ANSWER_SECONDS = 4  # GO FERRY's answer: the room change, or the refusal
FERRY_WAIT_SECONDS = 900  # a ferry's round trip: the longest wait for one
FERRY_POLL_SECONDS = 60  # between GO FERRYs while the ferry is out
FERRY_AWAY = (
    "not here",
    "could not find what you were referring",
    "until the next one arrives",
    # Alfren's Ferry (bescort's take_xing_ferry; the first captured on
    # the first crossing, 2026-09-18, the second still bescort's)
    "no ferry here to go aboard",
    "just pulled away from the dock",
    # The Ain Ghazal ferry, Damaris' Kiss or Evening Star (bescort's
    # take_ain_ghazal_ferry, its ferry1): no boat at the dock (captured
    # at Hibarnhvidar's, 2026-10-16, #555), on its way, or full.
    "What were you referring to",
    "is steadily approaching",
    "You see that the",
    "cannot take any more passengers",
)
FERRY_NO_FARE = ("afford the fare",)
WEALTH_SECONDS = 2  # WEALTH's answer, read for the purse beside a refused fare
FERRY_FEE = re.compile(r"transportation fee of (\d+ \w+)")
# Alfren's, captured 2026-09-18: "The Captain stops you and requests a
# transportation fee of 35 kronars as you board the craft." / "You
# hand him your kronars and climb aboard." — the fee line is the
# Faldesu's shape, so FERRY_FEE reads it; the nod is bescort's.
FERRY_PAID = ("you hand him", "gives you a little nod")
FERRY_ON_DEBT = ("add it to yer debt", "debt to the province")
FERRY_ARRIVES = (
    "pulls into the dock",
    "pulls up to the dock",
    "comes to an easy landing at the dock",  # the Ain Ghazal ferry (bescort's)
)
FERRY_LANDS = ("ties the ferry off", "You come to a very soft stop")
# The Riverhaven–Throne City barges (#506): the Riverhawk and the
# Imperial Glory, bescort's haven_throne route, captured 2026-10-09/10 on
# both docks. A barge is boarded by its name's last word (GO RIVERHAWK,
# GO GLORY): the dock's object line reads "the barge Riverhawk and a
# brushy break in the undergrowth", so the name is the capitalized
# word or two after "the barge " and nothing past them (a reader that
# took the rest boarded the undergrowth). Approach: "You can see a
# barge nearing the dock.", when GO <name> answers "You can't do that
# right now.", then "A barge pulls into the dock." The fee line is the
# ferry's shape (120 Lirums); the landing "The barge pulls into dock and
# its crew quickly ties the barge off."; GO DOCK steps off. A barge
# stays a minute and crosses in six; the two alternate.
BARGE_ANSWER_SECONDS = 4
BARGE_WAIT_SECONDS = 900
BARGE_POLL_SECONDS = 30
BARGE_NOT_YET = ("can't do that right now",)
BARGE_ARRIVES = ("pulls into the dock",)
BARGE_LANDS = ("ties the barge off",)
_BARGE_NAME = re.compile(r"\bthe barge (?P<name>[A-Z][\w']*(?: [A-Z][\w']*)?)")
# The sea mammoths (#515), bescort's take_mammoth: Fang Cove's dock
# (8301) to Ratha's Shore Walk (11130) on the massive one, to
# Acenamacra's pier (2239) on the tall one, free (Elanthipedia: Sea
# Mammoths). JOIN SEA MAMMOTH (or TALL) with it in: 'You join the
# Merelew driver.  "Right this way, sir."' and the room is [Aboard the
# Mammoth, Platform] (captured 2026-10-10 at Fang Cove, the driver's
# call before it: "I'm leaving shortly, returning to Ratha."). Every line
# of the ride comes on the `atmospherics` stream, and a ride that read
# only the story waited past its landing (2026-10-10): the departure
# ("...he pulls the ladders, secures them and then slowly turns the
# mammoth towards the water." — or "The ground beneath you, if it can be
# called such, rumbles deeply..."), five minutes of sea, then the landing,
# which sets the rider ashore on its own — "The burly beast trumpets a
# series of watery blasts..." onto [Fang Cove, Dock], 'The handler atop
# the beast's head calls back, "Here we are, ladies and gentlemen!..."'
# onto [Shore Walk, Rocky Path]. LOOK is the step's move after it, for
# the compass frame the arrival check reads. Up to ten minutes at the
# dock before it left, both rides. A docked mammoth is in the dock's
# listing, "You also see a massive sea mammoth and a ladder." (captured
# 2026-10-10/11), and it comes in with "A watery trumpeting sound heralds
# the swift approach and arrival of a massive sea mammoth." and the
# driver's call, "[JOIN SEA MAMMOTH before it leaves if you would like to
# go to Ratha.]" (or "[JOIN TALL MAMMOTH ...]", the wiki's). JOIN goes
# out only then: a JOIN sent at an empty dock, every thirty seconds and
# then every five minutes, filled the window ("What were you referring
# to?"), and the operator asked for the boarding alone (2026-10-11).
MAMMOTH_ANSWER_SECONDS = 4
MAMMOTH_WAIT_SECONDS = 1200  # a round trip and its two stops
MAMMOTH_LOOK_SECONDS = 2  # between looks at the dock's listing
_DOCKED = {
    "sea": re.compile(r"\bmassive\b[\w' -]*\bmammoth\b", re.I),
    "tall": re.compile(r"\btall\b[\w' -]*\bmammoth\b", re.I),
}
MAMMOTH_STREAMS = ("", "atmospherics")
MAMMOTH_AWAY = ("What were you referring to",)
# A Trader with a caravan out, wherever it waits (Fang Cove, 2026-10-18,
# the caravan at Wolf Clan): "You start towards a tall sea mammoth, but
# realize it isn't properly equipped for transporting a two auroch
# caravan.  The guild wouldn't be happy should it be harmed."
MAMMOTH_CARAVAN = ("isn't properly equipped for transporting",)
MAMMOTH_LANDS = (
    "trumpets a series of watery blasts",
    "Here we are, ladies and gentlemen",
)
# The Jolas between Mer'Kresh's Wharf End (6542) and Hara'jaal's Sumilo
# Dock (15253), bescort's jolas route, ridden by hand 2026-10-10 (#515):
# moored, the dock lists "The Jolas" ("The Jolas ties off to the
# Mer'Kresh docks!" as it comes in); GO JOLAS — "You climb onto the
# Jolas." onto [The Jolas, Fore Deck]; it stays about fifteen minutes,
# crosses in thirteen and lands with "The captain barks the order to tie
# off the Jolas to the docks." (bescort's wait line); GO DOCK at
# Hara'jaal and GO END at Mer'Kresh both answer "You disembark." (the
# first walker ride, 20:46 to 21:12 on 2026-10-10, onto Wharf End). Its
# slate's countdown is not the next docking: "2 hours 22 minutes" and the
# ship tied up two minutes later.
JOLAS_ANSWER_SECONDS = 4
JOLAS_WAIT_SECONDS = 3600  # a round trip: two crossings and two stays
JOLAS_POLL_SECONDS = 30
JOLAS_MOORED = "The Jolas"
JOLAS_ARRIVES = ("The Jolas ties off",)
JOLAS_LANDS = ("tie off the Jolas to the docks",)
# The sand barge between Hvaral's Dry Dock (3766) and Outside Muspar'i's
# Barge Platform (6872), bescort's sandbarge (#555): free, twenty minutes
# with two at the Desert Oasis (Elanthipedia: Sand barge). GO BARGE
# boards ("One of the barge's crew members watching ..."); with none in,
# "What were you referring to?" or "You can't do that right now." until
# "A sand barge pulls ..."; the far end's "The sand barge pulls into
# dock" is left by GO PLATFORM at Muspar'i, GO DOCK at Hvaral; the
# oasis's stop "pulls up to a desert oasis". Bescort's wordings, not yet
# captured.
SANDBARGE_ANSWER_SECONDS = 4
SANDBARGE_WAIT_SECONDS = 1800  # two barges' round trips: the longest wait
SANDBARGE_ABOARD = ("crew members watching",)
SANDBARGE_AWAY = ("What were you referring to", "can't do that right now")
SANDBARGE_ARRIVES = ("A sand barge pulls",)
SANDBARGE_LANDS = ("The sand barge pulls into dock",)
SANDBARGE_LEAVE = {"hvaral": "go platform", "muspari": "go dock"}  # by its start
# Arnshal Keep's west gate (3698 → 3706), bescort's hvaral_passport
# (#555): GO GATE with a passport in hand, else "A soldier moves a pike
# across the way to block your passage." (Elanthipedia: Arnshal Keep).
# GET MY PASSPORT on an old one: "Realizing your passport has expired"
# (bescort's); a new one is ASKed of the licenser at Ibec Hall's Passport
# Office in Therenborough, twice as bescort does ("The licenser takes",
# "Having a passport will allow").
PASSPORT_SECONDS = 4
PASSPORT_HELD = ("You get", "You are already", "You pick up")
PASSPORT_STALE = ("passport has expired", "What were you referring to")
# Hara'jaal's Glaren Kweld grassland (#519): dozens of rooms under one
# title, three on the map (the slope's top 11411, the rock 11412, the
# trail room 11416). CLIMB SLOPE from the top lands among the slope
# rooms; NORTHEAST runs round the grass to the room that lists a rock
# (24 moves, 2026-10-10) and on to the slope rooms again — bescort's
# hara_polo up and down, the map's edges between 11411 and 11412.
GRASS_TITLE = "hara'jaal, glaren kweld"
GRASS_STEPS = 40  # NORTHEASTs before the grass is called a loss
GRASS_ROCK = re.compile(r"\brock\b")
GRASS_SLOPE = re.compile(r"\bslope\b")
# The rivers' swims (mapdb.SWIMS, bescort's): strokes before one is
# called lost, and the Segoltha's three bank rooms by their game uids
# (map 19373 the wreck, 19457 and 15888 the north bank).
SWIM_STROKES = 40
SEGOLTHA_UIDS = {19373: 241538, 19457: 241503, 15888: 241522}
# The Obsidian Pass gondola (#211), after bescort's ride_gondola and
# captured on the first ride (2026-09-18): GO GONDOLA at a platform
# lands in the cab ([Gondola, Cab North], a room: a compass frame) or
# answers "There is no wooden gondola here.  You'll have to wait for
# it to come back around." — the platform's story then reads "The
# gondola arrives at the center of the chasm, and keeps heading
# north.", "The gondola swings closer to the platform." and "The
# gondola stops on the platform and the door silently swings open.";
# aboard, the direction is sent as bescort does ("You go south." into
# [Gondola, Cab South]), "The door swings shut of its own accord, and
# the gondola pushes off.", the crossing's lines, and "With a soft
# bump, the gondola comes to a stop at its destination.", then OUT
# ("You go out." onto [Obsidian Pass, Platform]). The wiki: three
# minutes across, two at each platform, LOOK GONDOLA for its progress.
GONDOLA_ANSWER_SECONDS = 4
GONDOLA_WAIT_SECONDS = 600  # a stop and a crossing
GONDOLA_ATTEMPTS = 3
GONDOLA_AWAY = ("no wooden gondola here",)
GONDOLA_DOOR = ("door silently swings open",)
GONDOLA_STOPS = ("soft bump",)


def _heard(needles, text):
    return any(needle in text for needle in needles)


def _crossed(s, seconds, lands, never, streams=("",)):
    """The crossing read to its landing: "landed", or "stuck", said, when
    none of `lands` came within `seconds`."""
    if _heard(lands, read_story(s, seconds, until=lands, streams=streams)):
        return "landed"
    s.echo(f"{never} in {seconds // 60} minutes — stopping here")
    return "stuck"


def _unread(s, command, answer):
    """An answer outside the tables: quoted, and "unknown"."""
    first = (answer.strip().splitlines() or ["(silence)"])[0]
    s.echo(f"{command} answered {first!r} — please report it — stopping here")
    return "unknown"


def _fee(answer):
    fee = FERRY_FEE.search(answer)
    return fee.group(1) if fee else ""


def _fare_refused(s, craft, answer):
    """The refusal quoted by the game's own line, not the "[Assuming you
    mean the ferry ...]" note ahead of it (#337), and the fare against
    the purse; "fare <coin>"."""
    fee = _fee(answer)
    s.echo(
        f"the {craft} refused the fare"
        + (f" of {fee}" if fee else "")
        + fare_purse(s, fee)
        + f": {answer_line(answer, FERRY_NO_FARE)!r}"
    )
    return f"fare {fare_coin(answer)}".strip()


def ride_gondola(s, direction="", aboard=None):
    """Board the gondola at this platform and cross (#211): "landed"
    when it stopped at the far platform (OUT is still the caller's to
    send, with the arrival check), "no gondola" when none came within
    GONDOLA_WAIT_SECONDS, "stuck" when the ride never stopped,
    "unknown" for an answer outside the table. `aboard` is called in
    the cab before the direction goes (;trade waits there for its
    caravan, as trade.lic does)."""
    for _ in range(GONDOLA_ATTEMPTS):
        s.waitrt()
        s.put("go gondola")
        outcome, _, answer = await_arrival(s, timeout=GONDOLA_ANSWER_SECONDS)
        if outcome == "arrived":
            s.echo("aboard the gondola — crossing the pass")
            if aboard:
                aboard()
            if direction:
                s.put(direction)  # bescort moves the cab's way once aboard
            ridden = _crossed(
                s, GONDOLA_WAIT_SECONDS, GONDOLA_STOPS, "the gondola never stopped"
            )
            if ridden == "landed":
                s.waitrt()
            return ridden
        if _heard(GONDOLA_AWAY, answer):
            s.echo("no gondola at the platform — waiting for it")
            arrival = read_story(s, GONDOLA_WAIT_SECONDS, until=GONDOLA_DOOR)
            if not _heard(GONDOLA_DOOR, arrival):
                s.echo(
                    f"no gondola came in {GONDOLA_WAIT_SECONDS // 60} minutes"
                    " — stopping here"
                )
                return "no gondola"
            continue
        return _unread(s, "GO GONDOLA", answer)
    s.echo(
        f"the gondola would not take you in {GONDOLA_ATTEMPTS} tries — stopping here"
    )
    return "no gondola"


# The copper a refused fare fetches: ;bank keep=N withdraws the
# province's coin to an empty purse at the nearest teller, and the walk
# is planned again from there (#455, after #454's travel purse).
FARE_PURSE = 200
_FARE_COIN = re.compile(r"\b(kronars|lirums|dokoras)\b", re.IGNORECASE)


def fare_coin(answer):
    """The coin a captain refused the fare in ("lirums"), from the fee
    line or the refusal's "enough lirums"; "" when neither names one."""
    match = _FARE_COIN.search(str(answer or ""))
    return match.group(1).lower() if match else ""


def fetch_fare(s, coin=""):
    """;bank keep=FARE_PURSE, and <coin>=FARE_PURSE when the captain named
    one, run through the handle and waited for: the fare a ferry refused
    for coin (#455). The coin named is kept out of ;bank's foreign sweep
    and topped up at the changer — a bare keep= changed the lirums a
    Faldesu fare wants straight back to kronars (#507); where it is the
    province's own coin ;bank says so and keep= covers it. True when
    ;bank ran to its end; False, said, when the handle cannot start it
    (a ;bank already running is the operator's)."""
    run = getattr(s, "run", None)
    running = getattr(s, "is_running", None)
    if run is None or running is None:
        return False
    args = [f"keep={FARE_PURSE}"] + ([f"{coin}={FARE_PURSE}"] if coin else [])
    if not run("bank", args):
        s.echo("could not start ;bank for the fare — fetch coins by hand")
        return False
    s.echo(f"fetching the fare: ;bank {' '.join(args)}, then the way again")
    while running("bank"):
        s.sleep(1)
    return True


def ride_ferry(s, direction=""):
    """Board the ferry at this dock and cross (#205): "landed" when the
    far dock is reached (GO DOCK is still the caller's to send, with
    the arrival check), "fare" when refused for coin and left on the
    dock, "no ferry" when none came within FERRY_WAIT_SECONDS, "stuck"
    when the crossing never docked, "unknown" for an answer outside the
    table. Boarding is the room change after GO FERRY (a compass
    frame), whatever the captain says about the fare — the Faldesu's
    captain puts it on your Therengian debt when you have no lirums and
    lets you aboard. While the ferry is out, GO FERRY is tried again
    every FERRY_POLL_SECONDS; the same routine serves Alfren's Ferry
    over the Segoltha, captured on 2026-09-18 with the same arrival
    ("pulls into the dock") and fee lines, 35 kronars."""
    waiting = False  # the wait is said once, not every poll (the operator, 2026-10-10)
    for _ in range(max(1, round(FERRY_WAIT_SECONDS / FERRY_POLL_SECONDS))):
        s.waitrt()
        s.put("go ferry")
        outcome, _, answer = await_arrival(s, timeout=FERRY_ANSWER_SECONDS)
        if outcome == "arrived":
            fee = _fee(answer)
            if _heard(FERRY_ON_DEBT, answer):
                s.echo(
                    "aboard the ferry — no lirums on you, so the captain put the "
                    f"fare{' of ' + fee if fee else ''} on your Therengian "
                    "debt (;debt pay settles it) — crossing"
                )
            else:
                s.echo(
                    "aboard the ferry"
                    + (f" — fare {fee}" if fee else "")
                    + " — crossing"
                )
            return _crossed(
                s, FERRY_WAIT_SECONDS, FERRY_LANDS, "the ferry never docked"
            )
        if _heard(FERRY_NO_FARE, answer):
            return _fare_refused(s, "ferry", answer)
        if _heard(FERRY_AWAY, answer):
            if not waiting:
                s.echo(
                    "no ferry at the dock — waiting for one "
                    f"(up to {FERRY_WAIT_SECONDS // 60} minutes)"
                )
                waiting = True
            read_story(s, FERRY_POLL_SECONDS, until=FERRY_ARRIVES)
            continue
        return _unread(s, "GO FERRY", answer)
    s.echo(f"no ferry came in {FERRY_WAIT_SECONDS // 60} minutes — stopping here")
    return "no ferry"


def fare_purse(s, fee):
    """ ", you carry <coins>" for a fare's currency ("30 lirums"), from
    WEALTH (no roundtime, nothing changes); "" when the currency or the
    answer is not known."""
    currency = fee.split()[-1].capitalize() if fee else ""
    if currency not in money.CURRENCIES:
        return ""
    s.put("wealth")
    carried = money.parse_wealth(read_story(s, WEALTH_SECONDS))["carried"]
    if currency not in carried:
        return ""
    return f", you carry {money.phrase(carried[currency], currency)}"


def barge_name(text):
    """The barge a room's object line or a story piece names, as GO takes
    it — its name's last word, lowered: "riverhawk" from "the barge
    Riverhawk and a brushy break ...", "glory" from "the barge Imperial
    Glory"; None when none is listed."""
    match = _BARGE_NAME.search(str(text or ""))
    if not match:
        return None
    return match.group("name").split()[-1].lower()


def ride_barge(s, direction=""):
    """Board the barge at this dock by its name and cross (#506): "landed"
    at the far dock (GO DOCK is the caller's), "fare" when refused for
    coin, "no barge" when none came within BARGE_WAIT_SECONDS, "stuck"
    when the crossing never docked, "unknown" for an answer outside the
    table. The name comes from the room's objects, else from the story
    that brings the barge in; a barge still nearing answers GO with
    BARGE_NOT_YET and is tried again once it docks."""
    deadline = monotonic() + BARGE_WAIT_SECONDS
    waiting = False  # said once, not every poll (the operator, 2026-10-10)
    while monotonic() < deadline:
        name = barge_name(getattr(s.state, "room_objs", ""))
        if not name:
            if not waiting:
                s.echo(
                    "no barge at the dock — waiting for one "
                    f"(up to {BARGE_WAIT_SECONDS // 60} minutes)"
                )
                waiting = True
            story = read_story(s, BARGE_POLL_SECONDS, until=BARGE_ARRIVES)
            name = barge_name(story) or barge_name(getattr(s.state, "room_objs", ""))
            if not name:
                continue
        s.waitrt()
        s.put(f"go {name}")
        outcome, _, answer = await_arrival(s, timeout=BARGE_ANSWER_SECONDS)
        if outcome == "arrived":
            fee = _fee(answer)
            s.echo(
                f"aboard the barge {name}"
                + (f" — fare {fee}" if fee else "")
                + " — crossing"
            )
            return _crossed(
                s, BARGE_WAIT_SECONDS, BARGE_LANDS, "the barge never docked"
            )
        if _heard(BARGE_NOT_YET, answer):
            read_story(s, BARGE_POLL_SECONDS, until=BARGE_ARRIVES)
            continue
        if _heard(FERRY_NO_FARE, answer):
            return _fare_refused(s, "barge", answer)
        return _unread(s, f"GO {name.upper()}", answer)
    s.echo(f"no barge came in {BARGE_WAIT_SECONDS // 60} minutes — stopping here")
    return "no barge"


def ride_jolas(s, mode=""):
    """Board the Jolas at this dock and cross (#515): "landed" once it
    ties off at the far dock (the step's GO DOCK or GO END is the
    caller's), "no ship" when none came within JOLAS_WAIT_SECONDS,
    "stuck" when the crossing never tied off, "unknown" for an answer
    outside the table."""
    deadline = monotonic() + JOLAS_WAIT_SECONDS
    waiting = False  # said once, not every poll (the operator, 2026-10-10)
    while monotonic() < deadline:
        if JOLAS_MOORED not in str(getattr(s.state, "room_objs", "") or ""):
            if not waiting:
                s.echo(
                    "the Jolas is not in — waiting for it "
                    f"(up to {JOLAS_WAIT_SECONDS // 60} minutes)"
                )
                waiting = True
            read_story(s, JOLAS_POLL_SECONDS, until=JOLAS_ARRIVES)
            continue
        s.waitrt()
        s.put("go jolas")
        outcome, _, answer = await_arrival(s, timeout=JOLAS_ANSWER_SECONDS)
        if outcome == "arrived":
            s.echo("aboard the Jolas — crossing")
            return _crossed(
                s, JOLAS_WAIT_SECONDS, JOLAS_LANDS, "the Jolas never tied off"
            )
        if _heard(WAY_REFUSALS, answer):
            continue  # it cast off as we went: wait for the next
        return _unread(s, "GO JOLAS", answer)
    s.echo(f"no Jolas came in {JOLAS_WAIT_SECONDS // 60} minutes — stopping here")
    return "no ship"


def ride_sandbarge(s, start=""):
    """Board the sand barge at this dock and ride it to the far end
    (#555): "landed" there (SANDBARGE_LEAVE's GO is the caller's), "no
    barge" when none came within SANDBARGE_WAIT_SECONDS, "stuck" when the
    ride never docked, "unknown" for an answer outside the table. GO BARGE
    goes out again only once a barge pulls in."""
    deadline = monotonic() + SANDBARGE_WAIT_SECONDS
    waiting = False  # said once, not every poll (the operator, 2026-10-10)
    while monotonic() < deadline:
        s.waitrt()
        s.put("go barge")
        answer = read_story(
            s, SANDBARGE_ANSWER_SECONDS, until=SANDBARGE_ABOARD + SANDBARGE_AWAY
        )
        if _heard(SANDBARGE_ABOARD, answer):
            s.echo("aboard the sand barge — riding")
            return _crossed(
                s,
                SANDBARGE_WAIT_SECONDS,
                SANDBARGE_LANDS,
                "the sand barge never docked",
            )
        if _heard(SANDBARGE_AWAY, answer):
            if not waiting:
                s.echo(
                    "no sand barge at the dock — waiting for one "
                    f"(up to {SANDBARGE_WAIT_SECONDS // 60} minutes)"
                )
                waiting = True
            read_story(s, deadline - monotonic(), until=SANDBARGE_ARRIVES)
            continue
        return _unread(s, "GO BARGE", answer)
    s.echo(
        f"no sand barge came in {SANDBARGE_WAIT_SECONDS // 60} minutes — stopping here"
    )
    return "no barge"


def show_passport(s, _=""):
    """A passport in hand for Arnshal Keep's west gate (#555): "landed"
    with it out (GO GATE, then STOW PASSPORT, are the caller's),
    "passport" when there is none or it has expired."""
    s.waitrt()
    s.put("get my passport")
    answer = read_story(s, PASSPORT_SECONDS, until=PASSPORT_HELD + PASSPORT_STALE)
    if _heard(PASSPORT_STALE, answer):
        s.echo("no passport for Arnshal Keep's gate, or an expired one")
        return "passport"
    if _heard(PASSPORT_HELD, answer):
        return "landed"
    return _unread(s, "GET MY PASSPORT", answer)


def docked(s, kind):
    """True while the dock's listing names the `kind` ("sea": the massive
    one, "tall") of mammoth."""
    objs = str(getattr(getattr(s, "state", None), "room_objs", "") or "")
    return _DOCKED[kind].search(objs) is not None


def ride_mammoth(s, mode=""):
    """JOIN the sea mammoth at this dock and cross (#515): "landed" ashore
    at the far side (the mammoth sets you there), "no mammoth" when none
    came within MAMMOTH_WAIT_SECONDS, "stuck" when the crossing never
    landed, "unknown" for an answer outside the table. The tall one
    serves Acenamacra (bescort's 'acen', and 'fang' from its pier), the
    massive one Ratha. "caravan" when it takes no Trader with a caravan
    out."""
    title = str(getattr(s.state, "room_title", "") or "")
    kind = "tall" if mode == "acen" or "Acenamacra" in title else "sea"
    call = f"[JOIN {kind.upper()} MAMMOTH"  # this mammoth's driver, not the other
    deadline = monotonic() + MAMMOTH_WAIT_SECONDS
    waiting = False  # said once, not every look (the operator, 2026-10-10)
    listing = True  # False after a JOIN the listing promised went unanswered
    while monotonic() < deadline:
        if not (listing and docked(s, kind)):
            if not waiting:
                s.echo(
                    "no mammoth at the dock — waiting for one "
                    f"(up to {MAMMOTH_WAIT_SECONDS // 60} minutes)"
                )
                waiting = True
            heard = read_story(
                s, MAMMOTH_LOOK_SECONDS, until=(call,), streams=MAMMOTH_STREAMS
            )
            if call not in heard and not (listing and docked(s, kind)):
                continue
        s.waitrt()
        s.put(f"join {kind} mammoth")
        outcome, _, answer = await_arrival(s, timeout=MAMMOTH_ANSWER_SECONDS)
        if outcome == "arrived":
            s.echo(f"aboard the {kind} mammoth — crossing")
            ridden = _crossed(
                s,
                MAMMOTH_WAIT_SECONDS,
                MAMMOTH_LANDS,
                "the mammoth never landed",
                streams=MAMMOTH_STREAMS,
            )
            if ridden != "landed":
                return ridden
            # The landing sets the rider ashore with a room frame of its
            # own, a moment behind its line: taken here, so the step's LOOK
            # reads its own frame and the next move its own — "go the
            # beach" read LOOK's [Shore Walk, Rocky Path] and the walk to
            # Chabalu called itself off course (2026-10-11).
            await_arrival(s, timeout=MAMMOTH_ANSWER_SECONDS)
            return "landed"
        if _heard(MAMMOTH_AWAY, answer):
            # Gone as the JOIN went out, or a listing not yet cleared: the
            # next one is boarded at its driver's call alone.
            listing = False
            continue
        if _heard(MAMMOTH_CARAVAN, answer):
            s.echo("the mammoth takes no Trader with a caravan out — going round")
            return "caravan"
        return _unread(s, f"JOIN {kind.upper()} MAMMOTH", answer)
    s.echo(f"no mammoth came in {MAMMOTH_WAIT_SECONDS // 60} minutes — stopping here")
    return "no mammoth"


def grass_northeast(s, done):
    """NORTHEAST through the grass until `done()`; False when a move
    failed or GRASS_STEPS passed without it."""
    for _ in range(GRASS_STEPS):
        if done():
            return True
        if not engaged_move(s, "northeast"):
            return False
    return done()


def in_grass(state):
    """True in a room of the Glaren Kweld grass, on the map or off it."""
    return normalize_title(str(getattr(state, "room_title", "") or "")) == GRASS_TITLE


def lost_in_grass(db, state):
    """True in a Glaren Kweld room the map has no uid for (#519)."""
    uid = getattr(state, "room_uid", None)
    return bool(uid) and in_grass(state) and db.room_by_uid(uid) is None


def ride_grass(s, mode=""):
    """Cross the Glaren Kweld grass bescort's way (#519): "up" climbs
    the slope and goes NORTHEAST until the room lists a rock (the step's
    LOOK checks it is 11412); "down" goes NORTHEAST until a slope (the
    step's CLIMB SLOPE lands on 11411). "landed", else "stuck"."""

    def objs(pattern):
        return lambda: bool(
            pattern.search(str(getattr(s.state, "room_objs", "") or ""))
        )

    if mode == "up" and not engaged_move(s, "climb slope"):
        s.echo("the climb down the slope failed — stopping here")
        return "stuck"
    if not grass_northeast(s, objs(GRASS_ROCK if mode == "up" else GRASS_SLOPE)):
        s.echo(
            f"no {'rock' if mode == 'up' else 'slope'} in {GRASS_STEPS} rooms "
            "of the grass — stopping here"
        )
        return "stuck"
    return "landed"


def skates_of(state):
    """(skates, footwear) the profile names for the ice road, lower-case;
    ("", "") without skates."""
    name = getattr(state, "name", None)
    if not name:
        return "", ""
    from client.game.profile import load_profile

    profile = load_profile(name)
    skates = str(profile.get("skates") or "").strip().lower()
    return skates, str(profile.get("footwear") or "").strip().lower() if skates else ""


# On skates the ice road needs none of its pauses: every move says "Your
# ice skates help you traverse the frozen terrain.", and bescort moves on
# at once — until a line says the pace is too fast, its own flags
# (bescort.lic): then the pauses come back for the rest of the road.
# Captured 2026-10-11 southbound, the twelve steps in four seconds with
# no warning: "You pull your steel-toed footwraps off your feet.", "You
# slide your ice skates on your feet and tightly tie the laces.", after
# the road "You untie your skates and slip them off of your feet." and
# "You slide some steel-toed footwraps on your feet and kick the ground
# to finish the fit."
SKATES_HELP = "ice skates help you"
SKATES_TOO_FAST = (
    "better slow down",
    "slip and fall sooner",
    "excessive speed causes you to lose your footing",
    "falling down you",
)


def skate_state(s):
    """The skates' state for this session, kept on the parser state as
    gated() keeps its edges: {"on": worn for the road, "slow": a too-fast
    line seen on it}."""
    state = getattr(s, "state", None)
    if state is None:
        return {}
    skating = getattr(state, "skating", None)
    if skating is None:
        skating = {"on": False, "slow": False}
        try:
            state.skating = skating
        except AttributeError:
            pass
    return skating


def put_on_skates(s):
    """Off with the profile's footwear and on with its skates, before the
    ice road's first step; nothing without skates in the profile."""
    skates, footwear = skates_of(getattr(s, "state", None))
    skating = skate_state(s)
    if not skates or skating.get("on"):
        return
    s.echo(f"the ice road: into the {skates}")
    commands = [f"remove my {footwear}", f"stow my {footwear}"] if footwear else []
    for command in commands + [f"get my {skates}", f"wear my {skates}"]:
        s.waitrt()
        s.put(command)
    skating.update(on=True, slow=False)


def take_off_skates(s):
    """The skates off and stowed, the footwear back on: after the road."""
    skating = skate_state(s)
    if not skating.get("on"):
        return
    skates, footwear = skates_of(getattr(s, "state", None))
    skating.update(on=False, slow=False)
    if not skates:
        return
    commands = [f"remove my {skates}", f"stow my {skates}"]
    if footwear:
        commands += [f"get my {footwear}", f"wear my {footwear}"]
    for command in commands:
        s.waitrt()
        s.put(command)


def skating_fast(s, wording):
    """True when this move was made on the skates at a pace the road
    allows: the skates' help line in its answer, no too-fast line yet."""
    skating = skate_state(s)
    text = str(wording or "").lower()
    if any(line in text for line in SKATES_TOO_FAST):
        skating["slow"] = True
    return bool(skating.get("on")) and not skating.get("slow") and SKATES_HELP in text


def ride_faldesu_swim(s, mode=""):
    """Swim the Faldesu at the Marsh, bescort's swim_faldesu: DIVE RIVER,
    then north while north is open, northwest while an east way is,
    northeast while north is again (south, southwest, southeast toward
    the Crossing); the step's CLIMB BRIDGE lands on the far bank.
    "landed", or "stuck" when a stroke goes nowhere."""
    ahead, drift, last = (
        ("north", "northwest", "northeast")
        if mode == "haven"
        else ("south", "southwest", "southeast")
    )
    if not engaged_move(s, "dive river"):
        s.echo("DIVE RIVER went nowhere — stopping here")
        return "stuck"
    for stroke, while_open in ((ahead, ahead), (drift, "east"), (last, ahead)):
        for _ in range(SWIM_STROKES):
            if while_open not in open_ways(s):
                break
            if not engaged_move(s, stroke):
                s.echo(f"a stroke {stroke} went nowhere in the Faldesu — stopping here")
                return "stuck"
    return "landed"


def ride_segoltha(s, mode=""):
    """Swim the Segoltha, bescort's segoltha: north from the wreck, south
    (or "west", from the north bank's west end) toward it. The current
    pins a swimmer against a bank with one or two ways out, and WEST
    frees them; otherwise the stroke goes the way of travel, and north,
    after sixteen strokes, EAST onto the north bank. "landed" on a bank,
    however it was reached (a stroke or the current's drag), "stuck" when
    the strokes run out."""
    heading = "north" if mode == "north" else "south"
    landings = (
        {SEGOLTHA_UIDS[15888], SEGOLTHA_UIDS[19457]}
        if heading == "north"
        else {SEGOLTHA_UIDS[19373]}
    )
    strokes = 0
    for _ in range(SWIM_STROKES * 2):
        ways = open_ways(s)
        here = getattr(s.state, "room_uid", None)
        if here in landings:
            # bescort checks only after its EAST: a swimmer the current
            # dragged onto 15888 (two ways out) was sent WEST, back in.
            return "landed"
        if len(ways) in (1, 2):
            engaged_move(s, "west")
            strokes -= 1
        elif heading == "north" and strokes == 16:
            engaged_move(s, "east")
        elif heading in ways:
            engaged_move(s, heading)
        elif not ways:
            if not engaged_move(s, heading):
                engaged_move(s, "west")
                strokes -= 1
        else:
            return "landed"  # a bank with its own ways out: bescort ends here
        strokes += 1
    s.echo(f"{SWIM_STROKES * 2} strokes without a bank in the Segoltha — stopping here")
    return "stuck"


STONE_WALL_SHUT = "could not find what you were referring to"
DOOR_ANSWER_SECONDS = 4


def open_stone_wall(s, opener=""):
    """Through Seord Kerwaith's stone wall (mapdb.STONE_WALL_EDGES): GO
    STONE WALL, and on "I could not find what you were referring to." —
    the wall shut — TURN the `opener` (the basin, or the torch from the
    tunnel), a second's pause, and GO again, as the map's own edge does.
    "landed" through it, "shut" said otherwise."""
    answer = ""
    for attempt in range(2):
        s.waitrt()
        s.put("go stone wall")
        outcome, _, answer = await_arrival(s, timeout=DOOR_ANSWER_SECONDS)
        if outcome == "arrived":
            return "landed"
        if attempt or STONE_WALL_SHUT not in answer.lower() or not opener:
            break
        s.waitrt()
        s.put(f"turn {opener}")
        s.sleep(1)
    first = (answer.strip().splitlines() or ["(silence)"])[0]
    s.echo(f"the stone wall did not open ({first!r}) — stopping here")
    return "shut"


def lang_barge_leave(s):
    """Off the Riverhaven–Langenfirth barge (#555): GO WHARF where the
    room shows Langenfirth's wharf, else GO PIER, as bescort's
    take_rh_lang_barge does; the map's edge runs both ways with no
    argument to tell them apart."""
    objs = str(getattr(s.state, "room_objs", "") or "").lower()
    return "go wharf" if "langenfirth wharf" in objs else "go pier"


# route -> (the ride, the step's own move off it)
RIDE_HANDLERS = {
    "stone_wall": (open_stone_wall, "look"),
    "faldesu_swim": (ride_faldesu_swim, "climb bridge"),
    "segoltha": (ride_segoltha, "look"),
    "hara_polo": (ride_grass, {"up": "look", "down": "climb slope"}),
    "faldesu": (ride_ferry, "go dock"),
    "ferry": (ride_ferry, "go dock"),
    "ferry1": (ride_ferry, "go dock"),  # Hibarnhvidar–Ain Ghazal (#555)
    "gondola": (ride_gondola, "out"),
    "haven_throne": (ride_barge, "go dock"),
    "lang_barge": (ride_barge, lang_barge_leave),  # 65 lirums (bescort)
    "mammoth": (ride_mammoth, "look"),
    # the leave by the ride's argument: the dock it lands at
    "jolas": (ride_jolas, {"harajaal": "go dock", "merkresh": "go end"}),
    "sandbarge": (ride_sandbarge, SANDBARGE_LEAVE),
    "hvaral_passport": (show_passport, ["go gate", "stow passport"]),
}
