# Hunting

`;hunt` walks to your hunting ground, fights what is there, skins and loots each kill, and walks home when a limit is reached. Then it sells the skins and banks the purse. Everything about your character comes from the profile. What it picks up is in [loot.md](loot.md).

## Running it

```
;hunt                 hunt with the profile
;hunt <style>         hunt one of the profile's hunt styles
;hunt here            skip the walk; hunt where you stand
;hunt task            the hunt a ;task needs (tasks.md)
;hunt grounds [rank]  zones that suit your weakest weapon, nearest first
;hunt profile [style] print the profile it would use
;hunt styles          list the hunt styles
;hunt return          end before the next swing, as any hunt ends
;stop hunt            quit where you stand
```

- A room another player is in is theirs: the hunt moves on without a swing. With every room taken, it goes home.
- A ground the map knows no way back from is never set out for. `uv run python tools/ground_exits.py <target>` lists such grounds; the target is the place to walk back to, such as your home.
- An Empath never hunts: attacking a living creature brings empathic shock.

## The profile

File → Character Profile, or `~/.revenant/profiles/<name>.json`.

| Key | What it does |
| --- | --- |
| `hunting_ground` | a map tag, a zone from `;hunt grounds`, or a `;go2` target |
| `prey` | the noun to attack; empty fights whatever engages you |
| `home` | the `;go2` target walked to at the end; empty, a hunt that breaks off only leaves the ground |
| `weapon`, `weapon_container` | the weapon, and where it is kept |
| `weapons`, `weapon_target`, `weapon_minutes` | the [weapon rotation](#weapon-rotation) |
| `stance` | the `STANCE SET` numbers, sent once |
| `health_floor` | break off below this health % (60) |
| `wound_floor` | break off at a wound this bad (`harmful`); `off` never checks |
| `train_skills` | end when all of these are locked |
| `max_kills` | end after this many kills (0: no limit) |
| `buffs`, `train_casting`, `cambrinth`, `cast_gap`, `debilitation`, `targeted` | [spells](#spells) |
| `smite` | Paladin: SMITE once a minute with a weapon in hand, for Conviction |
| `tactics` | a maneuver (`bob`, `circle`, `weave`) every third swing, for Tactics |
| `perception` | HUNT for tracks when a room empties, for Perception |
| `almanac` | an almanac to study on its timer ([training.md](training.md)) |
| `analyze`, `abilities`, `roar` | Barbarian ([barbarian.md](barbarian.md)) |

A training key works only while its skill is below mind lock. The keys for skins, loot and boxes are in [loot.md](loot.md).

## Hunt styles

A style is a few keys laid over the profile, for a character that hunts for different reasons. Add them by hand under `hunts` in the profile file:

```json
"hunts": {
  "boxes": {"hunting_ground": "goblins", "skin": false, "bundle": false,
            "train_skills": [], "box_limit": 8, "until": "boxes"},
  "storm_bulls": {"targeted": "Dinazen Olkar", "stance": "100 0 100"}
}
```

- `until: boxes` ends the run at `box_limit`, or when the container is full. Locked `train_skills` and `max_kills` end every style, so give a box style `"train_skills": []`.
- A style named after a zone is that ground's own settings: a plain `;hunt` there uses it, with no word typed.
- A `;train` task passes the style in its args: `"script": "hunt", "args": ["boxes"]`.

## Weapon rotation

`weapons` lists `noun:Skill[:container]`: `handaxe:Small Edged:sack`, `fists:Brawling`, `sling:Slings`. Empty, the hunt uses `weapon` alone.

1. The weapon whose skill has the emptiest pool fights first, until the skill reaches `weapon_target` (30). Ties go to the skill trained longest ago.
2. Then the next emptiest. Past the target everywhere, they fight on to lock.
3. A weapon also hands over after `weapon_minutes` (10; 0 is off) or 20 swings without a kill.
4. A locked skill's weapon sits out until it drains.

A `Slings`, `Bow` or `Crossbow` turn sends LOAD, AIM and FIRE and picks its shots up again. A foraged rock is no sling ammunition; Milgrym's Weapons in the Crossing sells small rocks, ten for 12 Kronars.

## Spells

- **`buffs`** are cast before the walk and again when one drops, at the least mana or the mana you name: `Psychic Shield:30`.
- **`train_casting`** (`Augmentation, Warding, Utility`, or `all`) recasts a buff every `cast_gap` seconds (60) for the skill with the emptiest pool.
- **`debilitation`** and **`targeted`** (`Stun Foe`, `Footman's Strike`) are cast at the prey on the same gap. Several, comma-separated, take turns.
- **`cambrinth`** charges a piece with `cambrinth_mana` before each training cast, for Arcana. Set `cambrinth_worn` for a worn piece. It must not outrank your Arcana.
- A caster with no weapon brawls between casts: `weapons` `fists:Brawling`.
- Mana starts under what DISCERN says you can hold and climbs to it; a cast that strains steps down again. A spell beyond your ranks is turned off for the run, with the rank it needs.

## What ends a hunt

- **Health** or a **wound** at its floor: retreat, and home. A hunt does not set out with such a wound; `;heal` treats it.
- **A losing fight:** 60 swings without a kill, or three stuns in one fight.
- **A long run:** 600 swings.
- **Locks:** every `train_skills` skill, or every weapon in the rotation with no spell still learning.
- **The style's boxes**, or `max_kills`.
- **No ammunition** for a ranged turn.
- **You:** `;hunt return`.

An empty ground is not an end: the hunt laps it again.

Every hunt that fought then walks home, sells the skins and banks (`;skins bank`), keeping 200 copper for a ferry. It ends at the teller, with the weapon still in hand.

**A task's hunt** (`;hunt task`) ends when the item drops or the count is cut, never at a lock. It goes straight to the task's giver, with no bank on the way.

## Caveats

- An answer the script cannot place is echoed as `hunt: unrecognized ...`. Report it; it becomes a test.
- Once a hunt, it names the weapon skills the ground's creatures are too weak to teach. Then pick a harder ground.
- How a fight and a flight work is in [combat.md](combat.md), wounds in [wounds.md](wounds.md).
