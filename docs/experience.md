# Experience

A skill learns by filling a pool that drains into ranks on a timer, so training well means keeping many pools part full rather than one full. The canon is [Elanthipedia's Experience page](https://elanthipedia.play.net/Experience); `;xp` logs the figures.

## The model

1. **In.** An action the game accepts fills the skill's pool. One too easy for your ranks adds nothing, and a travel climb pays at most once a minute or so.
2. **The pool.** The mindstate, 0 to 34, is how full it is.
3. **Out.** Every 200 seconds the pool pulses into ranks, whatever you do.

A mind-locked skill (34) learns nothing more until it drains. A low mindstate that stays flat means you have outgrown the spot.

## Rested experience

Rested experience triples the ranks each pulse buys while it lasts.

- **Banked:** 1 minute for every 2 without draining: offline, idle, or in deep sleep.
- **Cap:** 4 hours on Standard, 6 on Premium, 8 on Platinum, per cycle of 23½ hours.
- **Spent:** 20 seconds per skill group that pulses with experience. Fewer groups stretch it.
- **SLEEP** once still drains and spends; SLEEP twice banks.

The EXP footer states it, and the Experience dock shows it. On some accounts only a typed EXP does, which `;sheet` sends at login and every three hours.

## How fast a pool drains

Each pulse takes a fixed number of mindstate steps, by where the guild places the skill:

| Tier | Steps a pulse | 34 to 0 |
| --- | --- | --- |
| primary | 1.14 | about 100 min |
| secondary | 0.91 | about 125 min |
| tertiary | 0.65 | about 175 min |

- A tertiary skill under 25 ranks drains as a secondary one.
- Rank, Intelligence and rested experience do not change the rate. Wisdom is assumed to, by the wiki's table; the data is too thin to show it.
- `;train` guesses a rest's length from this.
- **Caveat:** the figures were fitted on one Paladin (`client/game/drain.py`).

A full primary pool at rank 50 is worth about one rank. `tools/experience_fit.py` refits it; above rank 100 the two characters measured got about three times the fit, for no known reason.

## What `;xp` logs

It starts with every session and writes to `~/.revenant/history.db` once a minute. Beholder plots it.

| Table | Rows |
| --- | --- |
| `mindstate` | rank, percent and mindstate per skill; `is_rexp` is 1 while rested experience is spent, NULL when unknown |
| `rested` | the footer's stored, usable and refresh minutes, on every change and every EXP answer |

`;stop xp` opts a session out, `REVENANT_NO_XP=1` every session.

**Caveat:** in older rows `is_rexp` marks too few minutes. For history, use `rested`: the bank is being spent while the lesser of stored and usable is above 0 and a pool drains.
