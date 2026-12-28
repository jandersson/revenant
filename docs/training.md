# Training with ;train

`;train` runs your character's training plan: each task until its skills are nearly full, then a rest while they drain into ranks, then again. The plan is one YAML file per character, edited in File → Training Plan….

## Commands

```
;train                run the plan until stopped
;train once           one train-and-rest cycle
;train task <name>    that one task, once, no rest
;train plan           print the plan
;train status         the tracked skills' mindstates
;train init           write a starter plan from your profile (init force overwrites)
```

While it runs:

```
;train skip           end the current task, or the rest
;train rest           stop training and rest now
;train return         let the task finish its own way, then end
;stop train           end at once
```

A game shutdown winds the run down like `return`, a few minutes before the link drops.

## The loop

1. **Train.** Each task runs in order until its skills reach the target, its time is up, or its script ends. A task already at the target is skipped.
2. **Rest.** The character walks to the next safe room and waits until every trained skill has drained to the floor, or an hour has passed.
3. **Repeat** until the plan's cycles run out, a cycle trains nothing, or the character dies.

Hostiles at a rest send it to the next safe room, or next door.

## The plan

The file is `~/.revenant/training/<name>.yaml`; a comment above each setting says what it does. `;train init` writes a starter from your profile: climbs, favors, the hunt (none for an Empath, whose attacks bring empathic shock), repairs, the bank and foraging.

| Key | Meaning (default) |
| --- | --- |
| `target` | train each task's skills to this mindstate, 0 to 34 (30) |
| `rest_until` | rest until every trained skill drains to this (10) |
| `rest_minutes` | longest rest; 0 is an hour (0) |
| `rest_mode` | `online`, or `logout` to log out for the rest; start `;train` again at the next login (`online`) |
| `task_minutes` | time per task; 0 is no limit (30) |
| `order` | `listed`, or `lowest` for the least-trained task first (`listed`) |
| `safe_rooms` | where to rest, in turn; empty rests where training ended |
| `rest_commands` | sent on arrival at the safe room |
| `cycles` | train-and-rest cycles; 0 is no limit (0) |
| `poll` | seconds between looks at the mindstates (30) |
| `shutdown_minutes` | wind down this close to a game shutdown (3) |
| `top_up` | `on`: a task whose skills have all drained trains again during the rest (`on`) |
| `soul` | `on`: a Paladin's soul deeds in the rests, while below pristine ([soul.md](soul.md)) (`off`) |
| `tdp`, `tdp_reserve` | stat points bought in the rests (`stamina 30`, or `auto` for the guild's order), and the TDPs never spent |
| `heal_fallback`, `plant_room`, `keep_plant` | [healing](#healing) |

## A task

```yaml
tasks:
  - name: hunt
    script: hunt
    skills: [Brawling, Evasion]
    return_word: return
  - name: books
    script: scholarship
    args: [books]
    skills: [Scholarship]
    return_word: return
  - name: bank
    script: bank
  - name: music
    commands: [play my flute]
    pace: 8
    skills: [Performance]
    setup: [get my flute]
    teardown: [stow my flute]
```

| Key | Meaning |
| --- | --- |
| `name`, `skills` | how it is reported; the exp window's names of what it trains |
| `script`, `args` | started as `;<script> <args>` |
| `return_word`, `return_grace` | the word that ends the script gracefully, and the seconds until it is stopped anyway (120; a hunt always gets 600, to sell and bank). With no word it is stopped at once, where it stands |
| `commands`, `pace` | commands sent in turn instead of a script, `pace` seconds apart |
| `setup`, `teardown` | sent before and after |
| `target`, `minutes` | this task's own target and time |
| `when` | `wounded`: only while injured; `favors<10`: only while you hold fewer |
| `helper` and its keys, `plant` | [below](#a-second-character) |

A task with no `skills` runs once a cycle: banking, selling skins, a timed box farm.

## Trainers

Each has its own manual (`;help <name>`). Give each `return_word: return`.

| Script | Trains |
| --- | --- |
| `hunt` | weapons, defenses, magic ([hunting.md](hunting.md)) |
| `athletics` | Athletics |
| `forage` | Outdoorsmanship, Perception |
| `attune` | Attunement |
| `gaze` | Arcana, at a sanowret crystal |
| `astral <shard> round from=<room>` | Astrology, Attunement (a Moon Mage; `return_grace` 1200) |
| `perform` | Performance |
| `scholarship books` | Scholarship |
| `compendium` | First Aid, Scholarship ([firstaid.md](firstaid.md)) |
| `appraise` | Appraisal |
| `boxes` | Locksmithing, on the hunt's boxes |
| `remedies work` | Alchemy, as paid work orders |
| `research` | Attunement, Augmentation, Utility, Warding |
| `listen`, `teach` | a class between two of your characters |

**The almanac:** the profile's `almanac` is studied whenever its ten-minute timer allows, at the next safe point of whatever script is running. `;break almanac` asks for a study sooner.

## A second character

A task can log in another character of yours: a teacher for `;listen`, or an Empath to heal you.

```yaml
  - name: heal
    helper: Uthmor
    helper_script: empath
    helper_args: [lanival]
    helper_room: "7890"
    helper_after: stay
    when: wounded
    minutes: 20
```

| Key | Meaning |
| --- | --- |
| `helper`, `helper_script`, `helper_args` | who, and what they run (`teach` by default) |
| `helper_room` | where both meet |
| `helper_after` | `stay`: stays logged in; `after`: logs out once its script ends; empty: logs out with the task |
| `helper_page` | a wound severity (`severe`): borrow a helper busy with its own `;train` at a wound this bad; empty skips the task |

- With no `script` or `commands` of its own, the task lasts while the helper's script runs.
- A helper on the same account as a logged-in character logs that one out first.
- A teacher with no student for five minutes logs itself out.

## Healing

Bleeding, low health or a bad wound (the profile's `health_floor` and `wound_floor`) is healed before any task or rest. `;tend` comes first, then the plant, then the healers in `heal_fallback`, in order. A healer passed over is said, with the reason.

| `heal_fallback` | Does |
| --- | --- |
| `helper` | the plan's Empath: a task with both a `helper` and `plant: on` |
| `npc` | `;heal npc`, paid |
| `herbs` | `;heal`, with the herbs you carry |
| `buy` | lets the herbs step buy what is missing; not on by default |

**The plant** is an Empath's vela'tohr plant ([healing.md](healing.md#plant-a-velatohr-plant)):

- `plant_room`: a wounded rest goes there, touches it and rests beside it.
- `plant: on` on a task: the task is spent beside it until you are healed. With a `helper` and `helper_page` too, a wound that bad goes to the helper and a lighter one to the plant.
- `keep_plant`, in the Empath's own plan: the room where its `;train` keeps one up.

## Plan well

- **Count the skills moving.** Many pools above 0/34 learn more than one held full; a full pool wastes what it would have learned.
- **The slowest skill sets the rest's length.** A lower `rest_until` means longer rests.
- **A rest online spends rested experience for nothing new.** `rest_mode: logout` avoids it. [experience.md](experience.md) has the figures, and how fast pools drain.
