# Commodities

`;commodities` reads a Trader's commodity pits and carries a good from the pit where it is cheap to one where it is dear. Every board it reads is logged, so prices and stock can be watched before money goes in.

```
;commodities          walk to each pit, the nearest first, and read its board
;commodities read     read the board of the pit you stand in
;commodities plan     the best trade from each pit, by boards under 6 hours old; sends nothing
;commodities trade    buy the best at the nearest pit, walk it to the buyer's town, sell it there
```

| Pit | Room | Shipment clerk | The animal waits at |
| --- | --- | --- | --- |
| The Crossing | Traders' Guild, The Pit (19275) | Shipment Center (8916) | Commerce Avenue |
| Arthe Dale | Swotting Hall, Trader's Pit (9000) | Trader's Center (8999) | Cul-de-sac |
| Leth Deriel | Eshar's Trading Post, The Pit (13550) | Main Room (9004) | Oakenheart Circle |

## How a trade works

- **Buy** with ORDER <n> <good> at the pit clerk: the board price plus the guild's cut, about 3%. The guild lends a pack animal, a caravan for a large load.
- **Carry** it: the animal follows you, rides Alfren's Ferry, and will not come indoors.
- **Sell** with SELL <n> <good> at the other town's shipment clerk, at its board price. The pit clerk does not buy.
- **Stock words** (`Surplus!`, `Good Stores`, `Going Fast`, `Nearly Out!`, `*SOLD OUT!*`) stand for ranges of units. A pit with a surplus buys none.

`trade` buys only what the seller surely holds and the buyer surely takes, and only for 2,000 Kronars clear or more. It reads the buyer's board again before selling; a good now in surplus, or below what you paid, stays on the animal. Stopped on the way, it carries on when started beside the animal.

## What it earns

On one evening's boards a good often cost a third more at another pit, but the widest gaps nearly all ended in a surplus. The few trades worth carrying would have cleared 4,000 to 9,000 Kronars each. The one made, 556 bins of charcoal, cleared 6,918 in 4 minutes.

## The log

In history.db, `commodities` has one row per good per board read, `commodity_trades` one per trade, in copper Kronars.
