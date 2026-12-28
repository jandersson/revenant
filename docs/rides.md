# Rides and shortcuts

Every walk boards the ferries and ships on its route by itself, and takes a character's own shortcut when that beats the walk. The walker is described in [movement.md](movement.md).

## The rides

| Ride | Between | Fare | Longest wait |
| --- | --- | --- | --- |
| Faldesu ferry | the Crossing's North Road and Riverhaven | 30 Lirums; a young character may ride on debt | 15 min |
| Alfren's Ferry | the Crossing and the Segoltha's south bank, the way to Leth Deriel and Shard | 35 Kronars | 15 min |
| Obsidian Pass gondola | the two platforms over the Chasm | free | 10 min |
| Throne City barge | Riverhaven's Salt Yard and Throne City's Stone Docks | 120 Lirums | 15 min |
| Langenfirth barge | Riverhaven's pier and Langenfirth's wharf | 65 Lirums | 15 min |
| Ain Ghazal ferry | the Haalikshal Highway by Hibarnhvidar and Ain Ghazal | | 15 min |
| Sand barge | Hvaral's Dry Dock and Muspar'i's Barge Platform | free | 30 min |
| The Jolas | Mer'Kresh's Wharf End and Hara'jaal's Sumilo Dock | free | 1 h |
| Sea mammoths | Fang Cove's dock and Ratha's Shore Walk, or Acenamacra's pier | free | 20 min |

- **The fare:** turned away for it, the walk runs `;bank` for the coin the captain named and plans again, once.
- **The planner** counts a ride as five minutes, so a land route wins where one exists.
- **Not rideable yet:** the airships, and the Tasia'zaul from Ratha to Hara'jaal. `;harajaal` gets you to its dock behind the guard's bribe (`;harajaal quest` on a first trip).

## Skipping a ride with Athletics

| Athletics | Instead of | Way |
| --- | --- | --- |
| 300 | the Faldesu ferry | a swim, the Marsh's Stone Road to Riverhaven's Stone Bridge |
| 350 | Alfren's Ferry | a swim, Fisherman's Trail to the Segoltha's north bank |
| 540 | the gondola | six climbs below it |

The walker takes no armor off to swim, so empty your hands of anything heavy.

## Fang Cove

- The towns' meeting portals open only with `premium` in the profile (the account has Premium).
- The exit portal returns you to the town you came in by, so a walk never plans through Fang Cove from outside, except on to a mammoth.
- **Estate Holder ring:** name it in the profile's `estate_ring` (`copper band`) and wear it. PUSH takes you to Fang Cove, outdoors only, when that saves about 300 steps or is the only way. From inside, PULL returns you to the room you last pushed from. Each works once an hour.

## A Moon Mage's shortcuts

**A moonbeam to come back to.**

```
;moonbeam            focus a beam where you stand (outdoors), on the moon with the most time left
;moonbeam teleport   return to it from afar
```

- Every walk teleports to a beam on record when that beats the walk.
- Teleport on a moon that is down kills. The moon and the beam are checked first, and nothing is cast if either is gone.
- `mana=` sets the mana; the default is the most DISCERN allows.

**The Astral Plane, from one Grazhir shard to another**, in about four minutes.

```
;astral <shard>         cross from the shard you stand at (from=<shard> walks to one first)
;astral list            the shards learned
;astral learn <shard>   walk there and study it until it is learned
```

- From the 100th circle it starts in any room, and every walk crosses to a learned shard when that is faster or the only way. Run `;astral list` once so the walks know your shards.
- `harness=` sets the mana held (100).

## Places with a way of their own

- **Arnshal Keep's west gate** (Fornsted to Hvaral) wants a passport. The walker shows yours, or fetches a new one at Therenborough's Ibec Hall first.
- **The ice road** (Shard to Hibarnhvidar) is walked with an eleven-second pause a step, so nobody slips. With ice skates in the profile (`skates`, and `footwear` for what they replace) the walker changes into them and skips the pauses. The Crossing's Town Green Pond sells skates in winter: GET SKATES FROM RACK, then BUY.
- **Seord Kerwaith's stone wall**, on the way there, is a hidden door; the walker opens it.
- **Hara'jaal's Glaren Kweld grass** is a maze of dozens of rooms under one title. The walker crosses it by its landmarks, also when the walk begins lost in it.
