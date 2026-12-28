# The Trader's kiosk

A Trader's Prosperity in Absentia (PRIA) spell grows a crystal kiosk that buys tied gem pouches and bundles from other players while you are elsewhere. You sell what it bought to a gem shop or a tannery for more than it paid. `;kiosk` keeps one standing, priced and funded.

## ;kiosk

```
;kiosk               at the kiosk's room, a pass now and every 5 minutes
;kiosk markup=55     the markup to hold, -10 to 80
;kiosk room=8266     another room for this run
;kiosk markup=20 ramp=45   raise the markup 5% each time three sellers go to the tanner instead, up to 45; the first sale holds it
;kiosk reserve=100 floor=50   top the reserve up to 100 platinum once it falls under 50
;kiosk tap=20        take out and resell a kind once the kiosk holds 20 platinum of it
;kiosk cutthroat     grow it again whenever one at the same markup is listed first
;kiosk status        the kiosk's report, from any room
;kiosk return        while it runs: finish the pass and end; the kiosk stands
```

- With no words given: markup 55, reserve 100, floor 50, tap 20.
- `cutthroat` waits for half your mana, and 15 minutes between two.
- The room is the profile's `kiosk_room`, or Grisgonda's.
- A pass casts or refreshes the spell, sets the markup, tops up the reserve through `;bank`, and sells what the kiosk bought with Finesse up. It banks the pay.
- It never resells while Trading is mind-locked, since only the resale teaches Trading.
- **Never POKE by hand with a full purse:** it puts in every Kronar you carry.

## How a kiosk works

- PRIA takes 30 to 100 mana, circle 60, after Stellar Collector. 30 mana lasts about an hour.
- Hold the clear tessera when you CAST. It is the kiosk's ledger: lose it, and the money and purchases are gone.
- When the spell ends, nothing is lost: the reserve and the purchases appear in your next kiosk. The markup starts at 0% again.
- It buys while you are in another room, but QUIT shatters it at once. Cast again after a login.
- A room holds six kiosks. They are told apart by their place in the listing (SECOND KIOSK); STUDY says which is yours.
- It works in Kronars in every province.

| Verb | Does |
| --- | --- |
| STUDY | lists the verbs, the markup, and what yours holds |
| PULL / PUSH | markup up / down 5% |
| POKE | puts every Kronar you carry into the reserve (up to 1,000 platinum); repeat to confirm |
| TOUCH | takes the whole reserve back; repeat to confirm |
| RUB | switches TAP between pouches and bundles |
| TAP | hands you what it bought as one crystalline pouch or bundle, up to 500 platinum |
| RELEASE PRIA | ends the kiosk; the ledger keeps everything |

Hold the tessera for anything that moves money. ASK MY TESSERA ABOUT REPORT gives the figures from any room.

## Selling to one

- Hold the tied pouch or bundle and GIVE KIOSK (or SECOND KIOSK). The first GIVE quotes, the second within 10 seconds sells. Do not name the item.
- It pays the item's APPRAISE total times 1 + the markup.
- Short of coin, it pays its whole reserve and hands back the rest, still tied.
- It never buys an untied pouch, or a crystalline one from another kiosk.
- A full sale hands the pouch back empty.

## The money

The kiosk keeps the value of what it bought, not what it paid. The gem shop or tannery pays that value plus your Trader's bonus: at most 50%, or 60% with Finesse up. Cast Finesse before the first appraisal, since the buyer's figure does not change after.

| Markup | Seller gets | Your margin at +50% | at +60% (Finesse) |
| --- | --- | --- | --- |
| −10% | 0.9 × value | +67% | +78% |
| 0% | 1.0 × value | +50% | +60% |
| +40% | 1.4 × value | +7% | +14% |
| +60% | 1.6 × value | −6% | break-even |
| +80% | 1.8 × value | −17% | −11% |

## Which kiosk a seller picks

Sellers running dr-scripts' `sell-loot` go to the highest markup, and on a tie to the kiosk listed first.

- A newly grown kiosk is listed first; a refreshed one keeps its place. RELEASE and cast again to take first place.
- One step above the rest takes every sale while the reserve lasts.
- Listed second at the same markup, you get only what the first cannot pay for.
- A tannery with no kiosk still sees dozens of bundles sold to the tanner in an hour or two.

## Training

Buying teaches you nothing. Reselling teaches Trading at the buyer's quote, not in proportion to the worth: a 25-platinum bundle can teach as much as a 72-platinum pouch. Casting the kiosk trains Utility, Finesse Augmentation.

## The dataset

`uv run python tools/kiosk_backfill.py` reads the game logs into history.db; a rerun adds only what is new.

| Table | One row per |
| --- | --- |
| `kiosk_sales` | sale seen at any kiosk in the room |
| `kiosk_readings` | STUDY: the markup, and for your own the reserve and what it stores |
| `kiosk_resales` | TAP and its sale: value, quote, pay, Finesse, Trading before and after |
