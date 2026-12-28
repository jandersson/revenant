# Healing

Stop bleeding with `;tend`, heal wounds with herbs through `;heal`, and go to an NPC healer or an Empath for what herbs cannot touch. An Empath character heals others with `;empath`.

| Damage | Answer |
| --- | --- |
| External bleeding | `;tend` |
| Internal bleeding, poison, disease, lost vitality | an Empath: `;heal <empath>` |
| Fresh wounds, external or internal | herbs (`;heal`), or an NPC healer |
| Nerve damage ("twitching") | an NPC healer, or an Empath |
| Scars | an Empath; NPC healers leave them |

How HEALTH's words are read is in [wounds.md](wounds.md), and what `;train` does about a wound in [training.md](training.md#healing).

## ;tend

```
;tend         watch: tend every bleeder, worst first, whenever bleeding starts
;tend once    one pass
```

It trains First Aid as it goes. Internal bleeders are left alone.

## ;heal: herbs

```
;heal              use a carried herb for each wound
;heal list         the wounds, their herbs and the shop; nothing used
;heal buy          buy the missing herbs too, with coins from the teller
;heal floor=minor  only wounds this bad or worse (default insignificant)
```

- One herb per wound area and kind; it heals over time.
- In the Crossing the herbalist is Mauriga's Botanicals, about 800 to 1,000 Kronars a herb. The Alchemy Society's herbs are crafting stock, not remedies.
- A herb bag (Berolt's Dry Goods, 81 Kronars) keeps herbs out of the backpack: wear it and send `STORE HERBS IN BAG`.

## ;heal npc: the hospital

```
;heal npc          the nearest NPC healer
;heal quentin      by name: quentin (Shard), arthianna (Leth Deriel), fraethis (Riverhaven)
```

- It walks there, lies down, lets the healer work part by part, and says what was paid and what is left.
- The healer takes the province's coin; with none of it, yours is exchanged first. An empty purse stops it before the walk.
- It sets your demeanor to FRIENDLY, and it stays so.
- The Crossing has no NPC healer.
- Healers leave scars and minor wounds. A herb eaten just before can make the healer skip that part.

## ;heal &lt;empath&gt;: an Empath of your own

```
;heal uthmor        log in your Empath, walk them to you, be healed, log them out
;heal uthmor stay   ... and leave them logged in
```

- It heals everything the Empath can take.
- Another character logged in on the Empath's account is logged out first.
- An Empath already logged in is used, and left logged in. One running a script such as `;train` is not: stop it there first.

## Player Empaths

Ask aloud in the Empaths' Guild courtyard (`;go2 5713` in the Crossing). An Empath who touches you heals everything, usually for free. The asking is yours; no script does it.

## ;empath: healing as an Empath

```
;empath Lanival          touch, take every wound, then heal yourself
;empath Lanival take     the transfers only
;empath Lanival parts    one wound at a time instead of TAKE EVERYTHING
;empath self             heal your own wounds and scars, worst first
;empath ... mana=15      mana per cast (15)
```

- A lodged arrow or a parasite is tended out of the patient first.
- Poison, disease and lost vitality are taken only when `;sheet` has recorded the spell that cures them.
- Taking a wound bares its scar, so it touches again, up to three rounds.
- The transfers end when the game warns that one would kill the Empath, or when the patient leaves. Then the Empath heals itself, down to a fifth of its mana.

## ;plant: a vela'tohr plant

An Empath's plant heals any other guild's character who touches it and stays in its room.

```
;plant 7890          walk there, take the old plant's wounds, cast a new one
;plant tend 7890     take its wounds and heal yourself, no cast
;plant mana=500      mana prepared (500, about an hour of plant)
;plant focus=phial   the ritual focus (phial)
```

- Under 50% mana it says so and casts nothing. The plant ends when its Empath logs out.
- The plant keeps every wound it heals and withers at its limit. Only its Empath's touch takes them back, so tend it.
- A phial lasts 40 casts. A new one is the deep purple glass phial at Herilo's Artifacts in the Crossing (`;go2 19152`, 3,750 Kronars).
- `;train` keeps a plant up by itself with `keep_plant` ([training.md](training.md#healing)).
