# Tasks

A task is an errand an NPC gives for coin: ask a giver, accept inside thirty seconds, do it, and get paid. `;task <giver>` runs one end to end.

```
;task cormyn         ask Cormyn and accept the offer
;task                carry on the task in hand, after a stop or a shop's night
;task any            ask the nearest giver who is free (radius=40: at most 40 steps away)
;task loop           task after task until one ends short (radius= too)
;task loop representative   that giver's tasks only
;task history        what each giver has offered: kinds, places, pay, minutes
;task item=basket    carry on when the record of the accept is gone, naming the item
;task return         finish the step in hand and stop
```

## The kinds

| Kind | What `;task` does |
| --- | --- |
| delivery | walks to the recipient, or finds a wanderer with `;seek`, and hands the item over; the recipient pays |
| searching | kneels and searches each room of the area, and brings the find back |
| item recovery | `;hunt task`: hunts the area until a kill drops the item |
| skinning | `;hunt task`: skins the creature until the count is cut |
| foraging | walks to a room with the herb, forages the count, brings it back |
| kill, boss | accepts, says the offer, and leaves it to you |

- Name kinds you do not want in the profile's `task_declines`.
- A recovery or a skinning task needs a weapon in the profile; without one it is left to you.

## Good to know

- **Ten minutes between asks,** per giver, whether you took the last offer or not. `;task` keeps each clock and says the minutes left. A giver also refuses you for about a minute after you asked another.
- **Coin of the far province:** ferries and barges want it, and a plain `;bank` changes it back. `;bank lirums=300` buys and keeps it.
- **A recipient's shut shop** is waited for: the door is tried every fifteen minutes, eight times at most.
- **A walk that ends short** is said; `;task` carries on from there. With hostiles on you it gets away first, never fights on. Hides already cut stay counted.
- **Each GIVE counts one item,** so a skinning hunt keeps the hides loose, never in a bundle. Which piece SKIN takes: [loot.md](loot.md#skins).

By hand: `ASK <giver> FOR TASK`, `ACCEPT TASK` or `DECLINE TASK`, `TASK` for the task in hand, `GIVE <item> TO <person>`. `ASK <giver> FOR TASK CANCEL` gives it up, and starts the same ten minutes.

## Givers

Elanthipedia's Task page lists them. The Crossing has Cormyn (House of Heirlooms), Amfitro (Viper's Nest Inn) and the guild leaders. An Estate Holder representative beside Fang Cove's exit portal gives skinning tasks only.

Every offer is a row in history.db's `tasks` table, with the pay and the time once it ends. `uv run python tools/task_backfill.py` adds older ones from the game logs.
