# Loot, skins and boxes

Each kill of a [hunt](hunting.md) is skinned and searched; coins, gems and boxes are picked up, plus what the profile names. Nothing is ever dropped: junk goes into a room's trash bin or stays in the container.

## Profile keys

| Key | What it does |
| --- | --- |
| `skin` | skin each kill, with a worn knife, else the weapon in hand |
| `bundle` | put skins on a worn bundling rope (free at any tannery) |
| `loot_container` | where loot and skins go |
| `gem_pouch` | where gems go |
| `card_case`, `dira_case` | worn cases for trading cards and Imperial diras |
| `loot_additions` | nouns also picked up |
| `loot_subtractions` | nouns never picked up; out of a box they go in the room's trash |
| `loot_ignore` | loot not worth keeping, never picked up and trashed out of boxes; the default is the common metals |
| `loot_sweep` | beside a bin, trash what `loot_ignore` names from the loot container (off). It takes metals and whole names only, never a lone word like `needle` |
| `box_limit` | boxes carried at most (0: no limit) |

`loot_ignore` holds the end of an item's name (`embroidery needle`) or a lone metal (`copper` for any copper nugget or bar).

## Chores done along the way

Whatever script is running does these at its next safe point. `;break` asks for one now.

| Chore | Now | What happens |
| --- | --- | --- |
| loose gems | `;break gems` | moved into the pouch; a full pouch is passed over for the next |
| trading cards, diras | `;break cards`, `;break dira` | into their cases, with both hands empty |
| the sweep | `;break sweep` | only lists what `loot_sweep` would trash; run it before turning that on |

Gem pouches are kept for `;appraise`, never sold.

## Skins

- The first skin starts a bundle from the bundling rope, wherever it is carried; later skins go straight into it.
- `;skins` sells the bundle and keeps the rope. A Trader's kiosk in the tannery that pays more than the tanner gets it instead.
- A skin that did not fit the bundle is stowed loose. `;skins` names it but does not sell it.

A creature may carry a skin, a part, a bone or an organ, and a bare SKIN takes the part first: a storm bull gives its horn, not its hide.

- `ARRANGE <corpse> FOR SKIN` (or `PART`, `BONE`, `ORGAN`) picks the piece. It makes the cut harder and the result better; past your skill, SKIN fails. `ARRANGE ALL` needs a crafting technique (Leather Tanning Expertise or Basic Bone Collecting).
- `;hunt` ARRANGEs only on a skinning task, once before each SKIN.

## Boxes

- Each hunt starts by counting the boxes in the loot container and in hand, so `box_limit` holds across runs.
- A full container stops the pickups for the run, and says so. `;boxes` opens the boxes.
- When a creature's last three boxes all went back unopened, the hunt leaves its boxes until your Locksmithing is 10 ranks higher. A `boxes` style takes them all.

## What a ground yields

A hunt ends with what each creature carried: `searched by creature — s'lai scout x15: 1 box(es), 6 with coins`. `;hunt grounds` shows your measured box rate for each zone, or the wiki's word where you have none.

| Table in history.db | One row per |
| --- | --- |
| `loot` | search: creature, ground, what it held |
| `hunts` | hunt: minutes on the ground, kills, boxes, coins |
| `box_drops` | box picked up: item id, creature, ground |
| `box_contents` | box opened: trap, lock, coins, items, where it came from |
| `box_attempts` | IDENTIFY, DISARM, PICK or OPEN: the answer, the lockpick, your Locksmithing, the seconds |

A box is matched to its creature by its item id, which holds within one login. After that it goes to the ground of the boxes found since the last `;boxes` run, if they all came from one.
