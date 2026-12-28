# Trading with ;trade

`;trade` runs a Trader's caravan contracts: it takes a contract, has the caravan lead to its town, collects the pay, and goes again. How contracts pay and which way of trading earns most is in [caravans.md](caravans.md).

```
;trade                one contract at a time, within the province
;trade circuit        a contract from every town of the province at once; earns the most
;trade interprovince  contracts for another province, where a broker offers one
;trade go <town>      take the caravan to a town's outpost, then stop
;trade history        per route: contracts, lost ones, pay and profit in Kronars, minutes
;trade return         while it runs: deliver what is held, return the caravan, stop
;trade pause          while it runs: the same, but keep the caravan
```

## Before you start

- Stand at an outpost with your caravan. With none, `;trade` rents one at the clerk.
- Wear or carry a feedbag with grass in it. The caravan is fed before every lead, and `;trade` forages more grass on the way until the bag holds 60.
- `;trade` does not fight. You follow the caravan on the road; watch the window.

## Where it runs

| Province | Towns | Coin |
| --- | --- | --- |
| Zoluren | the Crossing, Arthe Dale, Stone Clan, Dirge, Wolf Clan, Tiger Clan, Leth Deriel | Kronars |
| Ilithi | Shard, Fayrin's Rest, Steelclaw Clan, Darkling Wood | Dokoras |
| Forfedhdar | Hibarnhvidar, Boar Clan, Raven's Point, Ain Ghazal | Dokoras |
| Therengia | Riverhaven, Therenborough, Langenfirth | Lirums |
| Therengia, past the Ker'Leor forest | Fornsted, Hvaral, Muspar'i, among themselves only | Lirums |

- Between provinces: Zoluren and Ilithi by Leth Deriel and the gondola, the Crossing and Riverhaven by Dirge and the Faldesu ferry. Brokers sit in the Crossing, Shard and Riverhaven.
- The caravan boards the ferries, the gondola and the sand barge with you. `;trade` fetches the fare, and the passport for Arnshal Keep's gate.
- A contract for a town outside these routes, or between Forfedhdar and another province, is left with you, unloaded. Plain `;trade` goes on as a circuit; `;trade interprovince` stops.

## What each stop does

1. Hand in the contract for this town and get paid.
2. In a town with a teller near the clerk, bank all but 20,000 copper of the province's coin.
3. Take the next contract. A minister's charge is owed to that town and paid before its next contract, so you may stop with dues owed. A broker's is paid at once. A short purse is filled at a teller.
4. The clerk loads the crate; the caravan is fed and led on.

A crate no clerk will pay for, because its contract expired, is taken off the caravan at the next stop.

## Training on the road

You follow the caravan through any roundtime, so a lead is time to train. The profile's `lead_training` names the scripts: `perform`, `appraise`, `research`. They run one at a time, the emptiest skill first, once the feedbag is full. `research` cannot share a lead with `perform`. A change to the profile applies from the next lead.

Every contract is a row in history.db's `contracts` table.
