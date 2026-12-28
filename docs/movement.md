# Movement

`;go2 <target>` walks the character to any room on the community map by the fastest route. Every script that travels uses the same walker, so this page holds for them too. Ferries, barges and a character's own shortcuts are in [rides.md](rides.md).

## Using ;go2

```
;go2 1234            a map room id
;go2 bank            a map tag (bank, herbalist, npchealer, ...)
;go2 herald street   part of a room title
;go2 home            the profile's home room
;go2 safe            the training plan's first safe room
;go2 direct <target> ignore the avoid list for this trip
;go2                 where the map thinks you are
;go2 update          download a fresh map
```

- The first use downloads the map (~13 MB) into `~/.revenant/mapdb/`. A copy over a week old is fetched again by the next walk; the old one is kept if that fails.
- `;stop go2` stops the walk where it stands.
- `;seek <noun>` finds a wandering NPC the map has no room for: it loops the nearby streets until a room lists it. `town=crossing` (or `dirge`, `shard`) walks that town's wanderers' streets, `area=<place>` every room whose title holds the place.

## What the walk does for you

- **Stands up first.** Overburdened, it stops and says to bank or stow the load.
- **Waits out roundtime** before every step, and sends a step again when the game answers "...wait N seconds."
- **Searches for hidden ways**, up to 15 times.
- **Escapes an engagement** with RETREAT, RETREAT and the step again, once.
- **Checks every room** against the route, and stops rather than guess when it is lost.
- **Goes round a closed way:** a guild or circle gate, an exit the game cannot find, or a climb that failed twice is dropped and the walk planned again.
- **Leaves a room the map has no exits for** by OUT and the compass, and remembers the way in `~/.revenant/mapdb/local.json`.
- **Goes back to a find:** a room where `;forage` or `;task` found something is tagged with it in the same file.

## Rooms to avoid

`avoid_rooms` in `~/.revenant/settings.json` lists `;go2` targets the planner detours around; the default is the cougar grounds. Ratha's Bazaar, a maze whose ways shift, is always avoided. When no clean detour exists, the walk says so and goes through. `;go2 direct` skips the list once.

## Climbs

A climb depends on Athletics ranks, then Agility and Strength, then load, armor and injuries.

- Turned back, the walker stands, stows what the game named as hindering, and tries once more.
- A second refusal closes that way. With no other, it stops and names the choices: a lighter load, more Athletics (`;athletics`), or the long way.
- A climb the map gates by skill ("needs Athletics 540") is skipped when your ranks fall short. If it is the only way, the walk says so and does not set out.
- `;climbexp <obstacle>` tries one climb again and again until it goes, up to 20 times, and logs each try. `;climbexp stats` reads the log, where every walk's climbs are too.

## Caveats

- Circle and guild gates are unknown until the game refuses one. A gate stays closed until the session is relaunched.
- Ways that need a password, citizenship or a spell are treated as closed.
- Inside a sub-room (a Fang Cove tent) the game reports the id of the room outside; the walker goes by the title there.
