"""How the walker traverses scripted map edges — these tests are the manual.

Simple embedded-Ruby edges (fput/move string literals, optional
waitrt?) translate into game-command sequences; the walker sends the
preliminaries with roundtime waits and gives the final command the
usual compass-sync and arrival check. Edges with real logic stay
unwalkable.
"""

from types import SimpleNamespace

import pytest

from client.game import arrival, rides, shortcuts, walker
from client.game.mapdb import (
    DOOR_SECONDS,
    MapDB,
    RIDE_SECONDS,
    ride_args,
    ride_of,
    split_move,
    translate_embedded,
    walkable,
)


def test_translate_embedded_handles_lich_styles():
    assert translate_embedded(";e fput 'go gate'") == ["go gate"]
    assert translate_embedded(";e fput 'say grek'; move 'go door'") == [
        "say grek",
        "go door",
    ]
    # waitrt? drops out — the walker waits roundtime around every command.
    assert translate_embedded(";e fput 'go poplar'; waitrt?; fput 'stand'") == [
        "go poplar",
        "stand",
    ]
    assert translate_embedded(";e move(\"climb heavy barricade\"); fput('look')") == [
        "climb heavy barricade",
        "look",
    ]


def test_translate_embedded_refuses_logic():
    for scripted in [
        ";e start_script('bescort', ['airship']);wait_while{running?('bescort')};",
        # A UserVars write is logic, bar Fang Cove's portal note (#289),
        # whose edges translate and stay behind their premium gate.
        ";e UserVars.citizenship = 'Zoluren';move 'go gate'",
        ";e fput 'pull lever' if Room.current.id == 5",
        ";e waitfor 'The ferry arrives'; move 'go ferry'",
        "north",  # not an embedded edge at all
    ]:
        assert translate_embedded(scripted) is None


def test_walkable_accepts_translatable_edges_only():
    assert walkable("north")
    assert walkable(";e fput 'say grek'; move 'go door'")
    assert not walkable(";e start_script('bescort', ['airship'])")
    assert not walkable(1234)


# The map's Faldesu crossing, verbatim (#205).
FALDESU_NORTH = (
    ";e start_script('bescort', ['faldesu', 'haven']);wait_while{running?('bescort')};"
)
FALDESU_SOUTH = (
    ";e start_script('bescort', ['faldesu', 'crossing']);"
    "wait_while{running?('bescort')};"
)


def test_a_bescort_route_the_walker_rides_is_walkable_and_named():
    assert ride_of(FALDESU_NORTH) == "faldesu"
    assert ride_of(FALDESU_SOUTH) == "faldesu"
    assert walkable(FALDESU_NORTH)
    assert ride_of(";e start_script('bescort', ['airship'])") is None
    assert ride_of("north") is None
    # The Marsh's edge names the route inside a branch with a swim as the
    # else and no dock to wait at: not the ferry (it once sent the walker
    # to wait at a bridge) but the swim, gated on Athletics (SWIMS).
    marsh = (
        ";e if Script.exists?('bescort') then start_script('bescort', "
        "['faldesu', 'haven']);wait_while{running?('bescort')}; else "
        "fput 'dive river';pause;waitrt?;fput 'swim n' end"
    )
    assert ride_of(marsh) == "faldesu_swim"
    assert walkable(marsh)
    assert not walkable(";e start_script('bescort', ['airship'])")


DOOR = MapDB(
    [
        {
            "id": 1,
            "uid": [101],
            "title": ["[Gate]"],
            "wayto": {"2": ";e fput 'say grek'; move 'go door'"},
        },
        {"id": 2, "uid": [102], "title": ["[Hall]"], "wayto": {"1": "out"}},
        {"id": 3, "uid": [999], "title": ["[Cellar]"], "wayto": {}},
    ]
)


class FakeHandle:
    """A Script-handle stand-in for one walk: compass frames appear
    after each movement command; state tracks the arrival uid."""

    def __init__(self, uids):
        self.calls = []
        self.echoes = []
        self.dead = False
        self._uids = list(uids)  # room uid after each compass-waited move
        self.state = SimpleNamespace(room_uid=None, room_title=None, compass=[])

    def put(self, command):
        self.calls.append(("put", command))

    def waitrt(self):
        self.calls.append(("waitrt",))

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None  # no stale compass frames queued
        if self._uids:
            self.state.room_uid = self._uids.pop(0)
            # streams=None is the arrival wait: (stream, text) pairs.
            return ("compass", "n s") if streams is None else "compass frame"
        return None

    def echo(self, text):
        self.echoes.append(text)

    def sleep(self, seconds):
        self.calls.append(("sleep", seconds))


TREE = MapDB(
    [
        {
            "id": 6153,
            "uid": [224005],
            "title": ["[Wilderness, Deep Forest]"],
            "wayto": {"5705": "climb felled tree"},
        },
        {
            "id": 5705,
            "uid": [224006],
            "title": ["[Wilderness, Deep Forest]"],
            "wayto": {},
        },
    ]
)

# The felled tree west of Crossing, captured 2026-09-11 (#157): a
# circle-1 Paladin (Athletics 7) with a handaxe in hand and plate on was
# turned back two ways, and sat down each time; everyone else in the
# log climbed it freely.
HINDER = "Your oak-hafted handaxe and plate vambraces make the climb more difficult.\n"
REFUSAL = (
    "You pick your way up the tree, but reach a point where your footing "
    "is questionable.  Reluctantly, you climb back down.\n"
)
VERTIGO = (
    "You make your way up the tree.  Partway up, you make the mistake of "
    "looking down.  Struck by vertigo, you cling to the tree for a few "
    "moments, then slowly climb back down.\n"
)


# Going down (captured 2026-09-12 on the Arthe Dale oak, a rank-10
# climber): both read as a stall until the walker learned them, and the
# stall's retreat burst went out in a tree house.
NO_PURCHASE = (
    "You attempt to climb down the tree, but you can't seem to find purchase.\n"
)
HARD_GOING = (
    "You start down the tree, but you find it hard going.  Rather than "
    "risking a fall, you make your way back up.\n"
)
DIZZY = (
    "Trying to judge the climb, you peer over the edge.  A wave of dizziness "
    "hits you, and you back away from the tree.\n"
)


class ClimbHandle(FakeHandle):
    """Each climb answers from a script: "refused" / "vertigo" deliver
    the captured lines and no compass frame; "ok" lands the climb."""

    ANSWERS = {
        "refused": REFUSAL,
        "vertigo": VERTIGO,
        "purchase": NO_PURCHASE,
        "hard_going": HARD_GOING,
        "dizzy": DIZZY,
    }
    SITTING = "You must be standing to do that.\n"
    # Captured 2026-09-19 in the Tower of Honor's chapel, kneeling after
    # PRAY CHADATRU (#220).
    KNEELING = "You can't do that while kneeling!\n"
    # A plain move sent sitting (captured 2026-10-02, #411).
    SEATED = "You can't do that while sitting!\n"
    # Reshalia Trade Road's mud (captured 2026-10-12, #528).
    SLIP = "You slip in the mud and fall flat on your back!\n"
    # STAND's answers (#411): each STAND takes the next of `stands`, "ok"
    # once the list is spent.
    STANDS = {
        "ok": "You stand back up.\n",
        "overburdened": (
            "You are overburdened and cannot manage to stand.\nRoundtime: 9 sec.\n"
        ),
        "unbalanced": "You are so unbalanced you cannot manage to stand.\n",
    }

    def __init__(self, uids, answers, stands=()):
        super().__init__(uids)
        self.answers = list(answers)
        self.stands = list(stands)
        self.pending = []

    def put(self, command):
        super().put(command)
        if command == "stand":
            kind = self.stands.pop(0) if self.stands else "ok"
            self.pending = [("", self.STANDS[kind])]
        elif command.startswith("climb"):
            answer = self.answers.pop(0)
            if answer == "ok":
                self.state.room_uid = self._uids.pop(0)
                self.pending = [("compass", "n")]
            elif answer == "sitting":
                self.pending = [("", self.SITTING)]  # no hindering line
            elif answer == "kneeling":
                self.pending = [("", self.KNEELING)]  # a plain move's refusal (#220)
            elif answer == "seated":
                self.pending = [("", self.SEATED)]
            elif answer == "slip":
                self.pending = [("", self.SLIP)]
            elif answer == "silent":  # thrown down by a wording not yet known
                self.pending = []
                self.status = SimpleNamespace(posture="prone")
            else:
                self.pending = [("", HINDER), ("", self.ANSWERS[answer])]

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        return self.pending.pop(0) if self.pending else None


def puts_of(handle):
    return [call[1] for call in handle.calls if call[0] == "put"]


# --- the Faldesu ferry (#205) --------------------------------------------
FERRY = MapDB(
    [
        {
            "id": 1385,
            "uid": [10385],
            "title": ["[North Road, Ferry]"],
            "wayto": {"470": FALDESU_NORTH, "1384": "south"},
        },
        {
            "id": 470,
            "uid": [10470],
            "title": ["[Riverhaven, Ferry Dock]"],
            "wayto": {"1385": FALDESU_SOUTH, "471": "east"},
        },
        {"id": 471, "uid": [10471], "title": ["[Riverhaven, Pier]"], "wayto": {}},
        {"id": 1384, "uid": [10384], "title": ["[North Road]"], "wayto": {}},
    ]
)


class FerryHandle(FakeHandle):
    """GO FERRY answers from a script with the captured wordings (#205):
    "away" (the ferry is out; the dock's story then brings one in, or
    not), "aboard" (the fee, then the ferry's room — a compass frame),
    "debt" (no lirums: the captain's grumble, the debt line, and aboard
    all the same) or "fare" (refused and left on the dock, captured at
    the Riverhaven dock on 2026-09-26 — WEALTH then reads the purse).
    The crossing's story docks the ferry (or not); GO DOCK lands with a
    compass frame like any move."""

    AWAY = "I could not find what you were referring to.\n"
    FEE = (
        "The Captain stops you and requests a transportation fee of 30 lirums "
        "as you board the craft.\n"
    )
    NO_LIRUMS = (
        '"Hey," he says, "You haven\'t got enough lirums to pay for your trip.  '
        'Come back when you can afford the fare."\n'
    )
    ON_DEBT = (
        "The Captain frowns.  \"But I see you're pretty young and don't have the "
        "sense to keep enough coins on ya fer emergencies, so I'll just add it "
        "to yer debt.\n[Your debt to the province of Therengia is being "
        "increased by 30 lirums.]\n"
    )
    ASSUMING = "[Assuming you mean the ferry His Daring Exploit.]\n"
    WEALTH = (
        "Wealth:\n  No Kronars.\n  1 bronze and 3 copper Lirums (13 copper "
        "Lirums).\n  No Dokoras.\nDebt:\n  No debt.\n"
    )
    ARRIVES = 'The ferry "Her Opulence" pulls up to the dock.\n'
    LANDS = (
        'The ferry "Her Opulence" reaches the dock and its crew ties the ferry off.\n'
    )

    def __init__(self, uids, answers, arrives=True, lands=True):
        super().__init__(uids)
        self.answers = list(answers)
        self.arrives = arrives
        self.lands = lands
        self.answer = None  # (stream, text) items for the arrival wait
        self.story = []  # story pieces for the dock's and the crossing's waits

    def put(self, command):
        super().put(command)
        if command == "go ferry":
            answer = self.answers.pop(0)
            if answer == "away":
                self.answer = [("", self.AWAY)]
                self.story = [self.ARRIVES] if self.arrives else []
            elif answer in ("aboard", "debt"):
                lines = [self.FEE]
                if answer == "debt":
                    lines += [self.NO_LIRUMS, self.ON_DEBT]
                self.answer = [("", line) for line in lines] + [("compass", "")]
                self.story = [self.LANDS] if self.lands else []
            else:
                self.answer = [
                    ("", self.ASSUMING),
                    ("", self.FEE),
                    ("", self.NO_LIRUMS),
                ]
                self.story = []
        elif command == "wealth":
            self.story = [self.WEALTH]
        elif command == "go dock":
            self.state.room_uid = self._uids.pop(0)
            self.answer = [("compass", "e")]
        else:
            self.answer = None  # a plain move: the base handle's compass

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if streams is None:
            if self.answer is None:
                return super().get(timeout, streams)
            return self.answer.pop(0) if self.answer else None
        return self.story.pop(0) if self.story else None


@pytest.fixture
def quick_ferry(monkeypatch):
    monkeypatch.setattr(rides, "FERRY_ANSWER_SECONDS", 0.05)
    monkeypatch.setattr(rides, "FERRY_WAIT_SECONDS", 0.15)
    monkeypatch.setattr(rides, "FERRY_POLL_SECONDS", 0.05)
    monkeypatch.setattr(rides, "WEALTH_SECONDS", 0.05)


ALFREN_SOUTH = (
    ";e if Script.exists?('bescort'); start_script('bescort', ['ferry', 'leth']); "
    "wait_while{ running?('bescort') }; else; echo 'ESCORT REQUIRED'; end"
)


def test_alfrens_ferry_is_a_ride_in_its_if_form():
    from client.game.mapdb import ride_args

    assert ride_of(ALFREN_SOUTH) == "ferry"
    assert ride_args(ALFREN_SOUTH) == "leth"
    assert walkable(ALFREN_SOUTH)


def test_the_ferry_edge_is_routed_at_its_own_cost():
    assert FERRY.graph[1385][470]["seconds"] == RIDE_SECONDS
    assert FERRY.path(1385, [471]) == [(470, FALDESU_NORTH), (471, "east")]


def test_walk_waits_for_the_ferry_boards_crosses_and_steps_off(quick_ferry):
    handle = FerryHandle(uids=[10470, 10471], answers=["away", "aboard"])
    handle.state.room_uid = 10385
    assert walker.walk(handle, FERRY, [471], describe="the pier") is True
    assert puts_of(handle) == ["go ferry", "go ferry", "go dock", "east"]
    assert any("no ferry at the dock" in echo for echo in handle.echoes)
    assert any("aboard the ferry — fare 30 lirums" in echo for echo in handle.echoes)


def test_a_fare_put_on_the_debt_still_boards(quick_ferry):
    # The first ride (2026-09-18): the walker stopped on "afford the
    # fare" while the character stood on the deck.
    handle = FerryHandle(uids=[10470], answers=["debt"])
    handle.state.room_uid = 10385
    assert walker.walk(handle, FERRY, [470]) is True
    assert puts_of(handle) == ["go ferry", "go dock"]
    assert any("on your Therengian debt" in echo for echo in handle.echoes)


def test_a_refusal_that_leaves_you_on_the_dock_stops_the_walk(quick_ferry):
    handle = FerryHandle(uids=[10470], answers=["fare"])
    handle.state.room_uid = 10385
    assert walker.walk(handle, FERRY, [470]) is False
    assert puts_of(handle) == ["go ferry", "wealth"]
    # The refusal and the fare against the purse — not the "[Assuming
    # you mean the ferry ...]" note ahead of them (#337).
    [refused] = [echo for echo in handle.echoes if "refused the fare" in echo]
    assert "of 30 lirums, you carry 1 bronze and 3 copper Lirums" in refused
    assert "afford the fare" in refused and "Assuming" not in refused


def test_a_refused_fare_is_fetched_from_the_bank_and_the_walk_goes_on(quick_ferry):
    # 2026-10-04 (#455): the hunt had banked every coin, the captain
    # refused the fare, and the hunt stopped at the dock. Now ;bank
    # keep=200 fetches it and the way is planned again, once a walk; the
    # coin the captain named rides along (#507: a bare keep= changed the
    # Faldesu's lirums straight back to kronars, 2026-10-09).
    class Banking(FerryHandle):
        started = []

        def run(self, name, args=()):
            self.started.append((name, list(args)))
            return True

        def is_running(self, name):
            return False

    handle = Banking(uids=[10470, 10471], answers=["fare", "aboard"])
    handle.state.room_uid = 10385
    assert walker.walk(handle, FERRY, [471], describe="the pier") is True
    assert handle.started == [("bank", ["keep=200", "lirums=200"])]
    assert puts_of(handle) == ["go ferry", "wealth", "go ferry", "go dock", "east"]
    assert any("fetching the fare" in echo for echo in handle.echoes)
    # A second refusal on the same walk stops it, said.
    again = Banking(uids=[10470], answers=["fare", "fare"])
    again.started = []
    again.state.room_uid = 10385
    assert walker.walk(again, FERRY, [470]) is False
    assert again.started == [("bank", ["keep=200", "lirums=200"])]


def test_a_ferry_that_never_comes_stops_the_walk(quick_ferry):
    handle = FerryHandle(uids=[10470], answers=["away"] * 20, arrives=False)
    handle.state.room_uid = 10385
    assert walker.walk(handle, FERRY, [470]) is False
    assert "go dock" not in puts_of(handle)
    assert any("no ferry came" in echo for echo in handle.echoes)


def test_a_ferry_that_is_out_is_tried_again_every_poll(quick_ferry):
    handle = FerryHandle(
        uids=[10470], answers=["away", "away", "aboard"], arrives=False
    )
    handle.state.room_uid = 10385
    assert walker.walk(handle, FERRY, [470]) is True
    assert puts_of(handle)[:4] == ["go ferry", "go ferry", "go ferry", "go dock"]


def test_a_crossing_that_never_docks_stops_the_walk(quick_ferry):
    handle = FerryHandle(uids=[10470], answers=["aboard"], lands=False)
    handle.state.room_uid = 10385
    assert walker.walk(handle, FERRY, [470]) is False
    assert "go dock" not in puts_of(handle)
    assert any("never docked" in echo for echo in handle.echoes)


def test_a_climb_turned_back_is_retried_standing_and_unburdened():
    handle = ClimbHandle(uids=[224006], answers=["refused", "ok"])
    handle.state.room_uid = 224005
    assert walker.walk(handle, TREE, [5705], describe="Knife Clan") is True
    # STAND unconditionally: the refusal sits you down, and the posture
    # indicator lands after the text the walker reacts to (captured —
    # both STOWs answered "You must stand first." when STAND was gated
    # on the indicator). The refusal's roundtime is waited out first.
    assert puts_of(handle) == [
        "climb felled tree",
        "stand",
        "stow my handaxe",
        "stow my vambraces",
        "climb felled tree",
    ]
    first_climb = handle.calls.index(("put", "climb felled tree"))
    assert handle.calls[first_climb + 1] == ("waitrt",)
    assert any("stood up, stowed handaxe, vambraces" in echo for echo in handle.echoes)
    assert any("get what you need back out" in echo for echo in handle.echoes)


def test_a_climb_refused_for_sitting_stands_and_retries_without_a_burst():
    # "You must be standing to do that." (captured 2026-09-11, the climb
    # sent while the previous refusal had sat the character down).
    handle = ClimbHandle(uids=[224006], answers=["sitting", "ok"])
    handle.state.room_uid = 224005
    assert walker.walk(handle, TREE, [5705]) is True
    assert puts_of(handle) == ["climb felled tree", "stand", "climb felled tree"]


def test_a_move_refused_for_kneeling_stands_and_retries_once():
    # #220: a ;go2 sent kneeling after a prayer was answered "You can't do
    # that while kneeling!" and went nowhere. STAND, one retry — not the
    # engaged-stall burst, which cannot help a kneeling character.
    handle = ClimbHandle(uids=[224006], answers=["kneeling", "ok"])
    handle.state.room_uid = 224005
    assert walker.walk(handle, TREE, [5705]) is True
    assert puts_of(handle) == ["climb felled tree", "stand", "climb felled tree"]
    assert any("stood up first" in echo for echo in handle.echoes)
    # Still refused after the STAND: the walk stops with the reason.
    stuck = ClimbHandle(uids=[224006], answers=["kneeling", "kneeling"])
    stuck.state.room_uid = 224005
    assert walker.walk(stuck, TREE, [5705]) is False
    assert puts_of(stuck) == ["climb felled tree", "stand", "climb felled tree"]
    assert any("still cannot move" in echo for echo in stuck.echoes)
    assert not any("retreat" in put for put in puts_of(stuck))


def test_a_move_that_throws_you_down_stands_and_retries():
    # #528: Reshalia Trade Road's mud, 2026-10-12 — the slip read as a
    # stall, the RETREAT burst drew "You must stand first." and the step
    # was closed as turned back.
    handle = ClimbHandle(uids=[224006], answers=["slip", "ok"])
    handle.state.room_uid = 224005
    assert walker.walk(handle, TREE, [5705]) is True
    assert puts_of(handle) == ["climb felled tree", "stand", "climb felled tree"]
    assert any("You slip in the mud" in echo for echo in handle.echoes)
    # Down by a wording not known yet: the parser's posture says so.
    silent = ClimbHandle(uids=[224006], answers=["silent", "ok"])
    silent.state.room_uid = 224005
    assert walker.walk(silent, TREE, [5705]) is True
    assert puts_of(silent) == ["climb felled tree", "stand", "climb felled tree"]


def test_a_walk_stands_first_when_the_parser_says_you_are_not_standing():
    # The posture the state already knows (client/game/status.py) spares
    # the refused first step altogether.
    handle = ClimbHandle(uids=[224006], answers=["ok"])
    handle.state.room_uid = 224005
    handle.status = SimpleNamespace(posture="kneeling")
    assert walker.walk(handle, TREE, [5705]) is True
    assert puts_of(handle) == ["stand", "climb felled tree"]
    assert any("stood up first (you were kneeling)" in echo for echo in handle.echoes)
    standing = ClimbHandle(uids=[224006], answers=["ok"])
    standing.state.room_uid = 224005
    standing.status = SimpleNamespace(posture="standing")
    assert walker.walk(standing, TREE, [5705]) is True
    assert puts_of(standing) == ["climb felled tree"]


def test_an_overburdened_stand_ends_the_walk_with_the_reason():
    # #411 (2026-10-02, the ;train boxes task): the move answered "You
    # can't do that while sitting!", the STAND "You are overburdened and
    # cannot manage to stand.", and the walker said "stood up first",
    # sent the step again and gave up with "still cannot move".
    handle = ClimbHandle(uids=[224006], answers=["seated"], stands=["overburdened"])
    handle.state.room_uid = 224005
    assert walker.walk(handle, TREE, [5705]) is False
    assert puts_of(handle) == ["climb felled tree", "stand"]  # no second step
    assert any(
        "cannot stand ('You are overburdened and cannot manage to stand.') — "
        "bank or stow the load first; stopping here" in echo
        for echo in handle.echoes
    )
    assert not any("stood up first" in echo for echo in handle.echoes)


def test_the_stand_before_the_walk_is_read_too():
    handle = ClimbHandle(uids=[224006], answers=["ok"], stands=["overburdened"])
    handle.state.room_uid = 224005
    handle.status = SimpleNamespace(posture="sitting")
    assert walker.walk(handle, TREE, [5705]) is False
    assert puts_of(handle) == ["stand"]
    assert any(
        "cannot stand to walk ('You are overburdened and cannot manage to stand.')"
        " — bank or stow the load first" in echo
        for echo in handle.echoes
    )


def test_an_unbalanced_stand_waits_and_stands_once_more():
    # "You are so unbalanced you cannot manage to stand." (five captures):
    # balance comes back in seconds, so one retry after a short wait.
    handle = ClimbHandle(uids=[224006], answers=["ok"], stands=["unbalanced", "ok"])
    handle.state.room_uid = 224005
    handle.status = SimpleNamespace(posture="sitting")
    assert walker.walk(handle, TREE, [5705]) is True
    assert puts_of(handle) == ["stand", "stand", "climb felled tree"]
    assert ("sleep", arrival.BALANCE_WAIT) in handle.calls
    assert any("stood up first (you were sitting)" in echo for echo in handle.echoes)


def test_vertigo_is_a_refusal_too():
    # The second wording (captured on the retry itself): "Struck by
    # vertigo ... then slowly climb back down."
    handle = ClimbHandle(uids=[224006], answers=["vertigo", "ok"])
    handle.state.room_uid = 224005
    assert walker.walk(handle, TREE, [5705]) is True
    assert puts_of(handle).count("climb felled tree") == 2
    assert "retreat" not in puts_of(handle)


def test_a_climb_turned_back_twice_stops_with_what_would_help():
    handle = ClimbHandle(uids=[], answers=["refused", "vertigo"])
    handle.state.room_uid = 224005
    assert walker.walk(handle, TREE, [5705], describe="Knife Clan") is False
    puts = puts_of(handle)
    assert puts.count("climb felled tree") == 2
    assert "retreat" not in puts  # not an engagement: no burst
    advice = next(echo for echo in handle.echoes if "beyond your Athletics" in echo)
    assert "handaxe, vambraces" in advice and ";athletics" in advice


def test_a_descent_turned_back_is_a_refusal_not_a_stall():
    # 2026-09-12: "can't seem to find purchase" and "make your way back
    # up" were unknown, so the walker waited out the arrival timeout,
    # declared a stall and sent retreat twice from a tree house.
    for first in ("purchase", "hard_going", "dizzy"):
        handle = ClimbHandle(uids=[224006], answers=[first, "ok"])
        handle.state.room_uid = 224005
        assert walker.walk(handle, TREE, [5705]) is True
        assert puts_of(handle).count("climb felled tree") == 2
        assert "retreat" not in puts_of(handle)


class Lines:
    """The arrival wait's (stream, text) pairs, one per get."""

    def __init__(self, items):
        self.items = list(items)

    def get(self, timeout=None, streams=None):
        return self.items.pop(0) if self.items else None


def test_the_segoltha_banks_refusals_are_climbs_turned_back():
    # Haven's End, 2026-10-15 (#564): both waited out the arrival
    # timeout, and every ;go2 climbed the bank again.
    for line in (
        "You approach the bank, but the steepness is intimidating.\n",
        "You start up the bank, but slip after a few feet and fall to the "
        "ground!  You are unharmed but feel foolish.\n",
    ):
        outcome, _, _ = arrival.await_arrival(Lines([("", line)]))
        assert outcome == "refused"


def test_a_refusal_wording_in_the_new_rooms_description_is_an_arrival():
    # Derelict Road, Darkling Wood (2026-10-16, #564): "find purchase" in
    # the description read as a turned-back climb, the move went twice
    # and a wrong edge was written to the local map.
    handle = Lines(
        [
            ("", "You run southwest.\n"),
            ("", "[Derelict Road, Darkling Wood]\n"),
            (
                "",
                "As travelers pass along the road, pine needles and scree skitter "
                "down the incline with the soft sound of rain until they find "
                "purchase in a clump of moss or fall away through a crevice.\n",
            ),
            ("", "Obvious paths: northeast, southwest.\n"),
            ("compass", "ne sw"),
        ]
    )
    outcome, hindering, _ = arrival.await_arrival(handle)
    assert outcome == "arrived" and hindering == []


def test_hindering_nouns_are_the_last_word_of_each_item():
    assert arrival.hindering_nouns(HINDER) == ["handaxe", "vambraces"]
    assert arrival.hindering_nouns(
        "Your heavy backpack makes the climb more difficult."
    ) == ["backpack"]
    assert arrival.hindering_nouns("You climb the tree.") == []


def test_walk_expands_a_scripted_edge_and_verifies_arrival():
    handle = FakeHandle(uids=[102])
    handle.state.room_uid = 101  # starting at the gate
    assert walker.walk(handle, DOOR, [2], describe="the hall") is True
    assert handle.calls == [
        ("waitrt",),  # step preamble
        ("put", "say grek"),  # preliminary, with its own roundtime wait
        ("waitrt",),
        ("put", "go door"),  # the final command gets the compass sync
        ("waitrt",),  # arrival settle
    ]


# The map's poplar over the Northwall Trail's river (rooms 1613 and 4):
# the crossing leaves you lying, and the edge ends in a STAND.
POPLAR = MapDB(
    [
        {
            "id": 1613,
            "uid": [205053],
            "title": ["[[Northwall Trail, Deadfall]]"],
            "wayto": {"4": ";e fput 'go poplar'; waitrt?; fput 'stand'"},
        },
        {
            "id": 4,
            "uid": [205054],
            "title": ["[[Northwall Trail, Riverbank]]"],
            "wayto": {"1615": "north"},
        },
        {
            "id": 1615,
            "uid": [205055],
            "title": ["[[Northwall Trail, River's Edge]]"],
            "wayto": {},
        },
    ]
)


def test_split_move_keeps_a_trailing_stand_or_look_for_after_the_move():
    assert split_move(["go poplar", "stand"]) == ([], "go poplar", ["stand"])
    assert split_move(["climb heavy barricade", "look"]) == (
        [],
        "climb heavy barricade",
        ["look"],
    )
    assert split_move(
        [
            "unlock iron arch",
            "open iron arch",
            "go iron arch",
            "close door",
            "lock door",
        ]
    ) == (
        ["unlock iron arch", "open iron arch"],
        "go iron arch",
        ["close door", "lock door"],
    )
    assert split_move(["say grek", "go door"]) == (["say grek"], "go door", [])
    assert split_move(["stand"]) == ([], "stand", [])


def test_an_edge_ending_in_stand_waits_on_the_move_and_stands_after():
    # 2026-09-27: STAND was taken for the move, waited for a room it
    # never brings, and ;athletics stopped at the poplar ("stalled at
    # step 5 ('stand')") after a retreat burst.
    class StandStaysHandle(FakeHandle):
        """STAND moves nobody: no compass frame follows it."""

        def get(self, timeout=None, streams=("",)):
            if timeout != 0 and puts_of(self)[-1] == "stand":
                return None
            return super().get(timeout, streams)

    handle = StandStaysHandle(uids=[205054, 205055])
    handle.state.room_uid = 205053
    assert walker.walk(handle, POPLAR, [1615]) is True
    assert puts_of(handle) == ["go poplar", "stand", "north"]
    assert not any("stalled" in echo for echo in handle.echoes)


def test_walk_stops_when_the_scripted_edge_lands_off_course():
    handle = FakeHandle(uids=[999])  # the cellar, not the hall
    handle.state.room_uid = 101
    assert walker.walk(handle, DOOR, [2], describe="the hall") is False
    assert any("off course" in echo for echo in handle.echoes)


class StallOnceHandle(FakeHandle):
    """The first compass wait stalls (an engaged hostile refuses the
    move); the burst retry's wait succeeds."""

    def __init__(self, uids, hostiles=None):
        super().__init__(uids)
        self.state.hostiles = {"78646435": True} if hostiles is None else hostiles
        self._stalled = False

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if not self._stalled:
            self._stalled = True
            return None  # the refused step: no compass frame arrives
        return super().get(timeout=timeout, streams=streams)


def test_walk_bursts_through_an_engagement(monkeypatch):
    # A hostile refuses the step ("You are engaged to a cave bear at
    # melee range!", captured 2026-08-22): retreat twice to missile
    # range — where movement is legal again — and retry the step.
    handle = StallOnceHandle(uids=[102])
    handle.state.room_uid = 101
    handle.state.room_title = "[Gate]"
    db = MapDB(
        [
            {"id": 1, "uid": [101], "title": ["[Gate]"], "wayto": {"2": "go door"}},
            {"id": 2, "uid": [102], "title": ["[Hall]"], "wayto": {}},
        ]
    )
    assert walker.walk(handle, db, [2], describe="the hall") is True
    puts = [call[1] for call in handle.calls if call[0] == "put"]
    assert puts == ["go door", "retreat", "retreat", "go door"]


def test_walk_bursts_even_when_hostile_state_is_empty():
    # The #88 capture: engaged at melee while state.hostiles sat empty
    # (the #85 wipe) — the old hostile-gated burst never fired and the
    # walker exited, leaving the character parked in the fight. The
    # burst is unconditional now; a retreat unengaged is harmless.
    handle = StallOnceHandle(uids=[102], hostiles={})
    handle.state.room_uid = 101
    handle.state.room_title = "[Gate]"
    db = MapDB(
        [
            {"id": 1, "uid": [101], "title": ["[Gate]"], "wayto": {"2": "go door"}},
            {"id": 2, "uid": [102], "title": ["[Hall]"], "wayto": {}},
        ]
    )
    assert walker.walk(handle, db, [2], describe="the hall") is True
    puts = [call[1] for call in handle.calls if call[0] == "put"]
    assert puts == ["go door", "retreat", "retreat", "go door"]


def test_walk_retries_without_a_burst_where_the_only_exit_is_out():
    # The bank lobby (#171, captured 2026-09-12): a stall on the way
    # into the teller room sent retreat twice — "You are already as far
    # away as you can get!" — and stopped in the lobby. Where the
    # compass shows "out" alone nothing engages, so the step is retried
    # on its own.
    handle = StallOnceHandle(uids=[102], hostiles={})
    handle.state.room_uid = 101
    handle.state.room_title = "[Lobby]"
    handle.state.compass = ["out"]
    db = MapDB(
        [
            {"id": 1, "uid": [101], "title": ["[Lobby]"], "wayto": {"2": "go window"}},
            {"id": 2, "uid": [102], "title": ["[Teller]"], "wayto": {}},
        ]
    )
    assert walker.walk(handle, db, [2], describe="the teller") is True
    puts = [call[1] for call in handle.calls if call[0] == "put"]
    assert puts == ["go window", "go window"]


def test_a_move_refused_engaged_is_a_stall_at_once():
    # Crannach, 2026-10-13: the walker waited out its fifteen seconds
    # among three gremlins before the RETREAT burst.
    class Lines:
        def __init__(self, items):
            self.items, self.gets = list(items), 0

        def get(self, timeout=None, streams=None):
            self.gets += 1
            return self.items.pop(0) if self.items else None

    for line in (
        "You are engaged to a yellow-bristled gremlin at melee range!\n",
        "You can't do that while engaged!\n",
    ):
        handle = Lines([("", line), ("", "A gremlin gestures rudely at you.\n")])
        outcome, _, wording = arrival.await_arrival(handle)
        assert outcome == "stalled" and wording == line
        assert handle.gets == 1  # nothing more waited for


def test_walk_bursts_once_then_stops_on_a_persistent_stall():
    # A stall the burst cannot fix (bad edge, closed door): one retry,
    # then the old stop-and-report behavior — never a retreat loop.
    handle = FakeHandle(uids=[])
    handle.state.room_uid = 101
    db = MapDB(
        [
            {"id": 1, "uid": [101], "title": ["[Gate]"], "wayto": {"2": "go door"}},
            {"id": 2, "uid": [102], "title": ["[Hall]"], "wayto": {}},
        ]
    )
    assert walker.walk(handle, db, [2], describe="the hall") is False
    puts = [call[1] for call in handle.calls if call[0] == "put"]
    assert puts == ["go door", "retreat", "retreat", "go door"]
    assert any("stalled" in echo for echo in handle.echoes)


# Fang Cove's lane and the Advanced Anatomy tent off it, from the
# community map (2026-10-04, #466): the game reports the lane's uid
# 9792004 inside the tent, whose rooms carry none.
FANG_COVE = MapDB(
    [
        {
            "id": 8308,
            "uid": [9792003],
            "title": ["[[Fang Cove, Fate's Fortune Lane]]"],
            "wayto": {"8311": "east"},
        },
        {
            "id": 8311,
            "uid": [9792004],
            "title": ["[[Fang Cove, Fate's Fortune Lane]]"],
            "wayto": {"8308": "west", "9095": "go second canvas tent"},
        },
        {
            "id": 9095,
            "title": ["[[Advanced Anatomy, Atrium]]"],
            "wayto": {"8311": "go exit flap", "9094": "east"},
        },
        {
            "id": 9094,
            "title": ["[[Advanced Anatomy, Addendum]]"],
            "wayto": {"9095": "west"},
        },
    ]
)


def test_twins_of_one_title_and_exits_are_told_apart_by_the_description():
    # 361 title-and-exits twins on the map have a room with no uid
    # (2026-10-13): the game's description breaks the tie.
    twins = MapDB(
        [
            {
                "id": 1,
                "title": ["[[Muddy Road]]"],
                "description": ["A rut runs north.", "Night hides the rut."],
                "wayto": {"3": "north"},
            },
            {
                "id": 2,
                "title": ["[[Muddy Road]]"],
                "description": ["A fallen log blocks the ditch."],
                "wayto": {"3": "north"},
            },
            {"id": 3, "title": ["[[Crossroads]]"], "wayto": {}},
        ]
    )
    state = SimpleNamespace(room_uid=None, compass=["n"], room_title="[Muddy Road]")
    state.room_desc = "A fallen log blocks the ditch.  A rat scurries past."
    assert walker.locate(twins, state) == 2  # the game's opens with the map's
    state.room_desc = "Night hides the rut."
    assert walker.locate(twins, state) == 1  # the night version
    state.room_desc = ""
    assert walker.locate(twins, state) == 1  # nothing to go by: the first


def test_inside_a_tent_the_title_places_the_character_not_the_lanes_uid():
    state = SimpleNamespace(room_uid=9792004, compass=["e"])
    state.room_title = "[Advanced Anatomy, Atrium]"
    assert walker.locate(FANG_COVE, state) == 9095
    state.room_title = "[Advanced Anatomy, Addendum]"
    assert walker.locate(FANG_COVE, state) == 9094
    state.room_title = "[Fang Cove, Fate's Fortune Lane]"
    assert walker.locate(FANG_COVE, state) == 8311  # the uid's own room
    # A title the map has nowhere near: the uid stands.
    state.room_title = "[Fang Cove, Somewhere New]"
    assert walker.locate(FANG_COVE, state) == 8311


def test_a_walk_into_the_tent_and_out_again_arrives():
    class Tent(FakeHandle):
        """Each move lands a (uid, title) pair."""

        def get(self, timeout=None, streams=("",)):
            if timeout == 0 or not self._uids:
                return None
            self.state.room_uid, self.state.room_title = self._uids.pop(0)
            return ("compass", "e") if streams is None else "compass frame"

    lane = (9792004, "[Fang Cove, Fate's Fortune Lane]")
    atrium = (9792004, "[Advanced Anatomy, Atrium]")
    addendum = (9792004, "[Advanced Anatomy, Addendum]")
    handle = Tent([atrium, addendum])
    handle.state.room_uid, handle.state.room_title = lane
    assert walker.walk(handle, FANG_COVE, [9094], describe="the Addendum") is True
    puts = [call[1] for call in handle.calls if call[0] == "put"]
    assert puts == ["go second canvas tent", "east"]
    handle = Tent([atrium, lane, (9792003, "[Fang Cove, Fate's Fortune Lane]")])
    handle.state.room_uid, handle.state.room_title = addendum
    assert walker.walk(handle, FANG_COVE, [8308], describe="the portal") is True
    puts = [call[1] for call in handle.calls if call[0] == "put"]
    assert puts == ["west", "go exit flap", "west"]


PORTAL_GATE = (
    ";e unless (Account.subscription == 'PREMIUM' || UserVars.premium || "
    "['DRF', 'DRX'].include?(XMLData.game)) then nil else 10 end"
)
STRAND = MapDB(
    [
        {
            "id": 932,
            "uid": [9320],
            "title": ["[The Strand, Sandy Path]"],
            "wayto": {
                "8308": ";e UserVars.premiumPortal = 'Crossing';"
                "move 'go meeting portal'"
            },
            "timeto": {"8308": PORTAL_GATE},
        },
        {
            "id": 8308,
            "uid": [9792003],
            "title": ["[Fang Cove, Fate's Fortune Lane]"],
            "wayto": {},
        },
    ]
)


def test_a_premium_profile_walks_through_the_meeting_portal(monkeypatch):
    # Cecil, 2026-10-04 (#467): "The usher nods at you and waves you
    # through the portal." — the profile's premium opens the way in.
    from client.game import profile

    monkeypatch.setattr(profile, "load_profile", lambda name: {"premium": True})
    handle = FakeHandle([9792003])
    handle.state.room_uid, handle.state.name = 9320, "Lanival"
    assert walker.walk(handle, STRAND, [8308], describe="Fang Cove") is True
    puts = [call[1] for call in handle.calls if call[0] == "put"]
    assert puts == ["go meeting portal"]
    # Without it the walk says what the way needs.
    monkeypatch.setattr(profile, "load_profile", lambda name: {"premium": False})
    handle = FakeHandle([9792003])
    handle.state.room_uid, handle.state.name = 9320, "Lanival"
    assert walker.walk(handle, STRAND, [8308], describe="Fang Cove") is False
    assert any("Premium" in echo for echo in handle.echoes)


def test_walk_refuses_a_dead_character():
    # The cougar lesson (#91): ;go2 bank on a corpse announced a
    # 47-step walk. Dead means no travel — deathwatch owns death.
    handle = FakeHandle([])
    handle.dead = True
    db = MapDB([{"id": 1, "uid": [11], "title": ["[A]"], "wayto": {}}])
    assert walker.walk(handle, db, [1], describe="the bank") is False
    assert handle.calls == []  # not one command left the corpse
    assert any("DEAD" in echo for echo in handle.echoes)


def test_walk_halts_when_death_arrives_mid_route():
    db = MapDB(
        [
            {"id": 1, "uid": [11], "title": ["[A]"], "wayto": {"2": "north"}},
            {"id": 2, "uid": [12], "title": ["[B]"], "wayto": {"3": "north"}},
            {"id": 3, "uid": [13], "title": ["[C]"], "wayto": {}},
        ]
    )

    class DiesOnArrival(FakeHandle):
        def get(self, timeout=None, streams=("",)):
            frame = super().get(timeout, streams)
            if timeout != 0 and frame:
                self.dead = True  # killed stepping into the first room
            return frame

    handle = DiesOnArrival([12])
    handle.state.room_uid = 11
    assert walker.walk(handle, db, [3], describe="the far room") is False
    assert handle.calls.count(("put", "north")) == 1  # step two never sent
    assert any("died en route" in echo for echo in handle.echoes)


def test_avoided_rooms_resolve_like_go2_targets():
    db = MapDB(
        [
            {"id": 7, "title": ["[Cougar Cliffs]"], "tags": ["cougars"], "wayto": {}},
            {
                "id": 8,
                "title": ["[Vineyard]"],
                "tags": ["cougars_vineyard"],
                "wayto": {},
            },
            {"id": 9, "title": ["[Safe Road]"], "wayto": {}},
        ]
    )
    assert walker.avoided_rooms(db, ["cougars", "9"]) == {7, 9}
    assert walker.avoided_rooms(db, None) == set()
    # An entry matching nothing (a tag this map lacks) is just empty.
    assert walker.avoided_rooms(db, ["rock_guardians"]) == set()


def test_ratha_bazaar_is_avoided_whatever_the_settings_say():
    # #517: the Bazaar is a maze whose ways shift ("You can't go there."
    # seven times in four seconds), so every walk detours round it.
    db = MapDB(
        [
            {"id": 4718, "title": ["[[Ratha, Bazaar]]"], "wayto": {}},
            {"id": 4752, "title": ["[[Ratha Bazaar, Grand Pavilion]]"], "wayto": {}},
            {"id": 9, "title": ["[Safe Road]"], "wayto": {}},
        ]
    )
    assert walker.avoided_rooms(db, None) == {4718}
    assert walker.avoided_rooms(db, ["9"]) == {4718, 9}


def test_walk_announces_a_route_forced_through_avoided_rooms():
    # No clean detour exists here, so the walk proceeds — announced
    # before the first step, never silently.
    chain = MapDB(
        [
            {"id": 1, "uid": [201], "title": ["[Road]"], "wayto": {"2": "north"}},
            {
                "id": 2,
                "uid": [202],
                "title": ["[Cougar Cliffs]"],
                "tags": ["cougars"],
                "wayto": {"3": "north"},
            },
            {"id": 3, "uid": [203], "title": ["[Overlook]"], "wayto": {}},
        ]
    )
    handle = FakeHandle(uids=[202, 203])
    handle.state.room_uid = 201
    assert walker.walk(handle, chain, [3], avoid={2}) is True
    warning = next(echo for echo in handle.echoes if "no clean detour" in echo)
    assert "1 avoided room(s)" in warning and "[Cougar Cliffs]" in warning


def test_walk_accepts_arrival_in_a_twin_of_the_planned_room():
    # Captured 2026-09-04 (#137): the plan said 670, the game stamped
    # the uid the map files under its twin 13100 — same room. Only the
    # uid-less twin is linked here, so the plan cannot dodge it.
    db = MapDB(
        [
            {
                "id": 684,
                "uid": [200008],
                "title": ["[[Middens, Alerin Slade]]"],
                "wayto": {"670": "south"},
            },
            {
                "id": 670,
                "title": ["[[Middens, Gravel Way]]"],
                "wayto": {"669": "east", "684": "north"},
            },
            {
                "id": 13100,
                "uid": [200009],
                "title": ["[[Middens, Gravel Way]]"],
                "wayto": {"669": "east", "684": "north"},
            },
            {
                "id": 669,
                "uid": [200010],
                "title": ["[[Middens, Bumboat Row]]"],
                "wayto": {},
            },
        ]
    )
    handle = FakeHandle(uids=[200009, 200010])
    handle.state.room_uid = 200008
    assert walker.walk(handle, db, [669], describe="Bumboat Row") is True
    assert not any("off course" in echo for echo in handle.echoes)
    assert [c for c in handle.calls if c[0] == "put"] == [
        ("put", "south"),
        ("put", "east"),
    ]


def test_every_climb_the_walker_sends_is_logged(tmp_path, monkeypatch):
    # #159: a refused climb, its retry that went up — two rows in the
    # climbs table, with the refusal's kind and the wording, no INFO asked.
    from client.game import climblog

    path = tmp_path / "history.db"
    monkeypatch.setenv("REVENANT_HISTORY_DB", str(path))
    handle = ClimbHandle(uids=[224006], answers=["refused", "ok"])
    handle.state.room_uid = 224005
    handle.state.name = "Lanival"
    handle.state.experience = {"Athletics": {"rank": 7, "percent": 0, "mindstate": 2}}
    assert walker.walk(handle, TREE, [5705]) is True
    rows = climblog.rows(climblog.open_history(path))
    assert [row["outcome"] for row in rows] == ["footing", "up"]
    assert "footing is questionable" in rows[0]["wording"]
    assert rows[0]["hindering"].startswith("Your oak-hafted handaxe")
    assert rows[0]["athletics_rank"] == 7 and rows[0]["obstacle"] == "climb felled tree"
    assert not any(call == ("put", "info") for call in handle.calls)


# --- a way closed to the character (#209) ----------------------------------
GATED = MapDB(
    [
        {
            "id": 818,
            "uid": [10818],
            "title": ["[The Crossing, Northeast Customs]"],
            "wayto": {"15122": "go trail", "817": "west"},
        },
        {
            "id": 15122,
            "uid": [15122],
            "title": ["[Paladins' Guild, Holy Warrior's Promenade]"],
            "wayto": {"11716": "south"},
        },
        {"id": 817, "uid": [10817], "title": ["[Street]"], "wayto": {"816": "west"}},
        {"id": 816, "uid": [10816], "title": ["[Street]"], "wayto": {"11716": "north"}},
        {"id": 11716, "uid": [11716], "title": ["[Paladins' Guild, Library]"]},
    ]
)
NOT_EXPERIENCED = "You're not experienced enough to go there.\n"  # captured 2026-09-18


class GateHandle(FakeHandle):
    """The trail answers the refusal and no compass frame; every other
    move lands like any move."""

    def __init__(self, uids):
        super().__init__(uids)
        self.pending = []

    def put(self, command):
        super().put(command)
        if command == "go trail":
            self.pending = [("", NOT_EXPERIENCED)]

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if self.pending:
            return self.pending.pop(0)
        if command_was_trail(self):
            return None  # no arrival follows the refusal
        return super().get(timeout, streams)


def command_was_trail(handle):
    return puts_of(handle)[-1:] == ["go trail"]


def test_a_closed_way_is_routed_around_without_a_retreat():
    handle = GateHandle(uids=[10817, 10816, 11716])
    handle.state.room_uid = 10818
    assert walker.walk(handle, GATED, [11716], describe="the library") is True
    assert puts_of(handle) == ["go trail", "west", "west", "north"]
    assert any("closed to you" in echo for echo in handle.echoes)
    assert any("going round" in echo for echo in handle.echoes)


def test_a_gate_that_refused_once_is_planned_around_for_the_session():
    # #394: every ;train walk to the rest room tried the Promenade first
    # and was turned back ("not experienced enough"), twice an evening.
    first = GateHandle(uids=[10817, 10816, 11716])
    first.state.room_uid = 10818
    assert walker.walk(first, GATED, [11716], describe="the library") is True
    assert any("on every walk this session" in echo for echo in first.echoes)
    # The next walk of the session: every script shares the parser
    # state, which keeps the refused edge through any module reload.
    again = GateHandle(uids=[10817, 10816, 11716])
    again.state = first.state
    again.state.room_uid = 10818
    assert walker.walk(again, GATED, [11716], describe="the library") is True
    assert puts_of(again) == ["west", "west", "north"]
    # A reload of the walker (a fresh module copy) forgets nothing.
    import importlib

    fresh = importlib.reload(walker)
    third = GateHandle(uids=[10817, 10816, 11716])
    third.state = first.state
    third.state.room_uid = 10818
    assert fresh.walk(third, GATED, [11716], describe="the library") is True
    assert puts_of(third) == ["west", "west", "north"]
    # Another character's walk still tries it: the memory is per session.
    other = GateHandle(uids=[10817, 10816, 11716])
    other.state.room_uid = 10818
    other.state.name = "Sable"
    assert walker.walk(other, GATED, [11716], describe="the library") is True
    assert puts_of(other)[0] == "go trail"


class WrongWayHandle(GateHandle):
    def put(self, command):
        super().put(command)
        if command == "go trail":
            self.pending = [("", "You can't go there.\n")]


def test_a_way_the_map_has_wrong_is_closed_for_its_walk_alone():
    for _ in range(2):
        handle = WrongWayHandle(uids=[10817, 10816, 11716])
        handle.state.room_uid = 10818
        assert walker.walk(handle, GATED, [11716], describe="the library") is True
        assert puts_of(handle) == ["go trail", "west", "west", "north"]
        assert not any("every walk this session" in echo for echo in handle.echoes)


# Captured 2026-09-26: a Barbarian at the Northeast Customs, the trail
# into the Paladins' Guild.
GUILD_REFUSED = "Barbarians are not allowed to go there.\n"


class GuildGateHandle(GateHandle):
    def put(self, command):
        super().put(command)
        if command == "go trail":
            self.pending = [("", GUILD_REFUSED)]


def test_a_guild_that_keeps_you_out_is_a_closed_way_not_a_stall():
    handle = GuildGateHandle(uids=[10817, 10816, 11716])
    handle.state.room_uid = 10818
    assert walker.walk(handle, GATED, [11716], describe="the library") is True
    assert puts_of(handle) == ["go trail", "west", "west", "north"]
    assert "retreat" not in puts_of(handle)
    assert any("closed to you" in echo for echo in handle.echoes)


class CrowdedGateHandle(GateHandle):
    # Cecil at the Northeast Customs, 2026-09-27 04:55 (#359): someone
    # walked off between the move and the game's refusal.
    def put(self, command):
        super().put(command)
        if command == "go trail":
            self.pending = [("", "Sekhhtha goes west.\n"), ("", NOT_EXPERIENCED)]


def test_the_closed_way_echo_quotes_the_refusal_not_a_bystander():
    handle = CrowdedGateHandle(uids=[10817, 10816, 11716])
    handle.state.room_uid = 10818
    assert walker.walk(handle, GATED, [11716], describe="the library") is True
    [closed] = [echo for echo in handle.echoes if "closed to you" in echo]
    assert "not experienced enough to go there" in closed
    assert "Sekhhtha" not in closed


def test_answer_line_is_the_line_holding_the_answer_else_the_first():
    assert arrival.answer_line(
        "A goes west.\nYou can't go there.\n", ("go there",)
    ) == ("You can't go there.")
    assert arrival.answer_line("A goes west.\n", ("go there",)) == "A goes west."
    assert arrival.answer_line("", ("go there",)) == "?"


def test_a_closed_edge_is_out_of_the_route_for_the_rest_of_the_walk():
    route = GATED.path(818, [11716], closed={(818, 15122)})
    assert [dest for dest, _ in route] == [817, 816, 11716]
    assert GATED.path(818, [11716])[0] == (15122, "go trail")


def test_every_way_closed_stops_the_walk():
    lone = MapDB(
        [
            {"id": 1, "uid": [1], "title": ["[A]"], "wayto": {"2": "go trail"}},
            {"id": 2, "uid": [2], "title": ["[B]"]},
        ]
    )
    handle = GateHandle(uids=[])
    handle.state.room_uid = 1
    assert walker.walk(handle, lone, [2]) is False
    assert puts_of(handle) == ["go trail"]
    assert not any(put == "retreat" for put in puts_of(handle))
    assert any("no walkable path" in echo for echo in handle.echoes)


# --- a room the map lists without exits (#229) ------------------------------
# The Shrine of Ushnish, 2026-09-20: entered by `go shrine` from Varlet's
# Run, wayto {} on the map, the compass reading ["out"] the whole time.
DEAD_END_ROOMS = [
    {"id": 19242, "uid": [19242], "title": ["[Shrine of Ushnish]"], "wayto": {}},
    {
        "id": 19241,
        "uid": [19241],
        "title": ["[The Crossing, Varlet's Run]"],
        "wayto": {"19242": "go shrine", "11716": "north"},
    },
    {"id": 11716, "uid": [11716], "title": ["[Paladins' Guild, Library]"]},
]


def test_a_room_the_map_lists_without_exits_is_left_by_the_compass(
    tmp_path, monkeypatch
):
    import json

    monkeypatch.setenv("REVENANT_MAPDB_LOCAL", str(tmp_path / "local.json"))
    db = MapDB(json.loads(json.dumps(DEAD_END_ROOMS)))
    handle = FakeHandle(uids=[19241, 11716])
    handle.state.room_uid = 19242
    handle.state.compass = ["out"]
    assert walker.walk(handle, db, [11716], describe="the library") is True
    assert puts_of(handle) == ["out", "north"]
    assert any(
        "knows no way out of [Shrine of Ushnish] — trying OUT" in echo
        for echo in handle.echoes
    )
    assert any("map: 19242 out -> 19241 recorded locally" in e for e in handle.echoes)
    # The way is the map's now, in memory and in the overlay.
    assert db.path(19242, [11716]) == [(19241, "out"), (11716, "north")]
    overlay = json.loads((tmp_path / "local.json").read_text())
    assert [room["id"] for room in overlay] == [19242]
    assert overlay[0]["wayto"] == {"19241": "out"}


def test_an_edge_that_lands_off_course_is_closed_and_the_walk_planned_again(
    tmp_path, monkeypatch
):
    # Varlet's Run (888) north is Goodwhate Pike 863 on the map and 864
    # (uid 10147) in the game, 2026-09-20 (#232): a mapped landing off
    # the plan is a closed edge, not the end of the walk — and the map
    # learns where the edge really goes.
    import json

    monkeypatch.setenv("REVENANT_MAPDB_LOCAL", str(tmp_path / "local.json"))
    road = MapDB(
        [
            {
                "id": 888,
                "uid": [10150],
                "title": ["[The Crossing, Varlet's Run]"],
                "wayto": {"863": "north"},
            },
            {
                "id": 863,
                "uid": [10148],
                "title": ["[The Crossing, Goodwhate Pike]"],
                "wayto": {"862": "east"},
            },
            {
                "id": 864,
                "uid": [10147],
                "title": ["[The Crossing, Goodwhate Pike]"],
                "wayto": {"862": "west"},
            },
            {"id": 862, "uid": [10100], "title": ["[The Crossing, Oxenwaithe Bridge]"]},
        ]
    )
    handle = FakeHandle(uids=[10147, 10100])
    handle.state.room_uid = 10150
    assert walker.walk(handle, road, [862], describe="the bridge") is True
    assert puts_of(handle) == ["north", "west"]
    assert any("off course at step 1" in echo for echo in handle.echoes)
    assert any("the map now says 888 north -> 864" in echo for echo in handle.echoes)
    assert not any("stopping here" in echo for echo in handle.echoes)
    assert road.rooms[888]["wayto"] == {"864": "north"}  # 863 dropped: one way north
    overlay = json.loads((tmp_path / "local.json").read_text())
    assert [(room["id"], room["wayto"]) for room in overlay] == [
        (888, {"864": "north"})
    ]


def test_a_wrong_edge_that_leads_back_to_the_start_is_closed_not_retaken(
    tmp_path, monkeypatch
):
    # Feta's Kitchen (19240) `out` is Glaysker Lane (1081), whose `go
    # shop` the map sends to the Shrine of Ushnish (19242, the Crossing)
    # — the game lands back in the kitchen (2026-09-20, the first live
    # walk of the arch reading). The walk used to close the wrong pair
    # and retake the shortcut until the reroutes ran out.
    monkeypatch.setenv("REVENANT_MAPDB_LOCAL", str(tmp_path / "local.json"))
    dale = MapDB(
        [
            {
                "id": 19240,
                "uid": [150101],
                "title": ["[Feta's Kitchen]"],
                "wayto": {"1081": "out"},
            },
            {
                "id": 1081,
                "uid": [150021],
                "title": ["[Arthe Dale, Glaysker Lane]"],
                "wayto": {"19242": "go shop", "1082": "east"},
            },
            {
                "id": 19242,
                "uid": [253044],
                "title": ["[Shrine of Ushnish]"],
                "wayto": {"888": "out"},
            },
            {
                "id": 888,
                "uid": [10150],
                "title": ["[The Crossing, Varlet's Run]"],
                "wayto": {"7890": "north"},
            },
            {
                "id": 1082,
                "uid": [150022],
                "title": ["[Arthe Dale, Road]"],
                "wayto": {"1083": "east"},
            },
            {
                "id": 1083,
                "uid": [150023],
                "title": ["[Arthe Dale, Road]"],
                "wayto": {"1084": "east"},
            },
            {
                "id": 1084,
                "uid": [150024],
                "title": ["[Arthe Dale, Road]"],
                "wayto": {"7890": "east"},
            },
            {"id": 7890, "uid": [17890], "title": ["[Paladins' Guild, Chambers]"]},
        ]
    )
    # out (lane), go shop (back in the kitchen), out (lane), east x3, east.
    handle = FakeHandle(uids=[150021, 150101, 150021, 150022, 150023, 150024, 17890])
    handle.state.room_uid = 150101
    assert walker.walk(handle, dale, [7890], describe="the arch") is True
    assert puts_of(handle) == ["out", "go shop", "out", "east", "east", "east", "east"]
    # Closed for the walk, not written (#364): only a compass move's
    # landing reaches the local map.
    assert dale.rooms[1081]["wayto"] == {"19242": "go shop", "1082": "east"}


def test_a_dead_end_whose_exits_never_land_ends_with_the_no_path_answer(
    tmp_path, monkeypatch
):
    import json

    monkeypatch.setenv("REVENANT_MAPDB_LOCAL", str(tmp_path / "local.json"))
    db = MapDB(json.loads(json.dumps(DEAD_END_ROOMS)))
    handle = FakeHandle(uids=[])  # no compass frame follows either move
    handle.state.room_uid = 19242
    handle.state.compass = ["out", "n"]
    assert walker.walk(handle, db, [11716]) is False
    assert puts_of(handle) == ["out", "north"]
    assert any("no walkable path" in echo for echo in handle.echoes)
    assert not (tmp_path / "local.json").exists()


# --- the Obsidian Pass gondola (#211) ---------------------------------------
GONDOLA_SOUTH = (
    ";e if Script.exists?('bescort'); start_script('bescort', ['gondola', 'south']); "
    "wait_while{running?('bescort')}; else; result = dothistimeout 'go gondola', 5, "
    "/no wooden gondola here|Gondola, Cab/; end;"
)
GONDOLA = MapDB(
    [
        {
            "id": 2249,
            "uid": [12249],
            "title": ["[Obsidian Pass, Platform]"],
            "wayto": {"2904": GONDOLA_SOUTH, "2246": "go ridge"},
        },
        {
            "id": 2904,
            "uid": [12904],
            "title": ["[Obsidian Pass, Platform]"],
            "wayto": {"2903": "go frame"},
        },
        {"id": 2903, "uid": [12903], "title": ["[Obsidian Pass, Frame]"]},
        {"id": 2246, "uid": [12246], "title": ["[Obsidian Pass, Ridge]"]},
    ]
)


def test_the_gondola_edge_is_a_ride_in_its_if_form_with_its_direction():
    from client.game.mapdb import ride_args

    assert ride_of(GONDOLA_SOUTH) == "gondola"
    assert ride_args(GONDOLA_SOUTH) == "south"
    assert ride_args(FALDESU_NORTH) == "haven"
    assert walkable(GONDOLA_SOUTH)
    assert GONDOLA.graph[2249][2904]["seconds"] == RIDE_SECONDS


class GondolaHandle(FakeHandle):
    """GO GONDOLA answers "away" (no cab; the platform's story then
    brings it) or "aboard" (the cab, a compass frame); the ride's story
    ends with the soft bump; OUT lands like any move."""

    # Captured 2026-09-18 on the first ride.
    AWAY = (
        "There is no wooden gondola here.  You'll have to wait for it to come "
        "back around.\n"
    )
    DOOR = "The gondola stops on the platform and the door silently swings open.\n"
    BUMP = "With a soft bump, the gondola comes to a stop at its destination.\n"

    def __init__(self, uids, answers):
        super().__init__(uids)
        self.answers = list(answers)
        self.answer = None
        self.story = []

    def put(self, command):
        super().put(command)
        if command == "go gondola":
            answer = self.answers.pop(0)
            if answer == "away":
                self.answer, self.story = [("", self.AWAY)], [self.DOOR]
            else:
                self.answer, self.story = [("compass", "")], [self.BUMP]
        elif command == "out":
            self.state.room_uid = self._uids.pop(0)
            self.answer = [("compass", "")]
        elif command in ("north", "south"):
            self.answer = []  # the cab's way: no room change
        else:
            self.answer = None

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if streams is None:
            if self.answer is None:
                return super().get(timeout, streams)
            return self.answer.pop(0) if self.answer else None
        return self.story.pop(0) if self.story else None


def test_walk_waits_for_the_gondola_rides_it_and_steps_off(monkeypatch):
    monkeypatch.setattr(rides, "GONDOLA_ANSWER_SECONDS", 0.05)
    monkeypatch.setattr(rides, "GONDOLA_WAIT_SECONDS", 0.05)
    handle = GondolaHandle(uids=[12904, 12903], answers=["away", "aboard"])
    handle.state.room_uid = 12249
    assert walker.walk(handle, GONDOLA, [2903], describe="the frame") is True
    assert puts_of(handle) == ["go gondola", "go gondola", "south", "out", "go frame"]
    assert any("no gondola at the platform" in echo for echo in handle.echoes)
    assert any("aboard the gondola" in echo for echo in handle.echoes)


# --- a climb turned back twice is a closed edge (#211) ----------------------
AROUND = MapDB(
    [
        {
            "id": 6153,
            "uid": [224005],
            "title": ["[Wilderness, Deep Forest]"],
            "wayto": {"5705": "climb felled tree", "6154": "west"},
        },
        {"id": 5705, "uid": [224006], "title": ["[Wilderness, Deep Forest]"]},
        {
            "id": 6154,
            "uid": [224007],
            "title": ["[Wilderness, Long Way]"],
            "wayto": {"5705": "north"},
        },
    ]
)


class ClimbAroundHandle(ClimbHandle):
    """The climb answers the script; a plain move lands from the uids."""

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if self.pending:
            return self.pending.pop(0)
        if streams is None and puts_of(self)[-1:] != ["climb felled tree"]:
            return FakeHandle.get(self, timeout, streams)
        return None


def test_a_climb_turned_back_twice_is_routed_around():
    handle = ClimbAroundHandle(uids=[224007, 224006], answers=["refused", "vertigo"])
    handle.state.room_uid = 224005
    assert walker.walk(handle, AROUND, [5705], describe="the far side") is True
    puts = puts_of(handle)
    assert puts.count("climb felled tree") == 2
    assert puts[-2:] == ["west", "north"]
    assert "retreat" not in puts
    assert any("going round" in echo for echo in handle.echoes)


# --- an exit the game cannot find is a closed edge --------------------------
PANEL = MapDB(
    [
        {
            "id": 9953,
            "uid": [19953],
            "title": ["[Riverbank Mudflats]"],
            "wayto": {"9954": "go panel", "9952": "south"},
        },
        {"id": 9954, "uid": [19954], "title": ["[Riverbank Mudflats, Rough Stairway]"]},
        {
            "id": 9952,
            "uid": [19952],
            "title": ["[Riverbank Mudflats]"],
            "wayto": {"9954": "north"},
        },
    ]
)
NOT_FOUND = "I could not find what you were referring to.\n"  # captured 2026-09-18


class NoWayHandle(FakeHandle):
    def __init__(self, uids):
        super().__init__(uids)
        self.pending = []

    def put(self, command):
        super().put(command)
        if command == "go panel":
            self.pending = [("", NOT_FOUND)]

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if self.pending:
            return self.pending.pop(0)
        if puts_of(self)[-1:] == ["go panel"]:
            return None
        return super().get(timeout, streams)


def test_an_exit_the_game_cannot_find_is_routed_around():
    handle = NoWayHandle(uids=[19952, 19954])
    handle.state.room_uid = 19953
    assert walker.walk(handle, PANEL, [9954]) is True
    assert puts_of(handle) == ["go panel", "south", "north"]
    assert "retreat" not in puts_of(handle)
    assert any("closed to you" in echo for echo in handle.echoes)


RAMP = MapDB(
    [
        {
            "id": 4632,
            "uid": [3010121],
            "title": ["[Uasin Dock, Port of Ratha]"],
            "wayto": {"51321": "go ramp"},
        },
        {"id": 51321, "uid": [3010122], "title": ["[Uasin Dock, Port of Ratha]"]},
    ]
)
# Captured 2026-10-10 at the Uasin Dock, no gold lirum on hand (#518).
NO_COIN = (
    "A guard frowns at you.\n"
    'A guard whispers, "HEH!  Come back when you got hard coin!"\n'
)


class GuardHandle(NoWayHandle):
    def put(self, command):
        FakeHandle.put(self, command)
        if command == "go ramp":
            self.pending = [("", NO_COIN)]

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        return self.pending.pop(0) if self.pending else None


def test_a_guard_wanting_coin_closes_the_way_and_is_quoted_not_off_course():
    handle = GuardHandle(uids=[])
    handle.state.room_uid = 3010121
    assert walker.walk(handle, RAMP, [51321]) is False
    assert puts_of(handle) == ["go ramp"]
    assert any("Come back when you got hard coin" in e for e in handle.echoes)
    assert not any("off course" in e for e in handle.echoes)


SHOP = MapDB(
    [
        {
            "id": 3083,
            "uid": [13083],
            "title": ["[Throne City, Rafters Row]"],
            "wayto": {"10021": "go marble house"},
        },
        {"id": 10021, "uid": [10021], "title": ["[Seven Star Exchange and Pawn]"]},
    ]
)
# Captured 2026-10-09 23:35 at Saeru's door (#512).
SHUT = "You stop as you realize that the marble house is closed for the night.\n"


class ShutHandle(GuardHandle):
    def put(self, command):
        FakeHandle.put(self, command)
        if command == "go marble house":
            self.pending = [("", SHUT)]


def test_a_shop_shut_for_the_night_ends_the_walk_said_and_marked():
    handle = ShutHandle(uids=[])
    handle.state.room_uid = 13083
    assert walker.walk(handle, SHOP, [10021]) is False
    assert puts_of(handle) == ["go marble house"]
    assert "retreat" not in puts_of(handle)
    assert any("closed for the night — it opens at sunrise" in e for e in handle.echoes)
    assert walker.night_shut(handle) == "[Seven Star Exchange and Pawn]"
    # The next walk starts with no verdict.
    handle.state.room_uid = 10021
    assert walker.walk(handle, SHOP, [10021]) is True
    assert walker.night_shut(handle) is None


# Captured 2026-09-18 on Obsidian Pass's silverwood branch: the dizziness
# refusal names the branch, not a tree.
DIZZY_BRANCH = (
    "Trying to judge the climb, you peer over the edge.  A wave of dizziness "
    "hits you, and you back away from the branch.\n"
)


def test_the_dizziness_refusal_is_known_for_any_climb():
    assert any(needle in DIZZY_BRANCH for needle in arrival.CLIMB_REFUSALS)


class BranchHandle(ClimbAroundHandle):
    """The branch: dizziness first (a stall until the table knew it),
    then hard going on the retry."""

    ANSWERS = dict(ClimbHandle.ANSWERS, branch=DIZZY_BRANCH)


def test_a_climb_refused_on_the_stall_retry_is_routed_around_too(monkeypatch):
    # Even when the first answer reads as a stall, a refusal on the
    # retry closes the edge instead of stopping the walk.
    monkeypatch.setattr(
        arrival,
        "CLIMB_REFUSALS",
        tuple(n for n in arrival.CLIMB_REFUSALS if "back away" not in n),
    )
    handle = BranchHandle(uids=[224007, 224006], answers=["branch", "hard_going"])
    handle.state.room_uid = 224005
    assert walker.walk(handle, AROUND, [5705]) is True
    puts = puts_of(handle)
    assert puts.count("climb felled tree") == 2
    assert puts[-2:] == ["west", "north"]
    assert any("turned back for you" in echo for echo in handle.echoes)


# --- the skill gates the map writes as Ruby timeto values (#214) -----------
BRANCH = ";e unless DRSkill.getmodrank('Athletics') >= 540 then nil else 0.2 end"
PASS = MapDB(
    [
        {
            "id": 2245,
            "uid": [2245],
            "title": ["[Obsidian Pass, Mountain Trail]"],
            "wayto": {"19459": "go branch", "2246": "north"},
            "timeto": {"19459": BRANCH, "2246": 0.2},
        },
        {
            "id": 19459,
            "uid": [19459],
            "title": ["[Chasm, Vertical Pothole]"],
            "wayto": {"2247": "up"},
        },
        {
            "id": 2246,
            "uid": [2246],
            "title": ["[Obsidian Pass, Trail]"],
            "wayto": {"2247": "north"},
            "timeto": {"2247": 30},
        },
        {"id": 2247, "uid": [2247], "title": ["[Obsidian Pass, Summit]"]},
    ]
)


def test_a_gate_the_ranks_cannot_pass_is_never_planned():
    # The exp window says Athletics 37: the branch into the Chasm is
    # not an edge for this walk, and the long way round is taken
    # without a single refused climb (2026-09-18, #214).
    handle = FakeHandle(uids=[2246, 2247])
    handle.state.room_uid = 2245
    handle.state.experience = {"Athletics": {"rank": 37, "percent": 0, "mindstate": 0}}
    assert walker.walk(handle, PASS, [2247]) is True
    assert puts_of(handle) == ["north", "north"]


def test_a_gate_the_ranks_pass_is_taken():
    handle = FakeHandle(uids=[19459, 2247])
    handle.state.room_uid = 2245
    handle.state.experience = {"Athletics": {"rank": 540, "percent": 0, "mindstate": 0}}
    assert walker.walk(handle, PASS, [2247]) is True
    assert puts_of(handle) == ["go branch", "up"]


def test_the_only_way_gated_stops_before_the_first_step_and_names_the_gate():
    lone = MapDB(
        [
            {
                "id": 2245,
                "uid": [2245],
                "title": ["[Obsidian Pass, Mountain Trail]"],
                "wayto": {"19459": "go branch"},
                "timeto": {"19459": BRANCH},
            },
            {"id": 19459, "uid": [19459], "title": ["[Chasm, Vertical Pothole]"]},
        ]
    )
    handle = FakeHandle(uids=[])
    handle.state.room_uid = 2245
    handle.state.experience = {"Athletics": {"rank": 37, "percent": 0, "mindstate": 0}}
    assert walker.walk(handle, lone, [19459], describe="the Chasm") is False
    assert puts_of(handle) == []
    assert any(
        "the route needs Athletics 540 (you have Athletics 37)" in echo
        for echo in handle.echoes
    )


def test_character_ranks_reads_the_exp_window_and_tolerates_none():
    from types import SimpleNamespace

    state = SimpleNamespace(
        experience={"Athletics": {"rank": 37, "percent": 4, "mindstate": 2}}
    )
    assert walker.character_ranks(state) == {"Athletics": 37}
    assert walker.character_ranks(SimpleNamespace()) == {}
    assert walker.character_ranks(None) == {}


def test_an_off_course_stair_or_named_move_is_never_written_to_the_map(
    tmp_path, monkeypatch
):
    # #364, 2026-09-28: the Crossing temple's staircase passes rooms in
    # one move; the arrival read wrote "5751 down -> 5752", then "-> 5750",
    # and a later walk went over the ferry and the gondola to Shard. The
    # edge is closed for the walk, the map left as it is.
    monkeypatch.setenv("REVENANT_MAPDB_LOCAL", str(tmp_path / "local.json"))
    temple = MapDB(
        [
            {
                "id": 5751,
                "uid": [1],
                "title": ["[Grand Stairway, Temple Entrance]"],
                "wayto": {"5752": "down"},
            },
            {
                "id": 5752,
                "uid": [2],
                "title": ["[The Crossing Temple, Entrance Hall]"],
                "wayto": {"5760": "west"},
            },
            {
                "id": 5750,
                "uid": [3],
                "title": ["[Temple Grounds, Grand Stairway]"],
                "wayto": {"5760": "north"},
            },
            {"id": 5760, "uid": [4], "title": ["[Temple Grounds, Path]"]},
        ]
    )
    handle = FakeHandle(uids=[3, 4])  # "down" landed a room further on
    handle.state.room_uid = 1
    assert walker.walk(handle, temple, [5760]) is True
    assert any("left off the map" in echo for echo in handle.echoes)
    assert temple.rooms[5751]["wayto"] == {"5752": "down"}
    assert not (tmp_path / "local.json").exists()


def test_a_step_of_several_moves_waits_for_each_room_and_lands_where_planned(
    tmp_path, monkeypatch
):
    # 2026-10-11, the Marsh south of the Faldesu: 1376 -> 1370 is `;e move
    # 'south'` three times over (14744, 14743, 1370). The leading souths
    # went out without their rooms, the last one's read took 14743's
    # frame, "off course ... the map now says 1376 south -> 14743" was
    # written to the local map, and the walk planned from a room it had
    # left ("You can't go there." three times).
    monkeypatch.setenv("REVENANT_MAPDB_LOCAL", str(tmp_path / "local.json"))
    marsh = MapDB(
        [
            {
                "id": 1376,
                "uid": [1],
                "title": ["[The Marsh, Stone Road]"],
                "wayto": {"1370": ";e move 'south'; move 'south'; move 'south'"},
            },
            {"id": 14744, "uid": [2], "title": ["[The Marsh, Stone Road]"]},
            {"id": 14743, "uid": [3], "title": ["[The Marsh, Stone Road]"]},
            {"id": 1370, "uid": [4], "title": ["[The Marsh, Stone Road]"]},
        ]
    )
    handle = FakeHandle(uids=[2, 3, 4])
    handle.state.room_uid = 1
    assert walker.walk(handle, marsh, [1370]) is True
    assert handle.state.room_uid == 4
    assert not any("off course" in echo for echo in handle.echoes)
    assert not (tmp_path / "local.json").exists()


def test_a_step_limit_holds_on_every_plan_a_replan_included(tmp_path, monkeypatch):
    # #364: ;soul's 80-step limit was checked once, before the walk; after
    # two closed ways the replan went 261 steps to Shard's altar.
    monkeypatch.setenv("REVENANT_MAPDB_LOCAL", str(tmp_path / "local.json"))
    rooms = [
        {
            "id": i,
            "uid": [100 + i],
            "title": [f"[Road {i}]"],
            "wayto": {str(i + 1): "east"},
        }
        for i in range(1, 10)
    ]
    rooms.append({"id": 10, "uid": [110], "title": ["[Altar]"], "wayto": {}})
    road = MapDB(rooms)
    handle = FakeHandle(uids=[])
    handle.state.room_uid = 101
    assert walker.walk(handle, road, [10], describe="the altar", max_steps=5) is False
    assert handle.calls == []  # not a step taken
    assert any("past the 5-step limit" in echo for echo in handle.echoes)


# The Foothills' Stony Incline, captured 2026-09-28 (#367): the hidden
# path's SEARCH was still in roundtime when GO PATH went out.
HIDDEN = MapDB(
    [
        {
            "id": 1187,
            "uid": [156002],
            "title": ["[Foothills, Stony Incline]"],
            "wayto": {"7280": ";e fput 'search'; move 'go path'"},
        },
        {
            "id": 7280,
            "uid": [156010],
            "title": ["[Foothills, Abandoned Road]"],
            "wayto": {"1187": "west"},
        },
    ]
)
IN_ROUNDTIME = "...wait 7 seconds.\n"


class RoundtimeHandle(FakeHandle):
    """GO PATH answers "...wait 7 seconds." the first time, lands after."""

    def __init__(self, uids):
        super().__init__(uids)
        self.pending = []
        self.slept = []
        self.tries = 0

    def put(self, command):
        super().put(command)
        if command == "search":
            self.pending = [("", SEARCHED_FOUND)]
        if command == "go path":
            self.tries += 1
            if self.tries == 1:
                self.pending = [("", IN_ROUNDTIME)]

    def sleep(self, seconds):
        self.slept.append(seconds)

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if self.pending:
            item = self.pending.pop(0)
            return item if streams is None else item[1]
        if self.tries == 1:
            return None  # nothing moved: the roundtime answer only
        return super().get(timeout, streams)


def test_a_move_sent_into_roundtime_waits_it_out_and_goes_again():
    handle = RoundtimeHandle(uids=[156010])
    handle.state.room_uid = 156002
    assert walker.walk(handle, HIDDEN, [7280], describe="the road") is True
    assert puts_of(handle) == ["search", "go path", "go path"]
    assert "retreat" not in puts_of(handle)
    assert handle.slept and handle.slept[0] >= 7


# The same room's SEARCH, captured 2026-09-28 (#367): eight empty
# answers, then the path.
SEARCHED_EMPTY = (
    "You search around for a moment.\nRoundtime: 7 sec.\n"
    "You don't find anything of interest here.\n"
)
SEARCHED_FOUND = (
    "You search around for a moment.\nRoundtime: 7 sec.\n"
    "There seems to be some sort of path leading to the east.\n"
)


class SearchHandle(FakeHandle):
    """SEARCH answers empty `misses` times, then finds the path."""

    def __init__(self, uids, misses):
        super().__init__(uids)
        self.misses = misses
        self.pending = []

    def put(self, command):
        super().put(command)
        if command == "search":
            found = self.misses <= 0
            self.misses -= 1
            self.pending = [("", SEARCHED_FOUND if found else SEARCHED_EMPTY)]

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if self.pending:
            item = self.pending.pop(0)
            return item if streams is None else item[1]
        if puts_of(self)[-1:] == ["search"]:
            return None
        return super().get(timeout, streams)


def test_a_hidden_way_is_searched_for_until_it_shows(monkeypatch):
    monkeypatch.setattr(walker, "SEARCH_ANSWER_SECONDS", 0.2)
    handle = SearchHandle(uids=[156010], misses=3)
    handle.state.room_uid = 156002
    assert walker.walk(handle, HIDDEN, [7280], describe="the road") is True
    assert puts_of(handle) == ["search"] * 4 + ["go path"]


def test_a_hidden_way_never_found_stops_at_the_search_limit(monkeypatch):
    monkeypatch.setattr(walker, "SEARCH_ANSWER_SECONDS", 0.2)
    monkeypatch.setattr(walker, "SEARCH_TRIES", 3)
    handle = SearchHandle(uids=[], misses=99)
    handle.state.room_uid = 156002
    walker.search_hidden(handle, "search")
    assert puts_of(handle) == ["search"] * 3
    assert any("3 searches found no hidden way" in echo for echo in handle.echoes)


def test_a_fang_cove_portal_that_lands_in_another_town_plans_again_from_there():
    # The EXIT portal returns a character to the town they came in by
    # (#289); the walker plans the exit nearest the goal, and a landing
    # elsewhere closes that exit for the walk and plans from the town it
    # landed in — never written to the map (a named way, #364).
    exit_ = ";e UserVars.premiumPortal = nil;move 'go portal'"

    def back_to(town):
        return f";e unless UserVars.premiumPortal == '{town}' then nil else 0.2 end"

    cove = MapDB(
        [
            {
                "id": 8308,
                "uid": [9000],
                "title": ["[Fang Cove, Fate's Fortune Lane]"],
                "wayto": {"932": exit_, "389": exit_},
                "timeto": {"932": back_to("Crossing"), "389": back_to("Riverhaven")},
            },
            {
                "id": 932,
                "uid": [10171],
                "title": ["[The Strand, Sandy Path]"],
                "wayto": {"1900": "northwest"},
            },
            {
                "id": 389,
                "uid": [1010101],
                "title": ["[Riverhaven, Town Square]"],
                "wayto": {"932": "south"},
            },
            {"id": 1900, "uid": [19104], "title": ["[Provincial Bank, Teller]"]},
        ]
    )
    handle = FakeHandle(uids=[1010101, 10171, 19104])
    handle.state.room_uid = 9000
    assert walker.walk(handle, cove, [1900], describe="the bank") is True
    assert puts_of(handle) == ["go portal", "south", "northwest"]
    assert any("off course at step 1" in echo for echo in handle.echoes)
    assert any("left off the map" in echo for echo in handle.echoes)
    assert cove.rooms[8308]["wayto"] == {"932": exit_, "389": exit_}


def test_the_town_fang_cove_was_entered_from_is_remembered_for_its_exit():
    # 2026-10-10 (#515): in by the Crossing's portal, then a walk from
    # the Fang Cove dock to Ratha planned Ratha's EXIT and landed back
    # at the Crossing. The walker keeps the town the meeting portal was
    # entered from, and only that exit is planned.
    exit_ = ";e UserVars.premiumPortal = nil;move 'go portal'"
    entry = ";e UserVars.premiumPortal = 'Crossing';move 'go meeting portal'"

    def back_to(town):
        return f";e unless UserVars.premiumPortal == '{town}' then nil else 0.2 end"

    cove = MapDB(
        [
            {
                "id": 932,
                "uid": [10171],
                "title": ["[The Strand, Sandy Path]"],
                "wayto": {"8308": entry},
            },
            {
                "id": 8308,
                "uid": [9000],
                "title": ["[Fang Cove, Fate's Fortune Lane]"],
                "wayto": {"932": exit_, "4670": exit_},
                "timeto": {"932": back_to("Crossing"), "4670": back_to("Ratha")},
            },
            {"id": 4670, "uid": [3010000], "title": ["[Ratha, Port Walk]"]},
        ]
    )
    handle = FakeHandle(uids=[9000])
    handle.state.room_uid = 10171
    assert walker.walk(handle, cove, [8308]) is True
    assert puts_of(handle) == ["go meeting portal"]
    assert walker.fang_cove_entry(handle) == "Crossing"
    # Ratha's exit would land at the Crossing: no route, said, nothing sent.
    assert walker.walk(handle, cove, [4670]) is False
    assert puts_of(handle) == ["go meeting portal"]


# --- the Riverhaven–Throne City barge (#506) --------------------------------

HAVEN_THRONE = (
    ";e if Script.exists?('bescort') then start_script('bescort', ['haven_throne']);"
    "wait_while{running?('bescort')};end"
)

BARGE = MapDB(
    [
        {
            "id": 451,
            "uid": [10451],
            "title": ["[Salt Yard, Barge Approach]"],
            "wayto": {"452": "south"},
        },
        {
            "id": 452,
            "uid": [10452],
            "title": ["[Salt Yard, Barge Dock]"],
            "wayto": {"451": "north", "3084": HAVEN_THRONE},
        },
        {
            "id": 3084,
            "uid": [13084],
            "title": ["[Stone Docks, Covered Shore]"],
            "wayto": {"452": HAVEN_THRONE, "3083": "south"},
        },
        {
            "id": 3083,
            "uid": [13083],
            "title": ["[Forested Trail, Cobblestone Ruins]"],
            "wayto": {"3084": "north"},
        },
    ]
)


def test_the_throne_city_barge_is_a_ride_in_its_if_form():
    assert ride_of(HAVEN_THRONE) == "haven_throne"
    assert walkable(HAVEN_THRONE)
    assert BARGE.graph[452][3084]["seconds"] == RIDE_SECONDS


LANG_BARGE = "\
;e start_script('bescort', ['lang_barge']);wait_while{running?('bescort')};"

LANG = MapDB(
    [
        {
            "id": 50948,
            "uid": [150948],
            "title": ["[Riverhaven, Pier]"],
            "wayto": {"3434": LANG_BARGE},
        },
        {
            "id": 3434,
            "uid": [13434],
            "title": ["[Langenfirth, Wharf]"],
            "wayto": {"50948": LANG_BARGE, "3433": "west"},
        },
        {"id": 3433, "uid": [13433], "title": ["[Langenfirth, Shuri Road]"]},
    ]
)


def test_the_langenfirth_barge_is_a_ride_off_by_the_wharf_or_the_pier():
    # #555: the map's only way from Riverhaven into Langenfirth, Therenborough
    # and beyond; bescort leaves by GO WHARF at Langenfirth, GO PIER at home.
    assert ride_of(LANG_BARGE) == "lang_barge"
    assert walkable(LANG_BARGE)
    assert LANG.graph[50948][3434]["seconds"] == RIDE_SECONDS
    at = SimpleNamespace(state=SimpleNamespace(room_objs="the Langenfirth wharf"))
    assert rides.lang_barge_leave(at) == "go wharf"
    home = SimpleNamespace(state=SimpleNamespace(room_objs="the Riverhaven pier"))
    assert rides.lang_barge_leave(home) == "go pier"


def test_walk_rides_the_langenfirth_barge_and_steps_off_at_the_wharf(monkeypatch):
    ridden = []

    def ride(s, argument):
        ridden.append(argument)
        s.state.room_objs = "You also see the Langenfirth wharf."
        return "landed"

    monkeypatch.setitem(
        rides.RIDE_HANDLERS, "lang_barge", (ride, rides.lang_barge_leave)
    )
    handle = FakeHandle(uids=[13434, 13433])
    handle.state.room_uid = 150948
    handle.state.room_objs = ""
    assert walker.walk(handle, LANG, [3433]) is True
    assert ridden == [""]
    assert puts_of(handle) == ["go wharf", "west"]


def test_the_barges_name_is_the_word_after_the_barge_and_nothing_past_it():
    # The dock's object line, 2026-10-10: a reader that took everything
    # after "the barge" boarded the undergrowth.
    assert (
        rides.barge_name(
            "You also see the barge Riverhawk and a brushy break in the undergrowth."
        )
        == "riverhawk"
    )
    assert (
        rides.barge_name("You also see the barge Imperial Glory and a brushy break.")
        == "glory"
    )
    assert rides.barge_name("the barge Imperial Glory") == "glory"
    assert rides.barge_name("A barge pulls into the dock.") is None
    assert rides.barge_name("") is None


class BargeHandle(FakeHandle):
    """GO <name> answers with the captured wordings: "notyet" (the barge
    still nearing), "aboard" (the fee, then the barge's room). The dock's
    story brings a barge in; the crossing's story docks it; GO DOCK lands
    with a compass frame."""

    OBJS = "the barge Riverhawk and a brushy break in the undergrowth."
    NOT_YET = "You can't do that right now.\n"
    FEE = (
        "One of the barge's crew members stops you and requests a transportation "
        "fee of 120 Lirums as you board the craft.  You hand him your Lirums and "
        "climb aboard.\n"
    )
    NEARING = "You can see a barge nearing the dock.\n"
    ARRIVES = "A barge pulls into the dock.\n"
    LISTED = (
        "You also see the barge Imperial Glory and a brushy break in the undergrowth.\n"
    )
    LANDS = "The barge pulls into dock and its crew quickly ties the barge off.\n"

    def __init__(self, uids, answers, objs=OBJS, arrives=True):
        super().__init__(uids)
        self.state.room_objs = objs
        self.answers = list(answers)
        self.arrives = arrives
        self.answer = None
        self.story = [self.NEARING, self.ARRIVES, self.LISTED] if arrives else []

    def put(self, command):
        super().put(command)
        if command.startswith("go ") and command not in ("go dock",):
            answer = self.answers.pop(0)
            if answer == "notyet":
                self.answer = [("", self.NOT_YET)]
                self.story = [self.ARRIVES]
            else:
                self.answer = [("", self.FEE), ("compass", "")]
                self.story = [self.LANDS]
        elif command == "go dock":
            self.state.room_uid = self._uids.pop(0)
            self.answer = [("compass", "s")]
        else:
            self.answer = None

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if streams is None:
            if self.answer is None:
                return super().get(timeout, streams)
            return self.answer.pop(0) if self.answer else None
        return self.story.pop(0) if self.story else None


@pytest.fixture
def quick_barge(monkeypatch):
    monkeypatch.setattr(rides, "BARGE_ANSWER_SECONDS", 0.05)
    monkeypatch.setattr(rides, "BARGE_WAIT_SECONDS", 0.3)
    monkeypatch.setattr(rides, "BARGE_POLL_SECONDS", 0.05)


def test_walk_boards_the_listed_barge_by_name_crosses_and_steps_off(quick_barge):
    handle = BargeHandle(uids=[13084, 13083], answers=["aboard"])
    handle.state.room_uid = 10452
    assert walker.walk(handle, BARGE, [3083], describe="the trail") is True
    assert puts_of(handle) == ["go riverhawk", "go dock", "south"]
    assert any(
        "aboard the barge riverhawk — fare 120 Lirums" in e for e in handle.echoes
    )


def test_a_barge_still_nearing_is_tried_again_once_it_docks(quick_barge):
    handle = BargeHandle(uids=[13084], answers=["notyet", "aboard"])
    handle.state.room_uid = 10452
    assert walker.walk(handle, BARGE, [3084]) is True
    assert puts_of(handle) == ["go riverhawk", "go riverhawk", "go dock"]


def test_no_barge_listed_the_story_brings_one_in_and_names_it(quick_barge):
    # The dock empty: the walker waits, the story says a barge is in and
    # the room lists the Imperial Glory — boarded as GO GLORY.
    handle = BargeHandle(uids=[13084], answers=["aboard"], objs="")
    handle.state.room_uid = 10452
    assert walker.walk(handle, BARGE, [3084]) is True
    assert puts_of(handle) == ["go glory", "go dock"]
    assert any("no barge at the dock" in e for e in handle.echoes)


def test_a_barge_that_never_comes_stops_the_walk(quick_barge):
    handle = BargeHandle(uids=[], answers=[], objs="", arrives=False)
    handle.state.room_uid = 10452
    assert walker.walk(handle, BARGE, [3084]) is False
    assert any("no barge came" in e for e in handle.echoes)


# --- the sand barge and Arnshal Keep's gate (#555) ----------------------------


def _sandbarge(start, end):
    return (
        f";e start_script('bescort', ['sandbarge', '{start}', '{end}']);"
        "wait_while { running? 'bescort'}"
    )


PASSPORT_GATE = (
    ";e start_script('bescort', ['hvaral_passport']); wait_while{ running?('bescort') }"
)

DESERT = MapDB(
    [
        {
            "id": 3766,
            "uid": [13766],
            "title": ["[Hvaral, Dry Dock]"],
            "wayto": {
                "6872": _sandbarge("hvaral", "muspari"),
                "7579": _sandbarge("hvaral", "oasis"),
            },
        },
        {
            "id": 6872,
            "uid": [16872],
            "title": ["[Outside Muspar'i, Barge Platform]"],
            "wayto": {"247": "go ramp", "3766": _sandbarge("muspari", "hvaral")},
        },
        {"id": 247, "uid": [10247], "title": ["[Outside Muspar'i]"]},
        {
            "id": 7579,
            "uid": [17579],
            "title": ["[Velaka, Desert Oasis]"],
            "wayto": {"6872": _sandbarge("oasis", "muspari")},
        },
        {
            "id": 3698,
            "uid": [13698],
            "title": ["[Arnshal Keep, First Floor]"],
            "wayto": {"3706": PASSPORT_GATE},
            "timeto": {"3706": ";e if Script.exists?('bescort') then 0.2 else nil end"},
        },
        {
            "id": 3706,
            "uid": [13706],
            "title": ["[Arnshal Road, Keep Entrance]"],
            "wayto": {"3698": "go gate"},
        },
    ]
)


class StoryHandle(FakeHandle):
    """A FakeHandle whose sends bring story lines: `answers` maps a command
    to the lines each send of it brings, in turn; moves land by the
    compass as before."""

    def __init__(self, uids, answers):
        super().__init__(uids)
        self.answers = {command: list(lines) for command, lines in answers.items()}
        self.story = []

    def put(self, command):
        super().put(command)
        if self.answers.get(command):
            self.story += self.answers[command].pop(0)

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if streams is None:
            return super().get(timeout, streams)
        return self.story.pop(0) if self.story else None


# bescort's needles; the barge's and the passport's own lines are not captured
# yet.
SAND_ABOARD = "One of the barge's crew members watching the ramp waves you aboard.\n"
SAND_AWAY = "What were you referring to?\n"
SAND_ARRIVES = "A sand barge pulls into dock.\n"
SAND_OASIS = "The sand barge pulls up to a desert oasis.\n"
SAND_LANDS = "The sand barge pulls into dock.\n"


@pytest.fixture
def quick_sandbarge(monkeypatch):
    monkeypatch.setattr(rides, "SANDBARGE_ANSWER_SECONDS", 0.05)
    monkeypatch.setattr(rides, "SANDBARGE_WAIT_SECONDS", 0.3)


def test_the_sand_barge_is_a_ride_and_the_oasis_no_stop_for_a_walk():
    assert ride_of(_sandbarge("hvaral", "muspari")) == "sandbarge"
    assert ride_args(_sandbarge("muspari", "hvaral")) == "muspari"
    assert not walkable(_sandbarge("hvaral", "oasis"))
    assert not walkable(_sandbarge("oasis", "muspari"))
    assert DESERT.graph[3766][6872]["seconds"] == RIDE_SECONDS
    assert 7579 not in DESERT.graph[3766]


def test_walk_rides_the_sand_barge_past_the_oasis_and_off_at_the_platform(
    quick_sandbarge,
):
    handle = StoryHandle(
        uids=[16872, 10247],
        answers={"go barge": [[SAND_ABOARD, SAND_OASIS, SAND_LANDS]]},
    )
    handle.state.room_uid = 13766
    assert walker.walk(handle, DESERT, [247]) is True
    assert puts_of(handle) == ["go barge", "go platform", "go ramp"]


def test_with_no_sand_barge_in_go_barge_waits_for_one(quick_sandbarge):
    handle = StoryHandle(
        uids=[13766],
        answers={
            "go barge": [[SAND_AWAY, SAND_ARRIVES], [SAND_ABOARD, SAND_LANDS]],
        },
    )
    handle.state.room_uid = 16872
    assert walker.walk(handle, DESERT, [3766]) is True
    assert puts_of(handle) == ["go barge", "go barge", "go dock"]
    assert sum("no sand barge at the dock" in e for e in handle.echoes) == 1


def test_arnshal_keeps_gate_is_passed_with_the_passport_out_then_stowed():
    assert ride_of(PASSPORT_GATE) == "hvaral_passport"
    assert DESERT.graph[3698][3706]["seconds"] == DOOR_SECONDS
    handle = StoryHandle(
        uids=[13706],
        answers={"get my passport": [["You get a passport from your backpack.\n"]]},
    )
    handle.state.room_uid = 13698
    assert walker.walk(handle, DESERT, [3706]) is True
    assert puts_of(handle) == ["get my passport", "go gate", "stow passport"]


def test_an_expired_passport_is_fetched_at_ibec_hall_before_the_gate(monkeypatch):
    fetched = []
    monkeypatch.setattr(
        walker, "fetch_passport", lambda s, db: fetched.append(db) or False
    )
    handle = StoryHandle(
        uids=[],
        answers={"get my passport": [["Realizing your passport has expired, ...\n"]]},
    )
    handle.state.room_uid = 13698
    assert walker.walk(handle, DESERT, [3706]) is False
    assert fetched == [DESERT]
    assert "go gate" not in puts_of(handle)


# --- the sea mammoths (#515) ------------------------------------------------

TO_RATHA = (
    ";e start_script('bescort', ['mammoth', 'ratha']);wait_while{running?('bescort')};"
)
TO_FANG = (
    ";e start_script('bescort', ['mammoth', 'fang']);wait_while{running?('bescort')};"
)
TO_ACEN = (
    ";e start_script('bescort', ['mammoth', 'acen']);wait_while{running?('bescort')};"
)

MAMMOTHS = MapDB(
    [
        {
            "id": 8301,
            "uid": [9798001],
            "title": ["[Fang Cove, Dock]"],
            "wayto": {"11130": TO_RATHA},
        },
        {
            "id": 11130,
            "uid": [3010821],
            "title": ["[Shore Walk, Rocky Path]"],
            "wayto": {"8301": TO_FANG, "4685": "go the beach"},
        },
        {
            "id": 4685,
            "uid": [3010820],
            "title": ["[Shore Walk, Beach]"],
            "wayto": {"11130": "go rocks"},
        },
        {
            "id": 2239,
            "uid": [108100],
            "title": ["[Acenamacra Pier]"],
            "wayto": {"8301": TO_FANG},
        },
    ]
)


class MammothHandle(FakeHandle):
    """The dock lists a mammoth when `docked`; otherwise the story
    trumpets one in (`arrives`) and the listing names it at its driver's
    call. JOIN <kind> MAMMOTH answers "away" ("What were you referring
    to?") or "aboard" (the driver's line and the platform's compass);
    the crossing's story lands the rider ashore, and the LOOK after it
    is the compass frame there."""

    EMPTY = "You also see a ladder."
    LISTED = {
        "SEA": "a massive sea mammoth",
        "TALL": "a tall sea mammoth",  # the tall one's listing is uncaptured
    }

    AWAY = "What were you referring to?\n"
    CARAVAN = (
        "You start towards a tall sea mammoth, but realize it isn't properly"
        " equipped for transporting a two auroch caravan.  The guild wouldn't be"
        " happy should it be harmed.\n"
    )
    JOINED = 'You join the Merelew driver.  "Right this way, sir."\n'
    # The arrival and the driver's call, captured at Fang Cove 2026-10-11.
    ARRIVES = (
        "A watery trumpeting sound heralds the swift approach and arrival of a "
        "massive sea mammoth.\n",
        "[JOIN SEA MAMMOTH before it leaves if you would like to go to Ratha.]\n",
    )
    # Captured at Ratha's Shore Walk, 2026-10-10 — on `atmospherics`,
    # which the first ride did not read and waited past.
    LANDS = (
        "The handler atop the beast's head calls back, \"Here we are, ladies and "
        "gentlemen!  Chazowo is pleased to have brought you on your great "
        "journey!\"  He leaps down, drops the ladders from the sea mammoth's "
        "sides and begins assisting passengers off.\n"
    )

    def __init__(self, uids, answers, arrives=True, calls=None, docked=False):
        super().__init__(uids)
        self.answers = list(answers)
        self.dock_calls = list(calls or self.ARRIVES)
        self.answer = None
        self.story = list(self.dock_calls) if arrives else []
        self.state.room_objs = self.EMPTY
        if docked:
            self.state.room_objs = f"You also see {self.LISTED['SEA']} and a ladder."

    def put(self, command):
        super().put(command)
        if command.startswith("join "):
            answer = self.answers.pop(0)
            if answer == "away":
                self.answer = [("", self.AWAY)]
            elif answer == "caravan":
                self.answer = [("", self.CARAVAN)]
            else:
                self.answer = [("", self.JOINED), ("compass", "down")]
                self.story = [self.LANDS]
        else:
            self.answer = None

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if streams is None:
            if self.answer is None:
                return super().get(timeout, streams)
            return self.answer.pop(0) if self.answer else None
        if "atmospherics" not in streams:
            return None  # every line of the ride comes there
        line = self.story.pop(0) if self.story else None
        for kind, name in self.LISTED.items():
            if line and line.startswith(f"[JOIN {kind} MAMMOTH"):
                self.state.room_objs = (
                    f"You also see {name}, {self.state.room_objs[13:]}"
                )
        return line


@pytest.fixture
def quick_mammoth(monkeypatch):
    monkeypatch.setattr(rides, "MAMMOTH_ANSWER_SECONDS", 0.05)
    monkeypatch.setattr(rides, "MAMMOTH_WAIT_SECONDS", 0.3)
    monkeypatch.setattr(rides, "MAMMOTH_LOOK_SECONDS", 0.05)


def test_the_mammoth_is_a_ride():
    assert ride_of(TO_RATHA) == "mammoth"
    assert MAMMOTHS.graph[8301][11130]["seconds"] == RIDE_SECONDS


def test_walk_joins_the_sea_mammoth_to_ratha_and_lands_ashore(quick_mammoth):
    handle = MammothHandle(uids=[3010821, 3010820], answers=["aboard"], docked=True)
    handle.state.room_uid = 9798001
    assert walker.walk(handle, MAMMOTHS, [4685], describe="the beach") is True
    assert puts_of(handle) == ["join sea mammoth", "look", "go the beach"]
    assert any("aboard the sea mammoth" in e for e in handle.echoes)


class LandingFrameHandle(MammothHandle):
    """The landing sends its own room frame after its line, before the
    LOOK's (2026-10-11 at Ratha: two [Shore Walk, Rocky Path] frames)."""

    def get(self, timeout=None, streams=("",)):
        line = super().get(timeout, streams)
        if line == self.LANDS:
            self._uids.insert(0, 3010821)  # the landing's frame, the Rocky Path
            self.answer = None  # the arrival wait reads the frames from here
        return line


def test_the_landings_own_frame_is_taken_before_the_look(quick_mammoth):
    handle = LandingFrameHandle(
        uids=[3010821, 3010820], answers=["aboard"], docked=True
    )
    handle.state.room_uid = 9798001
    assert walker.walk(handle, MAMMOTHS, [4685], describe="the beach") is True
    assert puts_of(handle) == ["join sea mammoth", "look", "go the beach"]
    assert not any("off course" in e for e in handle.echoes)


def test_an_empty_dock_is_waited_at_and_the_mammoth_boarded_when_it_comes(
    quick_mammoth,
):
    # The operator, 2026-10-11: board it when it arrives, no JOIN at an
    # empty dock. Nothing goes out until its driver calls.
    handle = MammothHandle(uids=[3010821], answers=["aboard"])
    handle.state.room_uid = 9798001
    assert walker.walk(handle, MAMMOTHS, [11130]) is True
    assert puts_of(handle) == ["join sea mammoth", "look"]
    assert sum("no mammoth at the dock" in e for e in handle.echoes) == 1


def test_a_listed_mammoth_gone_at_the_join_is_boarded_at_the_next_call(
    quick_mammoth,
):
    handle = MammothHandle(uids=[3010821], answers=["away", "aboard"], docked=True)
    handle.state.room_uid = 9798001
    assert walker.walk(handle, MAMMOTHS, [11130]) is True
    assert puts_of(handle) == ["join sea mammoth", "join sea mammoth", "look"]


def test_from_acenamacra_the_tall_mammoth_goes_to_fang_cove(quick_mammoth):
    handle = MammothHandle(uids=[9798001], answers=["aboard"])
    handle.state.room_uid = 108100
    handle.state.room_title = "[Acenamacra Pier]"
    handle.state.room_objs = "You also see a tall sea mammoth and a ladder."
    assert walker.walk(handle, MAMMOTHS, [8301]) is True
    assert puts_of(handle) == ["join tall mammoth", "look"]


class TallLaterHandle(MammothHandle):
    """The massive mammoth comes in first, then the tall one: JOIN TALL
    MAMMOTH is "away" until the tall one's call has come."""

    TALL = (
        "[JOIN TALL MAMMOTH before it leaves if you would like to go to Acenemacra.]\n"
    )

    def __init__(self, uids):
        super().__init__(uids, answers=[], calls=[*MammothHandle.ARRIVES, self.TALL])
        self.tall_in = False

    def put(self, command):
        if command.startswith("join "):
            self.answers = ["aboard" if self.tall_in else "away"]
        super().put(command)

    def get(self, timeout=None, streams=("",)):
        line = super().get(timeout, streams)
        if line == self.TALL:
            self.tall_in = True
        return line


def test_the_other_mammoths_call_is_not_answered(quick_mammoth):
    # 2026-10-11 at Fang Cove: the massive mammoth came in for Ratha and
    # the walk, waiting for the tall one, sent JOIN TALL MAMMOTH at it.
    handle = TallLaterHandle(uids=[108100])
    handle.state.room_uid = 9798001
    to_acenamacra = MapDB(
        [
            {"id": 8301, "uid": [9798001], "wayto": {"2239": TO_ACEN}},
            {"id": 2239, "uid": [108100], "wayto": {}},
        ]
    )
    assert walker.walk(handle, to_acenamacra, [2239]) is True
    assert puts_of(handle) == ["join tall mammoth", "look"]  # only at its own call


def test_a_trader_with_a_caravan_out_is_refused_and_the_ride_closed(quick_mammoth):
    # Fang Cove, 2026-10-18: the caravan waited at Wolf Clan, and the walk
    # stopped on an answer it did not know.
    handle = MammothHandle(uids=[], answers=["caravan"], docked=True)
    handle.state.room_uid = 9798001
    assert walker.walk(handle, MAMMOTHS, [11130]) is False
    assert puts_of(handle) == ["join sea mammoth"]
    assert "the mammoth takes no Trader with a caravan out — going round" in (
        handle.echoes
    )
    assert not any("please report it" in e for e in handle.echoes)
    assert (8301, 11130) in walker.gated(handle)


def test_a_mammoth_that_never_comes_stops_the_walk(quick_mammoth):
    handle = MammothHandle(uids=[], answers=[], arrives=False)
    handle.state.room_uid = 9798001
    assert walker.walk(handle, MAMMOTHS, [11130]) is False
    assert any("no mammoth came" in e for e in handle.echoes)
    assert not any(put.startswith("join") for put in puts_of(handle))  # no guesses


# --- the Jolas (#515) -------------------------------------------------------

TO_MERKRESH = ";e start_script('bescort', ['jolas', 'merkresh']); wait_while{ running?('bescort') }"
TO_HARAJAAL = ";e start_script('bescort', ['jolas', 'harajaal']); wait_while{ running?('bescort') }"

JOLAS = MapDB(
    [
        {
            "id": 15253,
            "uid": [3155100],
            "title": ["[Sumilo Dock]"],
            "wayto": {"6542": TO_MERKRESH},
        },
        {
            "id": 6542,
            "uid": [3075323],
            "title": ["[Wharf End, Mer'Kresh]"],
            "wayto": {"15253": TO_HARAJAAL, "6541": "northwest"},
        },
        {"id": 6541, "uid": [3075322], "title": ["[Mer'Kresh, Wharfs]"]},
    ]
)


class JolasHandle(FakeHandle):
    """The dock's objects list "The Jolas" once it is in (`moored`), else
    the story ties it off; GO JOLAS lands on the deck (a compass frame);
    the crossing's story ties it off at the far dock; GO END or GO DOCK
    steps off with a compass frame. Lines captured 2026-10-10."""

    TIES_OFF = "The Jolas ties off to the Mer'Kresh docks!\n"
    CLIMB = "You climb onto the Jolas.\n"
    LANDS = "The captain barks the order to tie off the Jolas to the docks.\n"

    def __init__(self, uids, moored=True, arrives=True):
        super().__init__(uids)
        self.state.room_objs = (
            "You also see The Jolas, a slate board." if moored else ""
        )
        self.arrives = arrives
        self.answer = None
        self.story = []

    def put(self, command):
        super().put(command)
        if command == "go jolas":
            self.answer = [("", self.CLIMB), ("compass", "")]
            self.story = [self.LANDS]
        else:
            self.answer = None

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if streams is None:
            if self.answer is None:
                return super().get(timeout, streams)
            return self.answer.pop(0) if self.answer else None
        if not self.story and self.arrives and "Jolas" not in self.state.room_objs:
            self.state.room_objs = "You also see The Jolas, a slate board."
            return self.TIES_OFF
        return self.story.pop(0) if self.story else None


@pytest.fixture
def quick_jolas(monkeypatch):
    monkeypatch.setattr(rides, "JOLAS_ANSWER_SECONDS", 0.05)
    monkeypatch.setattr(rides, "JOLAS_WAIT_SECONDS", 0.3)
    monkeypatch.setattr(rides, "JOLAS_POLL_SECONDS", 0.05)


def test_the_jolas_is_a_ride_and_its_leave_is_the_far_docks():
    assert ride_of(TO_MERKRESH) == "jolas"
    assert JOLAS.graph[15253][6542]["seconds"] == RIDE_SECONDS


def test_walk_boards_the_jolas_to_merkresh_and_steps_off_by_go_end(quick_jolas):
    handle = JolasHandle(uids=[3075323, 3075322])
    handle.state.room_uid = 3155100
    assert walker.walk(handle, JOLAS, [6541], describe="the wharfs") is True
    assert puts_of(handle) == ["go jolas", "go end", "northwest"]
    assert any("aboard the Jolas" in e for e in handle.echoes)


def test_to_harajaal_it_steps_off_by_go_dock(quick_jolas):
    handle = JolasHandle(uids=[3155100])
    handle.state.room_uid = 3075323
    assert walker.walk(handle, JOLAS, [15253]) is True
    assert puts_of(handle) == ["go jolas", "go dock"]


def test_the_jolas_not_in_is_waited_for_said_once(quick_jolas):
    handle = JolasHandle(uids=[3075323], moored=False)
    handle.state.room_uid = 3155100
    assert walker.walk(handle, JOLAS, [6542]) is True
    assert puts_of(handle) == ["go jolas", "go end"]
    assert sum("the Jolas is not in" in e for e in handle.echoes) == 1


def test_a_jolas_that_never_comes_stops_the_walk(quick_jolas):
    handle = JolasHandle(uids=[], moored=False, arrives=False)
    handle.state.room_uid = 3155100
    assert walker.walk(handle, JOLAS, [6542]) is False
    assert any("no Jolas came" in e for e in handle.echoes)


# --- the Glaren Kweld grass (#519) -----------------------------------------

GRASS_TITLE = "[[Hara'jaal, Glaren Kweld]]"

# The community map's three grass rooms as it writes them: one CLIMB SLOPE
# from the slope's top to the rock, and no way back.
GRASS = MapDB(
    [
        {
            "id": 11410,
            "uid": [3140045],
            "title": ["[[Hara'jaal, Amo Potha Telga]]"],
            "wayto": {"11411": "south"},
        },
        {
            "id": 11411,
            "uid": [3141001],
            "title": [GRASS_TITLE],
            "wayto": {"11410": "north", "11412": "climb slope"},
        },
        {
            "id": 11412,
            "uid": [3141026],
            "title": [GRASS_TITLE],
            "wayto": {"11412": "west", "11416": "south"},
        },
        {
            "id": 11416,
            "uid": [3141027],
            "title": [GRASS_TITLE],
            "wayto": {"11412": "north", "11413": "go trail"},
        },
        {
            "id": 11413,
            "uid": [3144001],
            "title": ["[[Hara'jaal, Fal Daelfa]]"],
            "wayto": {"11416": "north"},
        },
    ]
)


class GrassHandle(FakeHandle):
    """The grass as the game had it on 2026-10-10: CLIMB SLOPE from the
    top (3141001) lands on a slope room (3141003), NORTHEAST runs one
    room at a time to the rock (3141026) and wraps to the slope rooms
    (3141002), SOUTH from the rock is the trail room (3141027). A room in
    `hostile` lists a poloh'izh, and a move there goes nowhere unless two
    RETREATs went first."""

    TOP, ROCK, TRAIL = 3141001, 3141026, 3141027
    ABOVE, ENCLAVE = 3140045, 3144001

    def __init__(self, uid, hostile=()):
        super().__init__([])
        self.hostile = set(hostile)
        self.retreats = 0
        self.lands = None
        self.place(uid)

    def place(self, uid):
        state = self.state
        state.room_uid = uid
        grass = self.TOP <= uid <= self.TRAIL
        state.room_title = "[Hara'jaal, Glaren Kweld]" if grass else "[Elsewhere]"
        state.room_objs = (
            "You also see a rock."
            if uid == self.ROCK
            else "You also see a steep slope."
            if uid in (3141002, 3141003)
            else ""
        )
        state.hostiles = {"1": "a poloh'izh"} if uid in self.hostile else {}

    def lead(self, command):
        uid = self.state.room_uid
        if command == "northeast" and 3141002 <= uid <= self.ROCK:
            return uid + 1 if uid < self.ROCK else 3141002
        return {
            "climb slope": {self.TOP: 3141003, 3141002: self.TOP, 3141003: self.TOP},
            "south": {self.ROCK: self.TRAIL, self.ABOVE: self.TOP},
            "north": {
                self.TRAIL: self.ROCK,
                self.TOP: self.ABOVE,
                self.ENCLAVE: self.TRAIL,
            },
            "go trail": {self.TRAIL: self.ENCLAVE},
            "look": {uid: uid},
        }.get(command, {}).get(uid)

    def put(self, command):
        super().put(command)
        if command == "retreat":
            self.retreats += 1
            return
        engaged = bool(self.state.hostiles) and self.retreats < 2
        self.retreats = 0
        self.lands = None if engaged else self.lead(command)

    def get(self, timeout=None, streams=("",)):
        if timeout == 0 or streams is not None or self.lands is None:
            return None
        self.place(self.lands)
        self.lands = None
        return ("compass", "")


def test_the_grass_is_crossed_by_bescorts_hara_polo_both_ways():
    down = GRASS.path(11410, {11413})
    up = GRASS.path(11413, {11410})
    assert ride_of(dict(down)[11412]) == "hara_polo"
    assert ride_of(dict(up)[11411]) == "hara_polo"


def test_into_the_grass_it_climbs_down_and_goes_northeast_to_the_rock():
    handle = GrassHandle(GrassHandle.ABOVE)
    assert walker.walk(handle, GRASS, [11413], describe="Fal Daelfa") is True
    assert puts_of(handle) == (
        ["south", "climb slope"] + ["northeast"] * 23 + ["look", "south", "go trail"]
    )
    assert handle.state.room_uid == GrassHandle.ENCLAVE


def test_out_of_the_grass_it_goes_northeast_to_a_slope_and_climbs_it():
    handle = GrassHandle(GrassHandle.ENCLAVE)
    assert walker.walk(handle, GRASS, [11410]) is True
    assert puts_of(handle) == ["north", "north", "northeast", "climb slope", "north"]


def test_a_walk_begun_lost_in_the_grass_goes_northeast_to_the_rock_first():
    # #519: every grass room shares a title, and two ;go2s from inside it
    # took a grass room for the trail room and stalled on GO TRAIL.
    handle = GrassHandle(3141022, hostile={3141022})
    assert walker.walk(handle, GRASS, [11413]) is True
    assert puts_of(handle) == [
        "retreat",
        "retreat",
        "northeast",
        "northeast",
        "northeast",
        "northeast",
        "south",
        "go trail",
    ]
    assert any("in the Glaren Kweld grass" in e for e in handle.echoes)


def test_no_rock_in_the_grass_stops_the_walk(monkeypatch):
    monkeypatch.setattr(rides, "GRASS_STEPS", 5)
    handle = GrassHandle(GrassHandle.TOP)
    assert walker.walk(handle, GRASS, [11413]) is False
    assert any("no rock in 5 rooms" in e for e in handle.echoes)


# --- the Estate Holder ring (#521) -----------------------------------------

# A long road (100 s an edge) from Chieftain Walk to the Far Gate, which
# Fang Cove's landing reaches in one step: the ring's 60 s wins.
RING_MAP = MapDB(
    [
        {
            "id": 1,
            "uid": [101],
            "title": ["[The Crossing, Chieftain Walk]"],
            "wayto": {"2": "east"},
            "timeto": {"2": 100},
        },
        {
            "id": 2,
            "uid": [102],
            "title": ["[Long Road]"],
            "wayto": {"3": "east"},
            "timeto": {"3": 100},
        },
        {"id": 3, "uid": [103], "title": ["[Far Gate]"], "wayto": {}},
        {
            "id": 8308,
            "uid": [9792003],
            "title": ["[Fang Cove, Fate's Fortune Lane]"],
            "wayto": {"3": "go arch"},
        },
    ]
)


class RingHandle(FakeHandle):
    """The ring as the game answered it (2026-10-10): STUDY lists the
    verbs charged; PUSH and PULL land with a compass frame like a step,
    or PUSH answers `refusal`."""

    def __init__(self, uids, charged=("PUSH", "PULL"), refusal=None):
        super().__init__(uids)
        self.state.name = "Lanival"
        self.charged = charged
        self.refusal = refusal
        self.story = []
        self.answer = None

    def put(self, command):
        super().put(command)
        self.answer = None
        if command.startswith("study my "):
            self.story = [
                f"[You are able to {verb} your copper band anytime.]\n"
                for verb in self.charged
            ]
        elif command.startswith("push my ") and self.refusal:
            self.answer = [("", self.refusal)]

    def get(self, timeout=None, streams=("",)):
        if timeout == 0:
            return None
        if streams is None:
            if self.answer is not None:
                return self.answer.pop(0) if self.answer else None
            return super().get(timeout, streams)
        return self.story.pop(0) if self.story else None


@pytest.fixture
def ringed(monkeypatch):
    monkeypatch.setattr(shortcuts, "ring_of", lambda state: "copper band")
    monkeypatch.setattr(shortcuts, "RING_STUDY_SECONDS", 0.05)


def test_a_long_walk_goes_by_the_ring_and_remembers_where_it_pushed(ringed):
    handle = RingHandle([9792003, 103])
    handle.state.room_uid = 101
    assert walker.walk(handle, RING_MAP, [3], describe="the Far Gate") is True
    assert puts_of(handle) == ["study my copper band", "push my copper band", "go arch"]
    assert shortcuts.ring_pushed_from(handle) == 1


def test_a_walk_the_ring_does_not_shorten_never_studies_it(ringed, monkeypatch):
    monkeypatch.setattr(shortcuts, "RING_SECONDS", 500.0)
    handle = RingHandle([102, 103])
    handle.state.room_uid = 101
    assert walker.walk(handle, RING_MAP, [3]) is True
    assert puts_of(handle) == ["east", "east"]


def test_no_ring_in_the_profile_walks(monkeypatch):
    monkeypatch.setattr(shortcuts, "ring_of", lambda state: "")
    handle = RingHandle([102, 103])
    handle.state.room_uid = 101
    assert walker.walk(handle, RING_MAP, [3]) is True
    assert puts_of(handle) == ["east", "east"]


def test_a_push_not_charged_walks_instead(ringed):
    handle = RingHandle([102, 103], charged=("PULL",))
    handle.state.room_uid = 101
    assert walker.walk(handle, RING_MAP, [3]) is True
    assert puts_of(handle) == ["study my copper band", "east", "east"]


class BeamHandle(RingHandle):
    """;moonbeam teleport stood in for: started, over at once, the room
    the beam's when it `goes`."""

    def __init__(self, uids, goes=True):
        super().__init__(uids)
        self.goes, self.started = goes, []

    def run(self, name, args=()):
        self.started.append((name, list(args)))
        if self.goes:
            self.state.room_uid = 103
        return True

    def is_running(self, name):
        return False

    def kill(self, name):
        pass


def beam_at(room, ends_in_minutes):
    import time

    from client.game import moonbeam

    now = time.time()
    moonbeam.record(
        "Lanival",
        {"moon": "xibar", "room": room, "at": now, "ends": now + ends_in_minutes * 60},
    )


def test_a_beam_on_record_takes_the_walk_ahead_of_the_ring(ringed):
    # The operator, 2026-10-11: "If he uses moonbeams he doesn't need to
    # rely on a ring with a one hour timer". The beam's 90 s beat the
    # road's 200; the ring is never studied.
    beam_at(3, 60)
    handle = BeamHandle([])
    handle.state.room_uid = 101
    assert walker.walk(handle, RING_MAP, [3]) is True
    assert handle.started == [("moonbeam", ["teleport"])]
    assert puts_of(handle) == []


def test_a_teleport_that_does_not_go_walks_on_foot(monkeypatch):
    monkeypatch.setattr(shortcuts, "ring_of", lambda state: "")
    beam_at(3, 60)
    handle = BeamHandle([102, 103], goes=False)
    handle.state.room_uid = 101
    assert walker.walk(handle, RING_MAP, [3]) is True
    assert handle.started == [("moonbeam", ["teleport"])]
    assert puts_of(handle) == ["east", "east"]
    assert any("the moonbeam did not take you" in e for e in handle.echoes)


def test_a_beam_past_its_moons_setting_is_never_planned(monkeypatch):
    from client.game import moonbeam

    monkeypatch.setattr(shortcuts, "ring_of", lambda state: "")
    beam_at(3, moonbeam.TELEPORT_MARGIN - 1)
    handle = BeamHandle([102, 103])
    handle.state.room_uid = 101
    assert walker.walk(handle, RING_MAP, [3]) is True
    assert handle.started == []
    # A record from before `ends` was kept: a moon's whole time up.
    assert moonbeam.usable({"room": 3, "at": 1000.0}, 1000.0 + 60)
    assert not moonbeam.usable({"room": 3, "at": 1000.0}, 1000.0 + 176 * 60)


# --- an astral crossing (#516) ---------------------------------------------

# The Crossing's street and an island the map reaches only from Besoge's
# shard (6991): 2026-10-11, "no walkable path" from the Crossing to
# Hara'jaal, where ;astral besoge reaches Mer'Kresh and the Jolas.
ISLAND = MapDB(
    [
        {"id": 1, "uid": [101], "title": ["[The Crossing, Street]"], "wayto": {}},
        {
            "id": 6991,
            "uid": [6991],
            "title": ["[Caress-of-the-Moons Manor, Hall]"],
            "wayto": {"7": "go door"},
        },
        {"id": 7, "uid": [107], "title": ["[Wharf End]"], "wayto": {}},
    ]
)


class AstralHandle(BeamHandle):
    def run(self, name, args=()):
        self.started.append((name, list(args)))
        if self.goes:
            self.state.room_uid = 6991
        return True


@pytest.fixture
def mage(monkeypatch):
    from client.game import astral, guild

    monkeypatch.setattr(shortcuts, "ring_of", lambda state: "")
    monkeypatch.setattr(guild, "snapshot_circle", lambda name: 200)
    astral.remember("Lanival", {"besoge", "rolagi"})


def test_no_way_on_foot_crosses_the_astral_plane_to_the_learned_shard(mage):
    handle = AstralHandle([107])
    handle.state.room_uid = 101
    assert walker.walk(handle, ISLAND, [7]) is True
    assert handle.started == [("astral", ["besoge"])]
    assert puts_of(handle) == ["go door"]


class ShopHandle(AstralHandle):
    """A shop magic will not form in (Chabalu's Exotics, 2026-10-11): the
    crossing fails there and goes from the street outside."""

    def run(self, name, args=()):
        self.started.append((name, list(args)))
        if self.state.room_uid == 102:  # the street
            self.state.room_uid = 6991
        return True


def test_a_crossing_refused_in_a_room_steps_out_and_crosses_from_the_next(mage):
    # 2026-10-11: "Something in the area interferes with your spell
    # preparations." in Chabalu's Exotics, and three shards were tried
    # from it one after another before the walk gave up.
    shop = MapDB(
        [
            {
                "id": 1,
                "uid": [101],
                "title": ["[Chabalu's Exotics]"],
                "wayto": {"2": "out"},
            },
            {"id": 2, "uid": [102], "title": ["[Ratha, Street]"], "wayto": {}},
            {
                "id": 6991,
                "uid": [6991],
                "title": ["[Caress-of-the-Moons Manor, Hall]"],
                "wayto": {"7": "go door"},
            },
            {"id": 7, "uid": [107], "title": ["[Wharf End]"], "wayto": {}},
        ]
    )
    handle = ShopHandle([102, 107])
    handle.state.room_uid = 101
    handle.state.compass = ["out"]
    assert walker.walk(handle, shop, [7]) is True
    assert handle.started == [("astral", ["besoge"]), ("astral", ["besoge"])]
    assert puts_of(handle) == ["out", "go door"]


class PlaneHandle(AstralHandle):
    """A crossing that stops at a pillar `stops` times before it lands:
    the game sends no uid in the plane, so the last one stays."""

    def __init__(self, uids, stops):
        super().__init__(uids)
        self.stops = stops

    def run(self, name, args=()):
        self.started.append((name, list(args)))
        if self.stops:
            self.stops -= 1
            self.state.room_title = "[Astral Plane, Pillar of Fortune]"
        else:
            self.state.room_title = "[Caress-of-the-Moons Manor, Hall]"
            self.state.room_uid = 6991
        return True


def test_a_crossing_stopped_in_the_plane_goes_on_from_there(mage):
    # 2026-10-12 (#528): a crossing stopped at the Pillar of Fortune and
    # the walk, reading the stale uid as Reshalia Trade Road, sent `east`
    # and the ring's PUSH from the pillar.
    handle = PlaneHandle([107], stops=1)
    handle.state.room_uid = 101
    assert walker.walk(handle, ISLAND, [7]) is True
    assert handle.started == [("astral", ["besoge"]), ("astral", ["besoge"])]
    assert puts_of(handle) == ["go door"]
    # Left there twice: the walk stops, nothing sent on foot.
    stuck = PlaneHandle([107], stops=2)
    stuck.state.room_uid = 101
    assert walker.walk(stuck, ISLAND, [7]) is False
    assert puts_of(stuck) == []
    assert any(";astral besoge finishes the crossing" in e for e in stuck.echoes)
    assert walker.locate(ISLAND, stuck.state) is None


def test_below_the_100th_circle_or_a_shard_not_learned_there_is_no_crossing(
    mage, monkeypatch
):
    from client.game import astral, guild

    handle = AstralHandle([107])
    handle.state.room_uid = 101
    monkeypatch.setattr(guild, "snapshot_circle", lambda name: 99)
    assert walker.walk(handle, ISLAND, [7]) is False
    monkeypatch.setattr(guild, "snapshot_circle", lambda name: 200)
    astral.remember("Lanival", {"rolagi"}, replace=True)
    assert walker.walk(handle, ISLAND, [7]) is False
    assert handle.started == []
    assert any("no walkable path" in e for e in handle.echoes)


def test_a_push_refused_indoors_walks_instead(ringed):
    handle = RingHandle([102, 103], refusal="You can't do that here.\n")
    handle.state.room_uid = 101
    assert walker.walk(handle, RING_MAP, [3]) is True
    assert puts_of(handle) == [
        "study my copper band",
        "push my copper band",
        "east",
        "east",
    ]


def test_a_pull_from_fang_cove_returns_to_the_room_of_the_push(ringed):
    handle = RingHandle([101, 102])
    handle.state.room_uid = 9792003
    shortcuts.ring_pushed_from(handle, 1)
    assert walker.walk(handle, RING_MAP, [2]) is True
    assert puts_of(handle) == ["study my copper band", "pull my copper band", "east"]
    assert shortcuts.ring_pushed_from(handle) is None  # spent


def test_after_a_push_no_exit_portal_is_planned(ringed):
    # Fang Cove's exit returns you to the town you entered by; a PUSH is
    # no town, so the walk on from the landing never counts on a portal.
    planned = []

    class Spy(MapDB):
        def path(self, start, goals, **plan):
            planned.append((start, plan.get("portal_town")))
            return super().path(start, goals, **plan)

    db = Spy([dict(room) for room in RING_MAP.rooms.values()])
    handle = RingHandle([9792003, 103])
    handle.state.room_uid = 101
    assert walker.walk(handle, db, [3]) is True
    assert (8308, "(the ring)") in planned


def test_the_entry_town_outlives_a_session_restart():
    # #523: the session's state is gone after a restart, and an exit
    # planned for the Crossing landed in Ratha. The town is kept on disk
    # per character too.
    before = FakeHandle(uids=[])
    before.state.name = "Lanival"
    walker.fang_cove_entry(before, "Crossing")
    after = FakeHandle(uids=[])  # a new session: a fresh parser state
    after.state.name = "Lanival"
    assert walker.fang_cove_entry(after) == "Crossing"
    other = FakeHandle(uids=[])
    other.state.name = "Sable"
    assert walker.fang_cove_entry(other) is None


def test_an_exit_that_lands_in_another_town_records_that_town():
    # The exit knows the town better than any record: the room it sets
    # you down in holds that town's meeting portal, which names it.
    exit_ = ";e UserVars.premiumPortal = nil;move 'go portal'"
    entry = ";e UserVars.premiumPortal = 'Riverhaven';move 'go meeting portal'"

    def back_to(town):
        return f";e unless UserVars.premiumPortal == '{town}' then nil else 0.2 end"

    cove = MapDB(
        [
            {
                "id": 8308,
                "uid": [9000],
                "title": ["[Fang Cove, Fate's Fortune Lane]"],
                "wayto": {"932": exit_, "389": exit_},
                "timeto": {"932": back_to("Crossing"), "389": back_to("Riverhaven")},
            },
            {
                "id": 932,
                "uid": [10171],
                "title": ["[The Strand, Sandy Path]"],
                "wayto": {"1900": "northwest"},
            },
            {
                "id": 389,
                "uid": [1010101],
                "title": ["[Riverhaven, Town Square]"],
                "wayto": {"932": "south", "8308": entry},
            },
            {"id": 1900, "uid": [19104], "title": ["[Provincial Bank, Teller]"]},
        ]
    )
    handle = FakeHandle(uids=[1010101, 10171, 19104])
    handle.state.name = "Lanival"
    handle.state.room_uid = 9000
    assert walker.walk(handle, cove, [1900], describe="the bank") is True
    assert walker.fang_cove_entry(handle) == "Riverhaven"
    assert any("Fang Cove's exit returns you to Riverhaven" in e for e in handle.echoes)


# --- the rivers' swims ------------------------------------------------------

MARSH_SWIM = (
    ";e if Script.exists?('bescort') then start_script('bescort', "
    "['faldesu', 'haven']);wait_while{running?('bescort')}; else "
    "fput 'dive river';pause;waitrt?;fput 'swim n' end"
)
SEGOLTHA_NORTH = (
    ";e start_script('bescort', ['segoltha', 'north']);wait_while{running?('bescort')};"
)


class RiverHandle(FakeHandle):
    """A river as a table: `moves[(uid, command)]` is the (uid, compass)
    a command lands in, with a compass frame; a command the table lacks
    goes nowhere (no frame)."""

    def __init__(self, uid, compass, moves, athletics):
        super().__init__([])
        self.moves = moves
        self.lands = None
        self.state.room_uid = uid
        self.state.compass = list(compass)
        self.state.experience = {"Athletics": {"rank": athletics}}

    def put(self, command):
        super().put(command)
        self.lands = self.moves.get((self.state.room_uid, command))

    def get(self, timeout=None, streams=("",)):
        if timeout == 0 or streams is not None or self.lands is None:
            return None
        self.state.room_uid, compass = self.lands
        self.state.compass = list(compass)
        self.lands = None
        return ("compass", " ".join(compass))


FALDESU = MapDB(
    [
        {
            "id": 1375,
            "uid": [1200030],
            "title": ["[The Marsh, Stone Road]"],
            "wayto": {"473": MARSH_SWIM},
        },
        {
            "id": 473,
            "uid": [1012035],
            "title": ["[Riverhaven, Stone Bridge]"],
            "wayto": {},
        },
    ]
)
# The Marsh to Riverhaven as bescort strokes it: north while north is
# open, northwest while east is, northeast while north is, CLIMB BRIDGE.
FALDESU_STROKES = {
    (1200030, "dive river"): (9001, ["n"]),
    (9001, "north"): (9002, ["e", "nw"]),
    (9002, "northwest"): (9003, ["n", "ne"]),
    (9003, "northeast"): (9004, ["s"]),
    (9004, "climb bridge"): (1012035, ["n", "s"]),
}


def test_the_swim_is_planned_for_a_strong_swimmer_and_the_ferry_for_the_rest():
    ferry = ";e start_script('bescort', ['faldesu', 'haven']);wait_while{running?('bescort')};"
    db = MapDB(
        [
            {"id": 1, "uid": [1], "wayto": {"2": "west", "3": "east"}},
            {"id": 2, "uid": [2], "wayto": {"4": ferry}},
            {"id": 3, "uid": [3], "wayto": {"4": MARSH_SWIM}},
            {"id": 4, "uid": [4], "wayto": {}},
        ]
    )
    assert [c for _, c in db.path(1, {4}, ranks={"Athletics": 1201})][-1] == MARSH_SWIM
    assert [c for _, c in db.path(1, {4}, ranks={"Athletics": 200})][-1] == ferry


def test_the_faldesu_is_swum_bescorts_way_and_climbed_out_of_by_the_bridge():
    handle = RiverHandle(1200030, ["s", "n"], FALDESU_STROKES, athletics=1201)
    assert walker.walk(handle, FALDESU, [473], describe="Riverhaven") is True
    assert puts_of(handle) == [
        "dive river",
        "north",
        "northwest",
        "northeast",
        "climb bridge",
    ]


def test_a_weak_swimmer_is_never_sent_into_the_faldesu():
    handle = RiverHandle(1200030, ["s", "n"], FALDESU_STROKES, athletics=150)
    assert walker.walk(handle, FALDESU, [473]) is False
    assert puts_of(handle) == []
    assert any("Athletics 300" in e for e in handle.echoes)


def test_the_segoltha_is_swum_north_from_the_wreck_to_the_bank():
    db = MapDB(
        [
            {
                "id": 19373,
                "uid": [241538],
                "title": ["[Fisherman's Trail, Near the Wreck]"],
                "wayto": {"19457": SEGOLTHA_NORTH, "922": SEGOLTHA_NORTH},
            },
            {
                "id": 19457,
                "uid": [241503],
                "title": ["[Segoltha River, North Bank]"],
                "wayto": {},
            },
            {
                "id": 922,
                "uid": [10124],
                "title": ["[The Crossing, Haven's End]"],
                "wayto": {},
            },
        ]
    )
    # Pinned against a bank once (two ways out: WEST frees), then north
    # to the north bank, which lists no ways while the swim lands there.
    strokes = {
        (241538, "north"): (8001, ["n", "w"]),
        (8001, "west"): (8002, ["n", "e", "w"]),
        (8002, "north"): (241503, []),
        (241503, "look"): (241503, ["n", "s"]),
    }
    handle = RiverHandle(241538, ["n", "e", "w"], strokes, athletics=1201)
    assert walker.walk(handle, db, [19457]) is True
    assert puts_of(handle) == ["north", "west", "north", "look"]
    # Haven's End is no landing of the swim: that edge is never planned.
    assert db.path(19373, {922}, ranks={"Athletics": 1201}) is None


def test_a_swimmer_the_current_drags_onto_the_north_bank_has_landed():
    # "The current drags you east." onto 15888, two ways out: the
    # pinned-swimmer WEST sent the character back into the river, and
    # the drag brought them back, until ;go2 was stopped.
    db = MapDB(
        [
            {
                "id": 19373,
                "uid": [241538],
                "title": ["[Fisherman's Trail, Near the Wreck]"],
                "wayto": {"15888": SEGOLTHA_NORTH},
            },
            {
                "id": 15888,
                "uid": [241522],
                "title": ["[Segoltha River, North Bank]"],
                "wayto": {},
            },
        ]
    )
    strokes = {
        (241538, "north"): (8001, ["n", "e", "w"]),
        (8001, "north"): (241522, ["e", "w"]),
        (241522, "west"): (8001, ["n", "e", "w"]),
        (241522, "look"): (241522, ["e", "w"]),
    }
    handle = RiverHandle(241538, ["n", "e", "w"], strokes, athletics=1201)
    assert walker.walk(handle, db, [15888]) is True
    assert puts_of(handle) == ["north", "north", "look"]


class WaitOnceRiver(RiverHandle):
    """The river, but the first stroke north from `wait_at` lands inside
    the last one's roundtime: "...wait 1 seconds."."""

    def __init__(self, *args, wait_at, **kwargs):
        super().__init__(*args, **kwargs)
        self.wait_at = wait_at
        self.waited = False

    def put(self, command):
        super().put(command)
        if (
            command == "north"
            and self.state.room_uid == self.wait_at
            and not self.waited
        ):
            self.waited = True
            self.lands = "wait"

    def get(self, timeout=None, streams=("",)):
        if streams is None and self.lands == "wait":
            self.lands = None
            return ("", "...wait 1 seconds.\n")
        return super().get(timeout, streams)


def test_a_stroke_sent_inside_its_roundtime_is_sent_again():
    # 2026-10-11 in the Faldesu: "...wait 1 seconds." stopped the swim
    # three strokes out, the character left treading water mid-river.
    handle = WaitOnceRiver(
        1200030, ["s", "n"], FALDESU_STROKES, athletics=1201, wait_at=9001
    )
    assert walker.walk(handle, FALDESU, [473]) is True
    assert puts_of(handle) == [
        "dive river",
        "north",
        "north",
        "northwest",
        "northeast",
        "climb bridge",
    ]


# The Hibarnhvidar–Ain Ghazal ferry (#555): bescort's ferry1 and its
# wordings (take_ain_ghazal_ferry), not yet captured.
FERRY1 = (
    ";e start_script('bescort', ['ferry1', 'hibarnhvidar']);"
    "wait_while{running?('bescort')};"
)
AIN_GHAZAL = MapDB(
    [
        {
            "id": 3986,
            "uid": [4122309],
            "title": ["[Haalikshal Highway, Ferry Dock]"],
            "wayto": {"11027": FERRY1},
        },
        {
            "id": 11027,
            "uid": [4122306],
            "title": ["[Ain Ghazal, Ferry Dock]"],
            "wayto": {},
        },
    ]
)


class AinGhazalFerry(FerryHandle):
    # No boat at Hibarnhvidar's dock, captured 2026-10-16 17:21: the
    # walker called it unknown and stopped the caravan's crossing.
    AWAY = "What were you referring to?\n"
    ARRIVES = (
        "The Evening Star comes to an easy landing at the dock and the crew "
        "quickly begin to unload the supplies they brought across the river while "
        "the passengers make their way off as best they can.\n"
    )
    FEE = "You hand him your dokoras and climb aboard.\n"
    LANDS = "You come to a very soft stop.\n"


def test_the_ain_ghazal_ferry_is_ridden_like_alfrens(quick_ferry):
    assert ride_of(FERRY1) == "ferry1" and walkable(FERRY1)
    handle = AinGhazalFerry(uids=[4122306], answers=["away", "aboard"])
    handle.state.room_uid = 4122309
    assert walker.walk(handle, AIN_GHAZAL, [11027], describe="Ain Ghazal") is True
    assert puts_of(handle) == ["go ferry", "go ferry", "go dock"]


BRAMBLES = MapDB(
    [
        {"id": 3631, "uid": [1230001], "title": ["[Therenborough Road]"],
         "wayto": {"3632": ";e fput 'west';waitfor 'Just when it seems you will never reach'"}},
        {"id": 3632, "uid": [1230002], "title": ["[Ker'Leor, Deep Forest Path]"],
         "wayto": {}},
    ]
)  # fmt: skip


class PassageHandle(FakeHandle):
    """Ker'Leor's bramble passage (2026-10-18): WEST lands first in Dusty
    Road (a room the map does not know), and the passage ends two minutes
    on with its own line, the edge's room arriving just after it (the
    walk east, 05:21 that day, checked on the line and read Dusty Road)."""

    END = (
        "Just when it seems you will never reach the end of the road, you trek"
        " through a patch of brush to your destination...\n"
    )
    TITLES = {
        1230061: "[Therenborough, Dusty Road]",
        1230002: "[Ker'Leor, Deep Forest Path]",
    }

    def __init__(self):
        super().__init__(uids=[1230061, 1230002])
        self.state.room_uid = 1230001
        self.ended = False

    def get(self, timeout=None, streams=("",)):
        if streams == ("",) and timeout != 0 and not self.ended:
            if self.state.room_uid == 1230061:
                self.ended = True
                return self.END
        item = super().get(timeout, streams)
        self.state.room_title = self.TITLES.get(self.state.room_uid)
        return item


def test_a_passage_is_walked_to_its_end_before_the_arrival_check():
    handle = PassageHandle()
    assert walker.walk(handle, BRAMBLES, [3632]) is True
    assert puts_of(handle) == ["west"]
    assert not any("off course" in echo for echo in handle.echoes)
