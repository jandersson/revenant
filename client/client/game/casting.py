"""Every cast a script makes: self-cast buffs kept up, the training casts
that climb a magic skill, and the targeted spells cast at the prey
(`debilitation`, `targeted`, cast_targeted) — PREPARE, CAST, the mana
ramp and DISCERN shared by them all. The cast helpers ;hunt grew on 2026-09-12,
shared so ;athletics can fill its award-timer waits the same way
(dr-scripts casts buffs around its climbs, #177).

cast_buffs() casts every profile buff that is not running (PREPARE,
wait for the pattern, CAST — a name the game does not parse, "You have
no idea how to cast that spell." to "prepare hands of justice", is
prepared again by the abbreviation ;sheet recorded off SPELLS, "hoj",
2026-09-26, #320, and by the abbreviation first for the rest of the
run) and, for the magic skills the profile names in `train_casting`,
recasts buffs between actions while mana holds, starting one step
under DISCERN's estimate and feeding more each time up to it until a
cast fails or a PREPARE warns of strain, then holding one step under; a
strained PREPARE is released uncast and prepared a step lower in the
same turn, since every strained one collapsed at its CAST (#570) — at
most one training cast per the profile's `cast_gap`
seconds (60 by default: at 20 the first badger fight was seven swings
to the badger's 42 in four minutes, a cambrinth cycle being eight
commands, 2026-09-14, #189). Each skill is trained by the first buff
DISCERN says uses it ("It requires the Augmentation skill to cast
effectively.", remembered across runs in spell_skills_path()), and each
cast goes to the named skill with the emptiest pool below lock — the
weapon rotation's rule: one skill named used to take every ramped cast
while the others learned only from minimum-mana recasts (#374). The
Spells window (state.active_spells, client/engine/xml_data.py) says
when a buff has run out; a session whose parser predates that state
recasts on BUFF_MINUTES instead.

Captured 2026-09-12 with Heroic Strength on a circle-1 Paladin: "You
begin chanting a prayer to invoke the Heroic Strength spell." / "You
gesture." / "The spell takes effect, the invisible flame of your soul
intertwining with your flesh." — and, recast while running, "Your
soul and body intertwine tighter, the bond renewed by the spell."; 5
mana "barely backfires" at that circle, so the ramp starts at the
minimum and climbs by MANA_STEP. The failure wordings are assumptions
until captured. Callers pass their own ask() (client/game/probe.py
with their collection windows) and a report(what, answer) for an
answer outside the tables.

held_cast() casts a buff for its effect at the most mana it holds, a
spell's power being its mana (#573): DISCERN's estimate the first time,
HELD_STEP lower at once after a strain warning (released uncast) or a
failed CAST, and the mana that took kept beside the DISCERN answer as
the character's measure, since room mana or nerve damage can hold a
caster under DISCERN's figure.

Cambrinth rides the training cast when the profile names a piece
(`cambrinth`, a held noun such as "flake", and `cambrinth_mana`, the
mana per charge — the piece's capacity): GET it, CHARGE it (the charge
is what trains Arcana: Elanthipedia's Cambrinth and Arcana pages, and
one mana on a 1-capacity flake moved Arcana 1.00 to 1.36 on
2026-09-14), PREPARE, INVOKE it so the stored mana feeds the cast
instead of decaying, CAST, stow it. Captured on Cecil's round
cambrinth flake, 2026-09-14: "You are able to channel all the energy
into the flake. / The cambrinth flake absorbs all of the energy."; a
full piece "is already holding as much power as you could possibly
charge it with. / Your harnessed energy dissipates uselessly."; a piece
that outranks the skill (the 32-capacity armband at Arcana 1) "You
fail to channel any of the energy into the armband."; a worn piece
"Try though you may, you find it too clumsy to charge the cambrinth
armband while wearing it."; INVOKE "You reach for its center and forge
a magical link to it, readying all of its mana for your use." (a piece
worn again since the charge refuses it the same way and comes off for
it); the cast
"Your cambrinth flake emits a loud *snap* as it discharges all its
power to aid your spell." Herilo's Artifacts sells the pieces by
capacity; only the 1- and 5-mana ones work at 0 ranks.

A debilitation spell (the profile's `debilitation`, "Stun Foe" for a
Paladin) is cast at the prey the same way — cast_targeted(), with a
mana ramp of its own — and takes turns with the training cast when
both are due, so a swing never carries two casts; the caller passes
the target. Debilitation "is trained in combat, by casting spells on
enemies" (Elanthipedia: Debilitation skill). Captured 2026-09-14 at
minimum mana on a striped badger: "You gesture at a striped badger. /
A stream of dull golden light jumps from you to a striped badger,
which warps into a spiraling force as it slams into it! / You also
see a striped badger that appears stunned." — the wiki's "brilliant
stream of pure white light" is the line at more mana; the resist and
failure wordings are still to capture (#192).

The profile's `targeted` slot is the same cast for Targeted Magic:
an attack spell ("Footman's Strike" for a Paladin, which "draws on the
caster's melee weapon in hand as a focus for the spell ... Holding a
missile weapon or being unarmed causes the spell to fail" —
Elanthipedia: Footman's Strike) cast at the prey while Targeted Magic
sits below lock, so only in the fight with the weapon drawn.
TARGETED_SLOTS maps each slot to the skill it trains, targeted_due()
and cast_targeted() serve both, and next_cast() says whose turn it is
before a swing — the buff training cast and the targeted slots in
rotation, one cast per swing at most. Footman's Strike's cast line is
the wiki's "You gesture at <target> with your <weapon>." until
captured; the hit, resist and unarmed wordings are still to capture
(#200). A spell the character lacks the ranks for answers the cast
with "Currently lacking the skill to complete the pattern, your spell
fails completely." (captured 2026-09-18: Footman's Strike, a basic
spell, at Targeted Magic 1 — the wiki puts a basic spell at around 20
ranks to cast at minimum mana), which cast_once() returns as
"lacking": the spell is off for the run, its rank named, no mana
step. Before a run's first cast of each targeted slot, discern_slots()
DISCERNs the spell (8 seconds of roundtime, no mana; Elanthipedia:
Discern command) and turns the slot off on "You don't think you are
able to cast this spell" before any PREPARE is spent, and reads the
estimate — "The spell requires at minimum 1 mana streams and you
think you can reinforce it with 2 more, for a total of 3 streams."
(captured 2026-09-20) — as the ramp's ceiling: no cast climbs past
the game's own idea of this caster's most, the training buffs' ramps
included (they are DISCERNed too), after five backfires in one evening
had each left a nerve wound (#202). Each ramp starts one MANA_STEP
under that estimate rather than at the minimum, and a buff's ramp
counts streams — the prepared mana plus the cambrinth charge invoked
into the cast — since the estimate counts them too: every run climbed
from the minimum for a dozen casts, and 18 prepared with the anklet's
12 backfired under an estimate of 28 (2026-09-28, #375; Elanthipedia,
Magic 3.0: "Larger casts of spells are rewarded by a net increase in
experience over several smaller casts"). A buff whose DISCERN
minimum plus the charge passes its ramp casts without the piece, and
a backfire at the minimum with the charge invoked keeps the buff and
drops the piece from its casts: Hands of Justice (minimum 5, total 12)
backfired with the anklet's 12 and left Utility untrained (2026-09-29,
#390). Captured 2026-09-18
on Footman's Strike at Targeted Magic 1: the spell's description, then
"This is a targeted spell, which must be TARGETed at a specific
opponent. ... To begin to be able to cast this spell, you will need to
reach the rank of a promising novice. ... It requires the Targeted
Magic skill to cast effectively.", then "You don't think you are able
to cast this spell." and "Roundtime: 13 sec." — rank_floor() reads the
title (a promising novice is ranks 10 to 19, Elanthipedia: Experience)
so the echo names the ranks the spell wants.

A cast never idles (#203). PREPARE is answered during weapon roundtime
(every chant in the 2026-09-18 log landed one to nine seconds before
the swing's roundtime ended), so cast_once() takes a `filler`: after
PREPARE (and, for the `targeted` slot, TARGET <prey>) the caller's
swing goes out while the pattern forms, then what is left of
PREPARE_SECONDS is collected for the ready line, then CAST — the way
dr-scripts' combat-trainer runs its spell process beside its attacks.
A filler that reports the foe down RELEASEs a pattern aimed at it
instead of casting at nothing ("released"). The targeted slot's flow
is DISCERN's: PREPARE, TARGET (the wiki's "You begin to weave mana
lines into a target pattern around <target>." / "Your formation of a
targeting pattern around <target> has completed." until captured),
CAST with no argument (Elanthipedia: Target command).
"""

import json
import os
import re
import time
from pathlib import Path
from time import monotonic


from client.game import probe
from client.game.act import whole_answer
from client.game.probe import classify

clock = monotonic  # tests replace it (#501)

MIND_LOCK = 34
PREPARE_SECONDS = 8  # from "begin chanting" to a castable pattern
# A swing's roundtime: a pattern with less than this left is not swung
# into again (the badger fights' PUNCH/KICK/ELBOW and BOB run 3-5 s).
SWING_SECONDS = 4
BUFF_MINUTES = 10  # the wiki's shortest duration for the intro buffs
PREPARE_OUTCOMES = (
    # A room where magic will not form (the Paladins' guild library,
    # captured 2026-09-26 and 2026-10-04): "Something in the area
    # interferes with your spell preparations." The room's doing, not the
    # spell's — never off for the run (2026-10-04: Heroic Strength went
    # off for a whole hunt because the hunt buffed in the library).
    ("blocked", ("interferes with your spell",)),
    (
        "failed",
        (
            "don't know",
            "unable to",
            "can't prepare",
            "cannot prepare",
            "no such",
            # Captured 2026-09-26: a name the game does not parse ("prepare
            # hands of justice" — the abbreviation, hoj, prepares).
            "no idea how to cast",
        ),
    ),
    # Too much mana asked for: the pattern is prepared but may not cast.
    # "have to strain" is the wiki's Prepare page wording; the game's,
    # captured 2026-10-04 (Riphik's Gauge Flow at 98, #474): "You feel
    # intense strain as you try to manipulate the mana streams to form
    # this pattern, and you are not certain that you will have enough
    # mental stamina to complete it."
    (
        "strain",
        ("have to strain", "intense strain", "enough mental stamina to complete"),
    ),
    # A pattern from an earlier PREPARE is still held ("You have already
    # fully prepared the Stun Foe spell!", captured 2026-09-20 after a
    # cast at a corpse, #252): RELEASE it and prepare again.
    ("held", ("already fully prepared",)),
    ("ok", ("you begin", "gathering energy", "prepar")),
)
# A CAST sent while stunned (the ogres' swarm, 2026-10-09, #498): nothing
# went out and the pattern is still held — the stun is waited out and
# the CAST sent again, as the hunt's swing reader does since #336.
STILL_STUNNED = ("you are still stunned",)
STUN_WAIT = 20  # seconds a cast (or ;hunt's swing) waits for a stun to pass
STUN_POLL = 0.5
STUN_CASTS = 3  # CASTs a stun can answer before the pattern is let go

CAST_OUTCOMES = (
    ("stunned", STILL_STUNNED),
    # The foe died under the filler swing ("The striped badger is already
    # dead, so that's a bit pointless.", captured 2026-09-20, #252; "Your
    # target pattern dissipates because the small grendel is dead, but
    # the main spell remains intact.", captured 2026-09-23 at the
    # vineyard): the spell stays held, so it is RELEASEd.
    # "You can't cast that at yourself!" (captured 2026-09-23 15:46): the
    # targeted spell's pattern was gone with the grendel and the CAST
    # went at the caster — the spell stays held, so it is RELEASEd too.
    (
        "corpse",
        ("already dead", "target pattern dissipates", "can't cast that at yourself"),
    ),
    # The spell's own skill is short of the spell (captured 2026-09-18,
    # Footman's Strike at Targeted Magic 1, #202): no mana will help.
    ("lacking", ("lacking the skill to complete the pattern",)),
    # "You don't have a spell prepared!" (captured 2026-09-23 16:00): the
    # CAST went out with nothing held — the pattern had gone with the
    # foe — so nothing to release, the cast simply did not happen.
    (
        "failed",
        (
            "pattern collapses",
            "backfire",
            "not enough mana",
            "nothing to cast",
            "don't have a spell prepared",
            # After "You gesture." (captured 2026-10-04, #474): "You
            # strain, but are too mentally fatigued to finish the
            # pattern, and it slips away." — read as a cast until then.
            "too mentally fatigued",
        ),
    ),
    (
        "ok",
        (
            "takes effect",
            "renewed",
            "you gesture",
            "slams into",
            # Hands of Justice's cast, captured 2026-09-26 (#320): "You
            # clasp your hands together and chant a brief prayer for
            # Chadatru's divine guidance."
            "clasp your hands together",
        ),
    ),
)
# Training casts: Elanthipedia's magic category — "fewer but larger
# spellcasts are more efficient in terms of experience" — so the mana
# fed starts a step under DISCERN's estimate (the minimum without one)
# and grows by MANA_STEP each cast up to it, until the strain warning
# or a failed cast, then holds one step under (#375).
MANA_STEP = 2  # 5 backfired on a circle-1 Paladin (2026-09-12)
# Cambrinth answers, failures before successes: a full piece's answer
# still says "channel all the energy" on its first line.
GET_OUTCOMES = (
    ("missing", ("what were you referring", "could not find", "referring to")),
    ("ok", ("you get", "already holding", "in your hand")),
)
# REMOVE of a piece that is not worn — it was in the sack after a death
# and a raising (captured 2026-09-20 in the badgers' room): "Remove
# what?" — so the piece is GOT instead, and worn back afterwards as
# the profile says.
NOT_WORN = ("remove what",)
# An INVOKE of a worn piece (captured 2026-10-04 on Cecil's anklet): "Try
# though you may, you find it too clumsy to invoke the cambrinth anklet
# while wearing it."
INVOKE_WORN = ("too clumsy to invoke",)
CHARGE_OUTCOMES = (
    # The same room (captured 2026-10-04 in the Paladins' guild library):
    # "Something in the area is interfering with your magical senses."
    ("blocked", ("interfering with your magical senses",)),
    ("worn", ("too clumsy",)),
    # The piece is neither held nor worn — in a container (captured
    # 2026-09-20): "You'll have to hold it, set it on the ground, or
    # put it on something first."
    ("unheld", ("have to hold it",)),
    ("full", ("already holding as much power", "dissipates uselessly")),
    ("failed", ("fail to channel any",)),
    ("ok", ("absorbs all of the energy", "channel all the energy", "absorbs")),
)
# DISCERN <spell> before a targeted slot's first cast of a run (#202):
# the refusal is the wiki's (Talk:Regenerate), the estimate the Discern
# command page's, both until captured.
DISCERN_OUTCOMES = (
    ("unable", ("don't think you are able",)),
    ("unknown", ("don't know", "no such spell", "what spell")),
    ("ok", ("mana streams", "weave at most")),
)
# DISCERN costs 7-13 seconds of roundtime and its estimate moves only
# with the ranks: an "ok" answer is served for a day (#569).
DISCERN_TTL = 24 * 3600
# A held cast (#573) steps down this share of its mana on strain or a
# failed CAST: Finesse strained at 78, 76 and 74 and took at 72 (#570).
HELD_STEP = 0.03
HELD_TRIES = 8
wall_clock = time.time  # tests replace it
# TARGET <prey> after PREPARE for a targeted-magic spell (#203): the
# wiki's wordings until captured; a missing target is guessed from the
# game's usual "referring to" refusal.
TARGET_OUTCOMES = (
    ("missing", ("what were you referring", "could not find", "nothing to target")),
    # The foe named is a corpse (captured 2026-09-26 at the goblins, #325:
    # "There is no need to target a scavenger goblin.  It is already
    # dead."): released like a missing one, not reported as unknown.
    ("missing", ("no need to target",)),
    # The held spell is not the targeted one ("This spell cannot be
    # targeted.", captured 2026-09-20 with Stun Foe still held, #252).
    ("untargetable", ("cannot be targeted",)),
    ("ok", ("weave mana lines", "target pattern", "targeting pattern")),
)
# DISCERN's "you will need to reach the rank of a <title>": the title's
# first rank (Elanthipedia: Experience). The novice tier is split by
# tens; the other tiers' sub-titles vary, so their base rank stands.
TIER_RANKS = {
    "novice": 1,
    "practitioner": 50,
    "dilettante": 100,
    "aficionado": 150,
    "adept": 200,
    "expert": 300,
    "professional": 400,
    "authority": 500,
    "genius": 600,
    "savant": 700,
    "master": 800,
}
NOVICE_STEPS = {"lowly": 1, "promising": 10, "able": 20, "trained": 30, "full": 40}
_RANK_OF = re.compile(r"rank of an? ([a-z]+(?: [a-z]+)?)")
MANA_FLOOR = 40  # % of mana under which no training cast goes out
CAST_TAIL_SECONDS = 2.0  # a second window when a CAST's answer read as nothing (#294)
CAST_GAP_SECONDS = 60  # between training casts, for a profile without cast_gap
# The targeted casts: profile slot -> the skill it trains. Each is cast
# at the prey between swings while that skill sits below lock, on the
# profile's cast gap and a mana ramp of its own (#192, #200).
TARGETED_SLOTS = {"debilitation": "Debilitation", "targeted": "Targeted Magic"}
# Whose turn it can be before a swing, in rotation after the last cast
# that went out: the buff training cast, then each targeted slot.
CAST_TURNS = ("buff",) + tuple(TARGETED_SLOTS)


class CastState:
    """What one run remembers about its casts."""

    def __init__(self):
        self.cast_at = {}  # buff -> clock() of its last cast
        self.buffs_off = set()  # buffs that refused this run
        # The training ramps, one per buff (#374): the next training
        # cast's mana (0 is the minimum), one step under the strain once
        # met, and DISCERN's total as the ceiling.
        self.buff_mana = {}
        self.buff_cap = {}
        self.buff_limit = {}
        # DISCERN's minimum per buff, and the buffs the cambrinth's charge
        # alone overfills: they train without the piece (#390).
        self.buff_floor = {}
        self.cambrinth_skip = set()
        self.training_spells_off = set()  # buffs whose minimum failed this run
        self.training_off = False  # no buff is left to train with this run
        self.trained_at = None  # clock() of the last training cast
        self.spell_skills = None  # spell -> its skills, loaded on first use
        self.unmatched = set()  # named skills no buff trains, said once
        self.cambrinth_off = False  # the piece refused this run, said once
        # The targeted slots' ramps, one per spell: a slot may name several,
        # cast in turn (slot_spell).
        self.slot_mana = {}  # spell -> its next cast's mana (#192, #200)
        self.slot_cap = {}  # spell -> one step under its strain, once met
        self.slot_limit = {}  # spell -> DISCERN's total, the ramp's ceiling
        self.slots_off = set()  # targeted spells that refused this run
        self.slot_turn = {}  # slot -> casts its spells have taken, in turn
        # "slot:<spell>" and "buff:<spell>" keys DISCERNed this run (#202)
        self.discerned = set()
        self.last_training = None  # "buff" or a targeted slot: whose turn it was
        self.short_names = {}  # spell -> the abbreviation that prepared it (#320)
        # The room (its uid) where magic would not form: no PREPARE or
        # CHARGE is tried there again; anywhere else, they are.
        self.blocked_room = None


def locked(state, skills):
    """True when every named skill sits at mind-lock in the exp window;
    a skill the window has not shown yet counts as unlocked."""
    if not skills:
        return False
    experience = getattr(state, "experience", None) or {}
    return all(
        (experience.get(skill) or {}).get("mindstate", 0) >= MIND_LOCK
        for skill in skills
    )


def rank_of(state, skill):
    """The skill's rank in the exp window, or None before it has shown."""
    experience = getattr(state, "experience", None) or {}
    return (experience.get(skill) or {}).get("rank")


# DISCERN's estimate, captured 2026-09-20 (Stun Foe at Debilitation 15,
# Footman's Strike at Targeted Magic 11): "The spell requires at minimum
# 1 mana streams and you think you can reinforce it with 2 more, for a
# total of 3 streams." — the game's own ceiling for this caster. The
# ramp climbed past it to 4 and 6 and backfired five times in one
# evening, each "A tingling sensation spreads through your body." a
# nerve wound that dampens the casting after it (the operator), so no
# ramp climbs above the estimate now.
_MANA_LIMIT = re.compile(
    r"requires at minimum (\d+) mana streams? and you think you can "
    r"reinforce it with (\d+) more, for a total of (\d+) streams?"
)


def mana_limit(text):
    """(minimum, total) from DISCERN's estimate, or None."""
    match = _MANA_LIMIT.search(text)
    return (int(match.group(1)), int(match.group(3))) if match else None


def climb(mana, limit):
    """The ramp's next mana: a step up, never past DISCERN's limit; the
    same mana when the limit is reached (0 is the spell's minimum)."""
    step = mana + MANA_STEP
    if limit is not None:
        step = min(step, limit)
    return step if step > mana else mana


def rank_floor(text):
    """(rank, title) from DISCERN's "reach the rank of a <title>", or
    None when the answer names none (#203)."""
    match = _RANK_OF.search(text.lower())
    if not match:
        return None
    title = match.group(1)
    words = title.split()
    base = TIER_RANKS.get(words[-1])
    if base is None:
        return None
    if words[-1] == "novice" and len(words) == 2:
        base = NOVICE_STEPS.get(words[0], base)
    return base, title


# DISCERN names the spell's magic skill (captured 2026-09-28 on Heroic
# Strength, Stun Foe and Footman's Strike): "It requires the
# Augmentation skill to cast effectively." A spell of two skills is the
# Discern command page's "pair of skills", its wording not yet captured.
_SKILL_OF = re.compile(r"requires the ([A-Z][A-Za-z' ,]*?) skills? to cast effectively")


def discerned_skills(text):
    """The magic skills DISCERN's report names, or [] when it names none."""
    match = _SKILL_OF.search(text or "")
    if not match:
        return []
    return [
        part.strip() for part in re.split(r",|\band\b", match.group(1)) if part.strip()
    ]


def spell_skills_path() -> Path:
    """Where the skills DISCERN named are kept: every character's in one
    file, since a spell's skill is the game's, not the caster's.
    REVENANT_SPELL_SKILLS moves it (tests point it at a temp file)."""
    return Path(
        os.environ.get("REVENANT_SPELL_SKILLS", "~/.revenant/spell_skills.json")
    ).expanduser()


def _read_spell_skills():
    try:
        data = json.loads(spell_skills_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        str(spell).lower(): [str(skill) for skill in skills]
        for spell, skills in data.items()
        if isinstance(skills, list)
    }


def skills_of(state, spell):
    """The magic skills the spell uses as DISCERN named them, or None
    while no DISCERN has (read from spell_skills_path() once a run)."""
    if getattr(state, "spell_skills", None) is None:
        state.spell_skills = _read_spell_skills()
    return state.spell_skills.get(str(spell).lower())


def remember_skills(state, spell, skills):
    """Keep what DISCERN said the spell uses, for this run and the next."""
    skills_of(state, spell)
    state.spell_skills[str(spell).lower()] = list(skills)
    stored = _read_spell_skills()
    stored[str(spell).lower()] = list(skills)
    path = spell_skills_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(stored, indent=1, sort_keys=True), encoding="utf-8")
    except OSError:
        pass  # known for this run; the next one DISCERNs again


def training_skills(profile):
    """The skills `train_casting` names, in order: a list, or one string
    of names split on commas (a profile from before #374 holds one
    skill). "all" stands for every skill a profile buff uses."""
    raw = profile.get("train_casting") or []
    if isinstance(raw, str):
        raw = raw.split(",")
    return [str(name).strip() for name in raw if str(name).strip()]


_BUFF_MANA = re.compile(r"^(?P<name>.*?)\s*:\s*(?P<mana>\d+)$")


def buff_entry(entry):
    """(spell, mana) for a `buffs` entry: "Psychic Shield:30" is the
    spell prepared with 30 mana, a bare name the spell at its minimum
    (0). A circle-200 Moon Mage's minimum Psychic Shield is a short,
    weak one; the operator's dr-scripts setup keeps 30 (2026-10-11)."""
    text = str(entry or "").strip()
    match = _BUFF_MANA.match(text)
    if match:
        return match.group("name").strip(), int(match.group("mana"))
    return text, 0


def buff_names(profile):
    """The profile's buffs by spell name, the mana settings dropped."""
    names = (buff_entry(entry)[0] for entry in profile.get("buffs") or [])
    return [name for name in names if name]


def upkeep_mana(profile, spell):
    """The mana the profile keeps `spell` up with; 0 for the minimum."""
    for entry in profile.get("buffs") or []:
        name, mana = buff_entry(entry)
        if name.lower() == str(spell).lower():
            return mana
    return 0


def training_buffs(profile, state):
    """skill -> the buff whose recasts train it: for each skill
    `train_casting` names (every skill of the buffs, for "all"), the
    first buff in the profile's order that DISCERN said uses it and
    that is still in the run. The skill is spelled as DISCERN spells
    it, which is the exp window's spelling (#374)."""
    names = training_skills(profile)
    every = any(name.lower() == "all" for name in names)
    wanted = {name.lower() for name in names}
    chosen = {}
    for spell in buff_names(profile):
        if spell in state.buffs_off or spell in state.training_spells_off:
            continue
        for skill in skills_of(state, spell) or []:
            taken = {known.lower() for known in chosen}
            if skill.lower() not in taken and (every or skill.lower() in wanted):
                chosen[skill] = spell
    if every:
        return chosen
    order = [name.lower() for name in names]
    return dict(sorted(chosen.items(), key=lambda item: order.index(item[0].lower())))


def training_pick(s, profile, state):
    """(skill, buff) the next training cast serves: of the skills
    training_buffs() maps, the one below lock with the emptiest pool —
    the lowest mindstate, then the lowest rank, then the profile's
    order — so every named skill keeps learning, the weapon rotation's
    rule (#374). A profile naming no skill but a cambrinth piece
    recasts its first buff for Arcana. None when nothing is left to
    train."""
    if not training_skills(profile):
        if not profile.get("cambrinth") or state.cambrinth_off:
            return None
        if locked(s.state, ["Arcana"]):
            return None
        for spell in buff_names(profile):
            if spell not in state.buffs_off and spell not in state.training_spells_off:
                return "Arcana", spell
        return None
    experience = getattr(s.state, "experience", None) or {}
    choices = []
    for order, (skill, spell) in enumerate(training_buffs(profile, state).items()):
        if locked(s.state, [skill]):
            continue
        entry = experience.get(skill) or {}
        emptiness = (entry.get("mindstate") or 0, entry.get("rank") or 0, order)
        choices.append((emptiness, skill, spell))
    if not choices:
        return None
    _, skill, spell = min(choices)
    return skill, spell


def _training_left(profile, state):
    """True while some buff can still train what the profile asks for."""
    if training_skills(profile):
        return bool(training_buffs(profile, state))
    return any(
        spell not in state.buffs_off and spell not in state.training_spells_off
        for spell in buff_names(profile)
    )


def buff_running(s, spell, state):
    """True while the buff needs no cast: the Spells window lists it,
    or — for a parser without that window — its last cast is younger
    than BUFF_MINUTES."""
    active = getattr(s.state, "active_spells", None)
    if isinstance(active, dict):
        return spell.lower() in {name.lower() for name in active}
    cast = state.cast_at.get(spell)
    return cast is not None and clock() - cast < BUFF_MINUTES * 60


def fetch_command(profile):
    """How the cambrinth piece comes to hand: REMOVE for a worn piece
    (profile `cambrinth_worn`), GET from a container otherwise."""
    verb = "remove" if profile.get("cambrinth_worn") else "get"
    return f"{verb} my {profile.get('cambrinth') or ''}"


def put_back_command(profile):
    """How the piece goes back: WEAR for a worn piece, STOW otherwise.
    A worn piece refuses a charge — "Try though you may, you find it
    too clumsy to charge the cambrinth anklet while wearing it."
    (captured 2026-09-20 on the anklet, 2026-09-14 on the armband) —
    so a piece the character wears is taken off for the cycle."""
    verb = "wear" if profile.get("cambrinth_worn") else "stow"
    return f"{verb} my {profile.get('cambrinth') or ''}"


def held_piece(state, profile):
    """The cambrinth noun when either hand holds the profile's piece
    (the parser's `left_hand`/`right_hand`), else None."""
    noun = (profile.get("cambrinth") or "").lower()
    if not noun:
        return None
    for hand in ("left_hand", "right_hand"):
        held = getattr(state, hand, None) or {}
        words = f"{held.get('noun') or ''} {held.get('name') or ''}".lower().split()
        if noun in words:
            return noun
    return None


def put_back_if_held(s, profile, prefix):
    """The piece back where it lives — WEAR or STOW — when a hand still
    holds it, for a script's finally: clause: a ;stop between the GET
    and the stow left the anklet in hand (2026-09-20, ;cast). Sent
    with cleanup=True, which the handle allows after a stop. True when
    a put-back went out; nothing for a dead character."""
    if getattr(s, "dead", False):
        return False
    noun = held_piece(getattr(s, "state", None), profile)
    if noun is None:
        return False
    s.put(put_back_command(profile), cleanup=True)
    s.echo(f"{prefix}: the {noun} was still in hand — put back")
    return True


def room_of(s):
    """The room's uid off the parser, or None."""
    return getattr(getattr(s, "state", None), "room_uid", None)


def blocked_here(s, state):
    """True in the room where magic would not form this run."""
    blocked = getattr(state, "blocked_room", None)
    return blocked is not None and blocked == room_of(s)


def charge_cambrinth(s, profile, state, ask, prefix, report):
    """Bring the profile's cambrinth piece to hand (GET, or REMOVE when
    it is worn) and CHARGE it for Arcana; True when it holds mana for
    the coming cast (charged now, or already full). A piece the game
    will not charge — missing, worn, or outranking the skill — is off
    for the run, said once; a locked Arcana skips the charge. The
    piece stays in hand for INVOKE."""
    noun = profile.get("cambrinth") or ""
    if not noun or state.cambrinth_off or locked(s.state, ["Arcana"]):
        return False
    if blocked_here(s, state):
        return False
    answer = ask(s, fetch_command(profile))
    if profile.get("cambrinth_worn") and any(
        phrase in answer.lower() for phrase in NOT_WORN
    ):
        # Not on the ankle after all (a death, a raising, a hand-stow):
        # out of the container it went to, and WEAR puts it back after.
        answer = ask(s, f"get my {noun}")
    if classify(answer, GET_OUTCOMES) == "missing":
        s.echo(f"{prefix}: no {noun} to charge — cambrinth off for this run")
        state.cambrinth_off = True
        return False
    mana = int(profile.get("cambrinth_mana") or 1)
    answer = ask(s, f"charge my {noun} {mana}")
    outcome = classify(answer, CHARGE_OUTCOMES)
    if outcome == "unheld":
        # The fetch did not land it in a hand (a full hand, a piece in
        # a closed container): once more from the container, then the
        # charge again; still not in hand, off for the run.
        ask(s, f"get my {noun}")
        answer = ask(s, f"charge my {noun} {mana}")
        outcome = classify(answer, CHARGE_OUTCOMES)
    if outcome == "unheld":
        s.echo(
            f"{prefix}: the {noun} is not in hand to charge — cambrinth off for this run"
        )
    elif outcome == "worn":
        s.echo(
            f"{prefix}: the {noun} cannot be charged while worn — cambrinth off for this run"
        )
    elif outcome == "failed":
        s.echo(
            f"{prefix}: the {noun} outranks Arcana (nothing channelled) — cambrinth off for this run"
        )
    elif outcome == "full":
        return True
    elif outcome == "ok":
        s.echo(f"{prefix}: charged the {noun} with {mana} mana for Arcana")
        return True
    elif outcome == "blocked":
        # The room's doing: the piece is put back by the caller, and the
        # charge is tried again once the character has moved on.
        state.blocked_room = room_of(s)
        s.echo(f"{prefix}: magic will not form here — no charge until elsewhere")
        return False
    else:
        report("charge", answer)
        return True
    state.cambrinth_off = True
    ask(s, put_back_command(profile))
    return False


def abbreviation(character, spell):
    """The spell's abbreviation as ;sheet recorded it off SPELLS ("hoj" for
    Hands of Justice) in history.db's spells table, or None — no table,
    no row, no abbreviation."""
    if not character or not spell:
        return None
    try:
        import sqlite3

        from client.game.history import database_path

        with sqlite3.connect(str(database_path())) as connection:
            row = connection.execute(
                "SELECT abbrev FROM spells WHERE character_name = ?"
                " AND lower(name) = lower(?) AND abbrev IS NOT NULL"
                " ORDER BY seq DESC LIMIT 1",
                (character, str(spell)),
            ).fetchone()
    except Exception:  # no database yet, no table: the name stands
        return None
    return row[0] if row else None


def cast_left(s):
    """Seconds the pattern PREPARE opened has still to form, by the
    parser's cast time against the last prompt's server time; 0 when
    the state cannot say (a fake) or the pattern is ready. The clock is
    whole seconds, so a cast time equal to the last prompt's second is
    still forming for a fraction no stamp shows: one second is added
    while the cast time has not passed (#263: the CAST went out on that
    second, read the ready line as its answer, and missed "Your spell
    barely backfires.")."""
    state = getattr(s, "state", None)
    seen = getattr(state, "server_time", None) if state is not None else None
    if seen is None:
        return 0
    casttime = getattr(state, "casttime", 0) or 0
    return casttime - seen + 1 if casttime >= seen else 0


def foe_ref(s):
    """The foe as a command names it, by its crtrStatus id
    ("#146989491"): an engaged hostile first, else any; never a hidden
    one, which no swing reaches (#526); None with none (#456)."""
    state = getattr(s, "state", None)
    hidden = getattr(state, "hidden_hostiles", None) or ()
    hostiles = {
        exist: on
        for exist, on in (getattr(state, "hostiles", None) or {}).items()
        if exist and exist not in hidden
    }
    engaged = [exist for exist, on in hostiles.items() if on]
    others = list(hostiles)
    pick = (engaged or others)[:1]
    return f"#{pick[0]}" if pick else None


def wait_stun(s):
    """Sleep while the status indicator says stunned, STUN_WAIT seconds at
    most (#498). A handle without the status (a test's) waits none."""
    waited = 0.0
    while waited < STUN_WAIT and not getattr(s, "dead", False):
        status = getattr(s, "status", None)
        if not getattr(status, "stunned", False):
            return
        s.sleep(STUN_POLL)
        waited += STUN_POLL


def cast_once(
    s,
    spell,
    mana,
    state,
    ask,
    report,
    invoke=None,
    target="",
    filler=None,
    targeted=False,
    put_back=None,
    aimed=False,
    release_strain=False,
):
    """PREPARE (with a mana amount when given), TARGET the prey when the
    spell is targeted magic (`targeted`), run the caller's `filler` (a
    swing) while the pattern forms, wait out the rest of the prepare
    time, INVOKE the cambrinth piece when one is charged (`invoke`,
    its noun), CAST (at `target` when one is named and the spell is not
    targeted — a targeted one casts at its pattern), and stow the
    piece. "refused" (the spell cannot be prepared), "blocked" (magic will
    not form in this room — tried again elsewhere), "lacking" (the
    character's ranks cannot carry the spell at all, #202), "released"
    (the target was gone before the cast, or died under it — the
    pattern is let go, #203, #252), "held" (the pattern held was
    another spell's and TARGET refused it — released, #252),
    "collapsed" (the cast failed), "stunned" (a CAST answered "You are
    still stunned." STUN_CASTS times, the stun waited out between them:
    nothing went out, the pattern let go, #498), "strain" (the PREPARE
    warned of strain and `release_strain` let it go uncast, #570),
    "strained" (cast, but the mana asked was too much) or "ok"."""
    return _Cast(
        s,
        spell,
        mana,
        state,
        ask,
        report,
        invoke=invoke,
        target=target,
        filler=filler,
        targeted=targeted,
        put_back=put_back,
        aimed=aimed,
        release_strain=release_strain,
    ).run()


class _Cast:
    """One cast_once(): run() is its phases in order."""

    def __init__(self, s, spell, mana, state, ask, report, **how):
        self.s, self.spell, self.mana, self.state = s, spell, mana, state
        self._ask, self.report = ask, report
        self.invoke, self.put_back = how["invoke"], how["put_back"]
        self.target, self.targeted = how["target"], how["targeted"]
        self.aimed, self.filler = how["aimed"], how["filler"]
        self.release_strain = how["release_strain"]
        self.ready = "fully prepared"  # the line that ends the pattern's wait

    def ask(self, command):
        return self._ask(self.s, command)

    def stow_piece(self):
        if self.invoke:
            self.ask(self.put_back or f"stow my {self.invoke}")

    def run(self):
        s, state = self.s, self.state
        if blocked_here(s, state):
            self.stow_piece()
            return "blocked"
        prepared = self.prepare()
        if prepared == "blocked":
            state.blocked_room = room_of(s)
            self.stow_piece()
            return "blocked"
        if prepared in ("failed", "held"):
            self.stow_piece()
            return "refused"
        if prepared == "strain" and self.release_strain:
            # Every strained PREPARE of Finesse collapsed at its CAST (#570).
            self.ask("release")
            self.stow_piece()
            return "strain"
        started = clock()
        if self.targeted:
            lost = self.take_aim()
            if lost:
                return lost
        if self.filler is not None and not self.fill():
            return "released"
        self.wait_pattern(started)
        self.invoke_piece()
        cast, answer = self.cast()
        self.stow_piece()
        if cast == "stunned":
            # A stun past every wait: the pattern let go, nothing counted.
            self.ask("release")
            return "stunned"
        if cast == "corpse":
            self.ask("release")
            return "released"
        if cast == "lacking":
            return "lacking"
        if cast == "failed":
            return "collapsed"
        if cast is None:
            self.report("cast", answer)
        state.cast_at[self.spell] = clock()
        return "strained" if prepared == "strain" else "ok"

    def prepare(self):
        """PREPARE's outcome (PREPARE_OUTCOMES), by the name that works. A
        spell that prepared by its abbreviation earlier in the run is
        prepared by it at once: the name's refusal cost a command every
        cast (the operator, 2026-09-26)."""
        key = str(self.spell).lower()
        short_names = getattr(self.state, "short_names", None)
        known = (short_names or {}).get(key)
        command, answer = self.prepare_as(known or self.spell)
        if not known and "no idea how to cast" in answer.lower():
            # The name did not parse: the spell's own abbreviation, as ;sheet
            # recorded it off SPELLS, prepares where "hands of justice" did
            # not (2026-09-26, #320).
            character = getattr(getattr(self.s, "state", None), "name", "")
            short = abbreviation(character, self.spell)
            if short and short.lower() != key:
                command, answer = self.prepare_as(short)
                works = classify(answer, PREPARE_OUTCOMES) != "failed"
                if works and short_names is not None:
                    short_names[key] = short
        outcome = classify(answer, PREPARE_OUTCOMES)
        if outcome == "held":
            # An earlier pattern is still held (a cast at a corpse leaves
            # it, #252): let it go and prepare once more.
            self.ask("release")
            outcome = classify(self.ask(command), PREPARE_OUTCOMES)
        return outcome

    def prepare_as(self, name):
        command = f"prepare {name} {self.mana}" if self.mana else f"prepare {name}"
        return command, self.ask(command)

    def take_aim(self):
        """TARGET the prey: None once aimed, else what the cast ends with.
        With no prey noun, the engaged foe by its crtrStatus id (#456): a
        bare TARGET once answered nothing and formed the pattern
        untargeted (#458). The id gone, a bare TARGET after all."""
        s = self.s
        foe = "" if self.target else foe_ref(s)
        prey = self.target or foe
        answer = self.ask(f"target {prey}" if prey else "target")
        # A creature's own line closed the window before TARGET's (#477):
        # the serpents' "weaves about drunkenly" came first. Read on.
        answer = whole_answer(s, answer, swings=True)
        if foe and classify(answer, TARGET_OUTCOMES) == "missing":
            answer = whole_answer(s, self.ask("target"), swings=True)
        aim = classify(answer, TARGET_OUTCOMES)
        if aim == "missing":
            self.ask("release")
            return "released"
        if aim == "untargetable":
            self.ask("release")
            return "held"
        if aim is None:
            self.report("target", answer)
        self.ready = "has completed"
        return None

    def fill(self):
        """The filler's swings while the pattern forms (#249): a forming
        pattern holds no command but the CAST. A non-battle spell's
        pattern forms for twenty-odd seconds at a low Holy Magic (Heroic
        Strength: 26 s captured 2026-09-20) and one swing fills four of
        them, so the filler swings again while a swing's roundtime still
        fits before the ready line (#250). A filler that finds no live
        foe ends the swinging: False with a pattern meant for the foe
        let go (`aimed`: the prey slots, whatever the prey noun — with
        none, a Stun Foe outlived the foe and was cast at nothing, #271),
        a self-cast waits for its ready line."""
        while self.filler():
            if cast_left(self.s) <= SWING_SECONDS:
                return True
        if self.aimed or self.target or self.targeted:
            self.ask("release")
            return False
        return True

    def wait_pattern(self, started):
        """The pattern's own time, read off the state the PREPARE set, is
        the ceiling — far past PREPARE_SECONDS — and the ready line ends
        the wait early."""
        remaining = max(PREPARE_SECONDS - (clock() - started), cast_left(self.s))
        if remaining > 0:
            probe.collect(self.s, remaining, until=self.ready)

    def invoke_piece(self):
        if not self.invoke:
            return
        answer = self.ask(f"invoke my {self.invoke}")
        if any(word in answer.lower() for word in INVOKE_WORN):
            # Worn again since the CHARGE: the hunt's SKIN puts a held
            # piece back on for a free hand, and the cast went without
            # its charge (2026-10-04). Off again for the INVOKE.
            self.ask(f"remove my {self.invoke}")
            self.ask(f"invoke my {self.invoke}")

    def cast(self):
        """(CAST's outcome by CAST_OUTCOMES, its answer)."""
        at_prey = self.target and not self.targeted
        command = f"cast {self.target}" if at_prey else "cast"
        answer = self.ask(command)
        outcome = classify(answer, CAST_OUTCOMES)
        for _ in range(STUN_CASTS - 1):
            if outcome != "stunned":
                break
            # Nothing went out (#498): the stun waited out, the CAST again.
            wait_stun(self.s)
            answer = self.ask(command)
            outcome = classify(answer, CAST_OUTCOMES)
        if outcome is None:
            # A bystander's line closed the window before the cast's own
            # ("The cougar closes to melee range on you!" with its prompt,
            # then the quiet, then the spell's line — #294, 2026-09-23):
            # one more window, ended by a line the tables know.
            more = probe.collect(
                self.s,
                CAST_TAIL_SECONDS,
                until=None,
                prompts_from=probe._prompts(self.s),
            )
            if more:
                answer = f"{answer}\n{more}"
                outcome = classify(answer, CAST_OUTCOMES)
        return outcome, answer


def training_cast_due(s, profile, state):
    """True when a buff should be recast for training: training_pick()
    finds a named skill below lock (or Arcana, for a cambrinth piece
    alone), mana is above the floor, and the last training cast, of
    whichever buff, is the profile's cast_gap seconds old
    (CAST_GAP_SECONDS for a profile without the key, #189)."""
    if not buff_names(profile) or state.training_off:
        return False
    if training_pick(s, profile, state) is None:
        return False
    mana = (getattr(s.state, "vitals", None) or {}).get("mana")
    if mana is not None and mana < MANA_FLOOR:
        return False
    last = state.trained_at
    return last is None or clock() - last >= cast_gap(profile)


def cast_gap(profile):
    """Seconds between training casts: the profile's cast_gap, or
    CAST_GAP_SECONDS for a profile without the key (#189)."""
    gap = profile.get("cast_gap")
    return CAST_GAP_SECONDS if gap is None else float(gap)


def slot_spells(profile, slot):
    """The spells a targeted slot names: "Dinazen Olkar, Partial
    Displacement" is two, cast in turn (the operator, 2026-10-12)."""
    return [
        name.strip() for name in str(profile.get(slot) or "").split(",") if name.strip()
    ]


def slot_spell(profile, state, slot):
    """The slot's spell whose turn it is, past those off for this run;
    "" when none is on."""
    spells = [
        spell for spell in slot_spells(profile, slot) if spell not in state.slots_off
    ]
    return spells[state.slot_turn.get(slot, 0) % len(spells)] if spells else ""


def targeted_due(s, profile, state, slot):
    """True when the profile's spell in `slot` ("debilitation",
    "targeted") should go out at the prey: one is named and on for this
    run, the skill the slot trains (TARGETED_SLOTS) sits below lock,
    mana is above the floor, and the slot's last cast, whichever of its
    spells, is the cast gap old (#192, #200)."""
    if not slot_spell(profile, state, slot):
        return False
    if locked(s.state, [TARGETED_SLOTS[slot]]):
        return False
    mana = (getattr(s.state, "vitals", None) or {}).get("mana")
    if mana is not None and mana < MANA_FLOOR:
        return False
    casts = [
        state.cast_at[spell]
        for spell in slot_spells(profile, slot)
        if spell in state.cast_at
    ]
    return not casts or clock() - max(casts) >= cast_gap(profile)


def spells_learning(s, profile, state):
    """True while a spell the profile casts at the prey is on for this
    run and its skill (TARGETED_SLOTS) sits below lock: a caster's hunt
    fights on with a locked weapon for them (#525)."""
    return any(
        slot_spell(profile, state, slot) and not locked(s.state, [skill])
        for slot, skill in TARGETED_SLOTS.items()
    )


def next_cast(s, profile, state):
    """Whose turn it is before this swing: "buff" when the training
    cast is due, or a targeted slot whose spell is due — the first due
    one in CAST_TURNS after the last cast that went out, so the casts
    take turns and a swing never carries two. None when nothing is
    due (#192, #200)."""
    due = {
        turn
        for turn in CAST_TURNS
        if (
            training_cast_due(s, profile, state)
            if turn == "buff"
            else targeted_due(s, profile, state, turn)
        )
    }
    if not due:
        return None
    order = CAST_TURNS
    if state.last_training in CAST_TURNS:
        after = CAST_TURNS.index(state.last_training) + 1
        order = CAST_TURNS[after:] + CAST_TURNS[:after]
    return next(turn for turn in order if turn in due)


def discern_cache_path() -> Path:
    """Where each character's DISCERN answers are kept for DISCERN_TTL
    (#569). REVENANT_DISCERN_CACHE moves it (tests point it at a temp file)."""
    return Path(
        os.environ.get("REVENANT_DISCERN_CACHE", "~/.revenant/discern.json")
    ).expanduser()


def _read_discern_cache():
    try:
        data = json.loads(discern_cache_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _cached_discern(name, key):
    """The kept {"at", "answer", "name"} for the character's spell while
    younger than DISCERN_TTL, else None."""
    entry = (_read_discern_cache().get(name) or {}).get(key)
    if not isinstance(entry, dict) or not isinstance(entry.get("answer"), str):
        return None
    try:
        age = wall_clock() - float(entry.get("at", 0))
    except (TypeError, ValueError):
        return None
    return entry if 0 <= age < DISCERN_TTL else None


def _keep_discern(name, key, answer, used):
    data = _read_discern_cache()
    old = data.get(name, {}).get(key)
    entry = {"at": wall_clock(), "answer": answer, "name": used}
    if (
        isinstance(old, dict)
        and "held" in old
        and mana_limit(str(old.get("answer", ""))) == mana_limit(answer)
    ):
        entry["held"] = old["held"]  # the estimate unchanged, the measure stands
    data.setdefault(name, {})[key] = entry
    _write_discern_cache(data)


def held_mana(name, spell):
    """The mana the character's `spell` last took at through held_cast,
    kept beside its DISCERN answer (#573); None before one took."""
    entry = (_read_discern_cache().get(name) or {}).get(str(spell).lower())
    held = entry.get("held") if isinstance(entry, dict) else None
    return held if isinstance(held, int) else None


def _keep_held(name, spell, mana):
    data = _read_discern_cache()
    entry = (data.get(name) or {}).get(str(spell).lower())
    if isinstance(entry, dict):
        entry["held"] = mana
        _write_discern_cache(data)


def held_cast(s, spell, abbrev, state, ask, report):
    """Cast `spell` (prepared as `abbrev`) at the most mana it holds, the
    spell's power being its mana (#573): the mana it last took at, else
    DISCERN's estimate; on a strain warning at PREPARE (released uncast)
    or a failed CAST, HELD_STEP lower at once, down to the spell's
    minimum. The mana of the cast that took is kept as the character's
    measure: room mana or nerve damage can hold a caster under DISCERN's
    figure. (outcome, mana); no estimate casts the minimum (0)."""
    name = str(getattr(getattr(s, "state", None), "name", "") or "")
    limit = mana_limit(discern(s, spell, state, ask) or "")
    if limit is None:
        return cast_once(s, abbrev, 0, state, ask, report), 0
    minimum, total = limit
    mana = min(held_mana(name, spell) or total, total)
    for _ in range(HELD_TRIES):
        outcome = cast_once(s, abbrev, mana, state, ask, report, release_strain=True)
        if outcome == "ok":
            if name:
                _keep_held(name, spell, mana)
            return outcome, mana
        if outcome not in ("strain", "collapsed") or mana <= minimum:
            return outcome, mana
        mana = max(minimum, mana - max(1, round(mana * HELD_STEP)))
    return outcome, mana


def _write_discern_cache(data):
    path = discern_cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    except OSError:
        pass  # the answer serves this run; the next one DISCERNs again


def discern(s, spell, state, ask):
    """DISCERN <spell>, its roundtime waited out: the answer. An answer
    with the mana estimate is kept per character for DISCERN_TTL and
    served from there without a send (#569); "not able", "don't know" and
    the like are asked again every run, so a spell learned or reached
    since is DISCERNed fresh."""
    name = str(getattr(getattr(s, "state", None), "name", "") or "")
    key = str(spell).lower()
    short_names = getattr(state, "short_names", None)
    hit = _cached_discern(name, key) if name else None
    if hit is not None:
        used = str(hit.get("name") or key)
        if used != key and short_names is not None:
            short_names[key] = used
        return hit["answer"]
    answer, used = _ask_discern(s, spell, state, ask)
    if name and classify(answer, DISCERN_OUTCOMES) == "ok":
        _keep_discern(name, key, answer, used.lower())
    return answer


def _ask_discern(s, spell, state, ask):
    """(answer, the name that asked it). A name the game does not parse
    ("You have no idea how to cast that spell.", captured 2026-09-29 on
    "discern hands of justice", which left Utility with no training
    cast) is asked again by the abbreviation ;sheet recorded off SPELLS,
    and a working abbreviation is kept for the run's PREPAREs, as
    cast_once() does (#320)."""
    short_names = getattr(state, "short_names", None)
    known = (short_names or {}).get(str(spell).lower())
    answer = ask(s, f"discern {known or spell}") or ""
    s.waitrt()
    if known or "no idea how to cast" not in answer.lower():
        return answer, str(known or spell)
    short = abbreviation(getattr(getattr(s, "state", None), "name", ""), spell)
    if not short or short.lower() == str(spell).lower():
        return answer, str(spell)
    retry = ask(s, f"discern {short}") or ""
    s.waitrt()
    if "no idea how to cast" in retry.lower():
        return answer, str(spell)
    if short_names is not None:
        short_names[str(spell).lower()] = short
    return retry, short


def discern_slots(s, profile, state, ask, prefix, report):
    """DISCERN each targeted slot's spell once per run, before its
    first cast: "You don't think you are able to cast this spell" (or a
    spell the character does not know) turns the slot off, its skill's
    rank named — and the rank the spell wants, when the answer says
    "reach the rank of a <title>" — before a PREPARE is spent on it.
    Thirteen seconds of roundtime per spell (captured 2026-09-18),
    waited out; an answer outside the table is reported and the slot
    cast anyway (#202, #203)."""
    for slot, skill in TARGETED_SLOTS.items():
        for spell in slot_spells(profile, slot):
            key = f"slot:{spell.lower()}"
            if spell in state.slots_off or key in state.discerned:
                continue
            state.discerned.add(key)
            discern_slot_spell(s, state, ask, prefix, report, spell, skill)
    # The training buffs too: their ramps climbed the same way, with no
    # estimate to stop them (2026-09-20).
    discern_training_buffs(s, profile, state, ask, prefix)


def discern_slot_spell(s, state, ask, prefix, report, spell, skill):
    """One targeted spell DISCERNed: off for the run when beyond the
    ranks or unknown, else its ramp capped by the estimate."""
    answer = discern(s, spell, state, ask)
    outcome = classify(answer, DISCERN_OUTCOMES)
    # The estimate is the ramp's ceiling (2026-09-20): "The spell
    # requires at minimum 1 mana streams and you think you can
    # reinforce it with 2 more, for a total of 3 streams."
    if outcome == "unable":
        state.slots_off.add(spell)
        floor = rank_floor(answer)
        wants = f"needs {skill} {floor[0]} ({floor[1]})" if floor else "is beyond"
        s.echo(
            f"{prefix}: DISCERN says {spell} {wants}; "
            f"{skill} is {rank_of(s.state, skill)} — off for this run"
        )
    elif outcome == "unknown":
        state.slots_off.add(spell)
        s.echo(f"{prefix}: {spell} is not a spell you know — off for this run")
    elif outcome is None:
        report("discern", answer)
    else:
        start = _cap_by_discern(s, prefix, spell, answer, state.slot_limit, spell)
        if start is not None:
            state.slot_mana.setdefault(spell, start)


def discern_training_buffs(s, profile, state, ask, prefix):
    """DISCERN the buffs `train_casting` needs, once per run each, in
    the profile's order: a buff whose skill no DISCERN has named yet
    (its report says it, and spell_skills_path() keeps it for the next
    run), and the first buff of each named skill, whose estimate is its
    ramp's ceiling. A buff known to use nothing asked for is never
    DISCERNed. A named skill no buff uses is said once, and with none
    left at all the training casts are off (#374)."""
    names = training_skills(profile)
    if not names or state.training_off:
        return
    every = any(name.lower() == "all" for name in names)
    wanted = {name.lower() for name in names}
    covered = set()

    def serves(skills):
        return any(
            skill.lower() not in covered and (every or skill.lower() in wanted)
            for skill in skills
        )

    for spell in buff_names(profile):
        if not every and wanted <= covered:
            break
        if spell in state.buffs_off or spell in state.training_spells_off:
            continue
        known = skills_of(state, spell)
        if known is not None and not serves(known):
            continue
        key = f"buff:{str(spell).lower()}"
        if key not in state.discerned:
            state.discerned.add(key)
            answer = discern(s, spell, state, ask)
            learned = discerned_skills(answer)
            if learned:
                remember_skills(state, spell, learned)
                known = learned
            elif known is None:
                s.echo(
                    f"{prefix}: DISCERN named no skill for {spell} — no training on it"
                )
            limits = {}
            start = _cap_by_discern(s, prefix, spell, answer, limits, "buff")
            if "buff" in limits:
                state.buff_limit[spell] = limits["buff"]
                state.buff_mana.setdefault(spell, start)
                state.buff_floor[spell] = mana_limit(answer)[0]
        if known and serves(known):
            covered |= {skill.lower() for skill in known}
    for name in names:
        if name.lower() in ("all", *covered) or name.lower() in state.unmatched:
            continue
        state.unmatched.add(name.lower())
        s.echo(f"{prefix}: no buff in the profile uses {name} — nothing trains it")
    if not _training_left(profile, state):
        state.training_off = True


def _cap_by_discern(s, prefix, spell, answer, limits, key):
    """DISCERN's estimate as the ramp's ceiling for `key`, said once, and
    the ramp's start: one MANA_STEP under the estimate, the minimum when
    that falls under it (#375). None for an answer without the
    estimate, whose ramp climbs from the minimum uncapped, as before."""
    limit = mana_limit(answer)
    if limit is None:
        return None
    minimum, total = limit
    # 0 is "the minimum" to the ramp (a bare PREPARE): an estimate that
    # allows nothing past it pins the ramp there.
    limits[key] = 0 if total <= minimum else total
    start = total - MANA_STEP if total - MANA_STEP > minimum else 0
    s.echo(
        f"{prefix}: DISCERN caps {spell} at {total} mana"
        + (
            " — the minimum, no ramp"
            if total <= minimum
            else f" (minimum {minimum}), starting at {start or 'the minimum'}"
        )
    )
    return start


def cast_targeted(s, profile, state, ask, prefix, report, slot, target="", filler=None):
    """PREPARE the profile's spell in `slot` with its ramp's mana and
    CAST it at the target (the prey's noun; "" casts at whatever is
    engaged) — the `targeted` slot TARGETs it first, the way targeted
    magic must be, and casts at the pattern. The caller's `filler` (a
    swing) runs while the pattern forms (#203). The mana climbs by
    MANA_STEP per cast that took until the strain warning or a
    collapse, then holds one step under; a collapse at the minimum, or
    a cast the ranks cannot carry, turns the spell off for the run,
    said once (#192, #200, #202). A slot naming several spells casts the
    next in turn, each on its own ramp."""
    spell = slot_spell(profile, state, slot)
    if not spell:
        return
    state.slot_turn[slot] = state.slot_turn.get(slot, 0) + 1
    skill = TARGETED_SLOTS[slot]
    mana = state.slot_mana.get(spell, 0)
    result = cast_once(
        s,
        spell,
        mana,
        state,
        ask,
        report,
        target=target,
        filler=filler,
        targeted=slot == "targeted",
        aimed=True,
    )
    state.last_training = slot
    if result == "blocked":
        return  # magic will not form in this room: tried again elsewhere
    if result == "stunned":
        s.echo(f"{prefix}: still stunned after every wait — {spell} let go, not cast")
        return
    if result == "released":
        s.echo(f"{prefix}: {spell} released — the foe was down before the cast")
    elif result == "held":
        s.echo(f"{prefix}: the pattern held was not {spell} — released")
    elif result == "refused":
        s.echo(f"{prefix}: cannot prepare {spell} — off for this run")
        state.slots_off.add(spell)
    elif result == "lacking":
        s.echo(
            f"{prefix}: {spell} fails for lack of {skill} ranks "
            f"({rank_of(s.state, skill)}) — off for this run"
        )
        state.slots_off.add(spell)
    elif result == "ok":
        s.echo(
            f"{prefix}: cast {spell} at {target or 'the foe'} with "
            f"{mana or 'minimum'} mana for {skill}"
        )
        if spell not in state.slot_cap:
            state.slot_mana[spell] = climb(mana, state.slot_limit.get(spell))
    elif mana == 0:
        state.slots_off.add(spell)
        s.echo(f"{prefix}: {spell} fails at minimum mana — off for this run")
    else:
        state.slot_mana[spell] = state.slot_cap[spell] = mana - MANA_STEP
        s.echo(
            f"{prefix}: {spell} at {mana} mana was too much ({result}) — "
            f"holding at {state.slot_mana[spell] or 'minimum'}"
        )


def cambrinth_fits(profile, state, spell, streams):
    """Whether the cambrinth's charge fits `spell`'s training cast of
    `streams` (prepared plus invoked): the spell's DISCERN minimum and
    the charge together within it. True when the minimum is unknown,
    unless the charge already overfilled this buff once this run."""
    if spell in state.cambrinth_skip:
        return False
    floor = state.buff_floor.get(spell)
    if floor is None:
        return True
    return streams - int(profile.get("cambrinth_mana") or 1) >= floor


def cast_buffs(
    s,
    profile,
    state,
    ask,
    prefix="buffs",
    report=None,
    train=True,
    filler=None,
    upkeep=True,
):
    """Every profile buff not running: PREPARE it, wait for the pattern,
    CAST. A refusal takes that buff off for the run, said once. When
    training_cast_due says so (and `train` allows it — a caller whose
    targeted cast took this turn passes False), the buff training_pick
    names is cast again for training on its own ramp, which climbs a
    step per cast until the strain warning or a collapsed cast and then
    holds one step under; a strained PREPARE is released uncast and
    prepared a step lower at once, the cambrinth's charge kept for it
    (#570). `upkeep` False casts nothing but that (;cast
    standing still, #374). The caller's `filler` (a swing) runs while
    each pattern forms (#203). True when any cast went out."""
    if report is None:

        def report(what, answer):
            first = (answer.strip().splitlines() or ["(silence)"])[0]
            s.echo(f"{prefix}: unrecognized {what} answer {first!r} — please report it")

    return _BuffRound(s, profile, state, ask, prefix, report, filler).run(train, upkeep)


class _BuffRound:
    """One cast_buffs()."""

    def __init__(self, s, profile, state, ask, prefix, report, filler):
        self.s, self.profile, self.state, self.ask = s, profile, state, ask
        self.prefix, self.report, self.filler = prefix, report, filler
        self.dropped = False  # a buff went off, or its training did

    def say(self, line):
        self.s.echo(f"{self.prefix}: {line}")

    def run(self, train, upkeep):
        s, profile, state = self.s, self.profile, self.state
        skill = trains = None
        if train and training_cast_due(s, profile, state):
            skill, trains = training_pick(s, profile, state)
        cast = False
        for spell in buff_names(profile):
            if blocked_here(s, state):
                break  # magic will not form in this room: every buff waits
            if spell in state.buffs_off:
                continue
            training = spell == trains
            if not training and (not upkeep or buff_running(s, spell, state)):
                continue
            result, streams, mana, invoke = self.cast(spell, training)
            if result == "blocked":
                self.say("magic will not form here — the buffs wait until elsewhere")
                break
            if result == "stunned":
                self.say(f"still stunned after every wait — {spell} let go, not cast")
                break
            cast = True
            if training:
                state.last_training = "buff"
                state.trained_at = clock()
            if result == "refused":
                self.drop(f"cannot prepare {spell} — off for this run", spell)
            elif result == "lacking":
                self.drop(f"{spell} fails for lack of ranks — off for this run", spell)
            elif training:
                self.ramp(spell, skill, result, streams, mana, invoke)
            elif result == "collapsed":
                self.drop(f"{spell} did not cast — off for this run", spell)
            else:
                self.say(f"cast {spell}")
        if self.dropped and not state.training_off:
            if not _training_left(profile, state) and (
                training_skills(profile) or profile.get("cambrinth")
            ):
                state.training_off = True
                self.say("no buff left to train with — training casts off")
        return cast

    def drop(self, why, spell):
        self.say(why)
        self.state.buffs_off.add(spell)
        self.dropped = True

    def cast(self, spell, training):
        """(cast_once's result, the streams it carried, the mana prepared,
        the cambrinth piece invoked or None). The ramp counts streams: the
        prepared mana plus the cambrinth's charge when the piece is
        invoked into the same cast, which DISCERN's estimate counts too —
        18 prepared with the anklet's 12 backfired under an estimate of
        28 (2026-09-28, #375). A spell whose minimum plus the charge passes
        the ramp's streams casts without the piece: Hands of Justice
        (minimum 5, total 12) backfired at its minimum with the anklet's
        12 (2026-09-29, #390). An upkeep cast takes the profile's mana for
        the buff (its `:mana`); a training cast its own ramp."""
        s, profile, state = self.s, self.profile, self.state
        if training:
            streams = state.buff_mana.get(spell, 0)
        else:
            streams = upkeep_mana(profile, spell)
        charged = False
        while True:
            invoke = None
            if training and cambrinth_fits(profile, state, spell, streams):
                if charged:
                    # Still charged: the strained PREPARE's release stowed it.
                    self.ask(s, fetch_command(profile))
                else:
                    charged = charge_cambrinth(
                        s, profile, state, self.ask, self.prefix, self.report
                    )
                if charged:
                    invoke = profile["cambrinth"]
            mana = streams
            if invoke:
                mana = max(streams - int(profile.get("cambrinth_mana") or 1), 0)
            result = cast_once(
                s,
                spell,
                mana,
                state,
                self.ask,
                self.report,
                invoke=invoke,
                filler=self.filler,
                put_back=put_back_command(profile) if invoke else None,
                release_strain=training and streams > 0,
            )
            if result != "strain":
                return result, streams, mana, invoke
            # Every strained PREPARE collapsed at its CAST, a cast gap each
            # (#570): released uncast, capped and prepared a step lower now.
            floor = state.buff_floor.get(spell, 0)
            lower = streams - MANA_STEP if streams - MANA_STEP > floor else 0
            self.say(
                f"{spell} at {streams} mana strains — released, "
                f"preparing at {lower or 'minimum'}"
            )
            streams = state.buff_mana[spell] = state.buff_cap[spell] = lower

    def ramp(self, spell, skill, result, streams, mana, invoke):
        """What a training cast's result does to the buff's ramp."""
        state = self.state
        if result == "ok":
            self.say(
                f"cast {spell} at {mana or 'minimum'} mana for {skill}"
                + (f" (+{invoke})" if invoke else "")
            )
            if spell not in state.buff_cap:
                state.buff_mana[spell] = climb(streams, state.buff_limit.get(spell))
        elif mana == 0 and invoke:
            # The minimum with the charge was too much, not the minimum
            # itself: the piece stays out of this buff's casts (#390).
            state.cambrinth_skip.add(spell)
            self.say(
                f"{spell} at minimum mana with the {invoke}'s charge "
                f"was too much ({result}) — cast without the {invoke} from here"
            )
        elif mana == 0:
            # Even the minimum failed (a circle-1 Paladin's 5 mana
            # "barely backfires", 2026-09-12): no more training casts of
            # this buff; another may still train the skill.
            state.training_spells_off.add(spell)
            self.dropped = True
            self.say(f"{spell} fails at minimum mana — no training casts of it")
        else:
            state.buff_mana[spell] = state.buff_cap[spell] = streams - MANA_STEP
            self.say(
                f"{spell} at {streams} mana was too much ({result}) — "
                f"holding at {state.buff_mana[spell] or 'minimum'}"
            )
