<p align="center">
  <img src="client/client/gui/revenant.svg" width="128" alt="The revenant icon: Elanthia's three moons — black Katamba ringed in miasma, crimson Yavash, blue Xibar, and the shards of Grazhir">
</p>

# Revenant

A Python client for [DragonRealms](https://www.play.net/dr/): a detachable game session with a script engine, a PyQt6 window, an experience-history dashboard, and an LNet chat client. Hobby-grade, built for fun, and not a replacement for anything.

## Install and first run

The quickest way is a packaged build from the [Releases](https://github.com/jandersson/revenant/releases) page: a Windows installer or a macOS disk image, no Python needed.

From source you need [git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/getting-started/installation/) and a DragonRealms account:

```sh
git clone https://github.com/jandersson/revenant.git
cd revenant
uv sync          # creates .venv and installs everything, Python included if needed
uv run revenant  # first run: a login window
```

Run the commands from the repository root. The login window asks for your account, password and character. Tick *remember* and the password goes to your OS keychain, never to a file; the next `uv run revenant` logs straight in.

- **Windows:** a Start Menu shortcut that opens the character picker, pinnable to the taskbar:

  ```powershell
  powershell -ExecutionPolicy Bypass -File tools/install_shortcut.ps1
  ```

- **macOS:** `uv run python tools/build_app.py` builds `~/Applications/Revenant.app`.

[running.md](docs/running.md) goes on from here: several characters at once, quitting versus detaching, settings and logs.

## The client

![The game window, live: a Moon Mage in the Observatory's third level, the guild register scrolled past, three attempts to find a burp command (burp, brap, belch: please rephrase), the map drawn around the room, the compass lit with the exits, Thoughts, Arrivals and Deaths in their docks, the Elanthian clocks, and the vitals bars above the input line](docs/screenshot.png)

One session per character, any number of windows attached to it. The session logs in, owns the game connection and runs the scripts, so they keep running with no window open. The window shows the game's own styling and clickable links, puts the map's room id after each room name (`[The Crossing, Town Green] (1420)`, the id `;go2` takes), and keeps the rest in docks:

- **Experience**: rank, percent and mindstate of each learning skill.
- **Map**: the community map around you; click a room to walk there.
- **Injuries**: wounds and scars on a body diagram, live.
- **Spells**: the active spells with their time left, and the one prepared.
- **Compass, Clocks, Thoughts, Arrivals, Deaths, Group, Talk**: clickable exits, the Elanthian calendar, the game's side streams.
- **Input line**: roundtime and casttime countdowns, vitals, posture and status, command history.

`;help` lists every bundled script, and `;help <name>` prints its manual. The main ones:

| Script | What it does |
|---|---|
| `;go2` | walks to a room on the community map |
| `;train` | runs the trainers a per-character plan names, then rests while the skills drain |
| `;hunt` | hunts from a per-character profile (File → Character Profile…) |
| `;heal`, `;tend`, `;empath` | treats wounds and bleeding; an Empath's healing |
| `;task` | runs an NPC's errands for coin |
| `;trade`, `;commodities`, `;kiosk` | a Trader's caravans, commodity pits and kiosk |
| `;deathwatch` | watches for a death while you are away |
| `;xp`, `;sheet`, `;wealth` | log experience, the character sheet and money to history.db |

A script of your own is a Python file in [scripts/](scripts/) that defines `main(s)`: [scripting.md](docs/scripting.md).

## Driven by an LLM

![The game window, live, while Claude buys a Paladin a weapon for a new skill: ;go2 walking him north through the Crossing to Milgrym's Weapons, then dim ">> [claude] look on rack", ">> [claude] appraise sledgehammer on rack" (it trains the large blunt skill, though it sits on the two-handed rack), ">> [claude] buy sledgehammer" and ">> [claude] put my sledgehammer in my backpack" lines, each followed by the game's answer; the Experience dock beside the story; the Thoughts dock's LNet chat rewritten among the synthetic cast and other players' deaths blanked](docs/claude-driven.png)

An AI agent can play alongside you. `revenant-send` puts one command into a running session and prints what the game answered, and every window shows the line as `>> [claude] …`, so you can always tell the agent's commands from your own.

The agent is kept on a short leash:

- Read-only commands (INFO, EXP, WEALTH, HEALTH) always pass.
- Anything that acts on the character needs the send gate opened for that one call.
- The session refuses an outside GIVE, SELL, WITHDRAW, TRAIN or DROP whatever the gate says, unless a file of yours allows that verb for the character.

Any agent that can run a shell command can use it; [running.md](docs/running.md#sending-commands-from-outside) has the details. The repository is set up for coding agents too: [AGENTS.md](AGENTS.md) holds the conventions, the `drive` and `experiment` [skills](.claude/skills/) the procedures for acting on a character and testing a mechanic, and [.claude/learnings.md](.claude/learnings.md) what went wrong before.

## Beholder

![The beholder dashboard over a Trader's day and a half: the character dropdown; the skills-moving chart, three skills overnight, nine or ten through the morning's research and trading, then Trading alone; the skills multi-select with ten chosen; and the mindstate over time as ten strips, one per skill on a shared time axis, each in its own colour and named at its right end: the magic skills jumping to 34 as research projects break through and draining after, the rested-experience windows shaded in every strip and named once in the legend, Trading filling and draining on its own at the end](docs/beholder.png?v=4)

A browser dashboard over the history every session logs to `~/.revenant/history.db`: mindstate and rank over time per character and skill, plus the sheet snapshots (stats, circle, wealth, inventory) and the circle gates. View → Experience History embeds it in the client, `;beholder` opens it in a browser, `uv run beholder` runs it by hand. See [beholder/README.md](beholder/README.md).

## Chat

![The standalone chat window: LNet's welcome, then Lanival's whole circle on the DRPrime channel — Sable, Glacis, Uthmor, Arhat, Ka'len, Nissa, Eerayn, Sildua, and Teiro getting untuned by the operator — a private exchange with Sable, and a ;chat on command being typed; the status bar reads Connected as Lanival](docs/chat-troop.png?v=3)

`uv run revenant-chat` opens a window on LNet, the Lich project's chat server, as one of your characters; `;lnet` brings the same chat into the game window's Thoughts dock.

> **LNet's rule: only log in as a character who is in the game right now.** Being there as a character who is not is a bannable offence, so open the window only while that character plays, and close it when they log out.

Commands and passwords: [chat.md](docs/chat.md).

## Docs

| For | Pages |
| --- | --- |
| running it | [running](docs/running.md), [chat](docs/chat.md) |
| getting around | [movement](docs/movement.md), [rides and shortcuts](docs/rides.md), [vault](docs/vault.md), [encumbrance](docs/encumbrance.md), [the clock](docs/eltime.md) |
| hunting | [hunting](docs/hunting.md), [loot, skins and boxes](docs/loot.md), [combat](docs/combat.md) |
| staying alive | [healing](docs/healing.md), [wounds](docs/wounds.md), [death](docs/death.md), [favors](docs/favors.md) |
| training | [training](docs/training.md), [experience](docs/experience.md), [circles](docs/circles.md), [First Aid](docs/firstaid.md) |
| coin | [tasks](docs/tasks.md), [trading](docs/trade.md), [caravan contracts](docs/caravans.md), [commodities](docs/commodities.md), [the Trader's kiosk](docs/kiosk.md), [player shops](docs/shops.md), [between characters](docs/social.md) |
| a guild | [Paladin](docs/paladin.md), [the soul](docs/soul.md), [Barbarian](docs/barbarian.md) |
| building on it | [scripting](docs/scripting.md), [architecture](docs/architecture.md), [the game protocol](docs/protocol.md), [why Python](docs/why-python.md), [Saga](docs/saga.md), [sources](docs/bibliography.md) |

[launcher/](launcher/) starts the external Lich and ProfanityFE side by side, a template rather than a tool.

## About

Revenant is a hobby, built for fun and for the author's own play. It is inspired by Lich and the community's scripts, and exists because nothing like them existed for Python; [docs/why-python.md](docs/why-python.md) records the trade. The client, GUI, chat client and beholder were hand-written and working years before any AI was involved (the history runs from 2018). Since spring 2026 much of the new code is written with Claude Code, and the commit history says which; it speeds up delivery, and the direction is the author's.

Expect to read code before running anything. Shout out to [Pylanthia](https://github.com/robbintt/pylanthia), a great related project.

## Friends

Revenant stands on the DragonRealms community's open work, and credit belongs where the work was done. These are the repositories worth knowing; several are direct dependencies.

- [robbintt/pylanthia](https://github.com/robbintt/pylanthia) — a threaded Python DragonRealms client for headless use: the other Python take on this game, and an early inspiration.
- [elanthia-online/lich-5](https://github.com/elanthia-online/lich-5) — Lich, the scripting engine most of the DR world runs on. Revenant's session-and-scripts split is modeled on it, and `;lnet` is a 1:1 port of `lnet.lic`.
- [elanthia-online/dr-scripts](https://github.com/elanthia-online/dr-scripts) — the community's Lich scripts for DragonRealms: the reference for what a script ecosystem grows into, and where the `;`-command habits come from.
- [elanthia-online/mapdb-backup-dr](https://github.com/elanthia-online/mapdb-backup-dr) — the community map. Downloaded on first use of `;go2` and refreshed weekly, never vendored.
- [elanthia-online/ProfanityFE](https://github.com/elanthia-online/ProfanityFE) — the terminal frontend [launcher/](launcher/) pairs with Lich. Revenant's own is `revenant-tui`.
- [elanthia-online/illthorn](https://github.com/elanthia-online/illthorn) — an Electron frontend for Lich.
- [elanthia-online/Lichborne](https://github.com/elanthia-online/Lichborne) — a community-driven DragonRealms client for Lich users.
- [GenieClient/Genie4](https://github.com/GenieClient/Genie4) — Genie, the .NET frontend, with its own script language and plugin scene.
- [elanthia-online/dr-spell-trees](https://github.com/elanthia-online/dr-spell-trees) — Graphviz spell trees, one per guild.
- [elanthia-online/simu-rewards](https://github.com/elanthia-online/simu-rewards) — a GitHub Action that claims the daily Simutronics rewards.
- [Elanthipedia](https://elanthipedia.play.net/) — not a repository, but every mechanic Revenant automates was read up there first.

Shout out to Atanamir, who helped get `;reply` working on LNet.

[docs/bibliography.md](docs/bibliography.md) credits each feature's sources individually.

## License

MIT (see [client/pyproject.toml](client/pyproject.toml)).
