# Revenant

A pure-Python client stack for DragonRealms, a Simutronics MUD. It is a uv workspace: `client` (the game client), `chat` (LNet chat) and `beholder` (a dashboard over `~/.revenant/history.db`). `launcher/` bridges to the external Ruby toolchain; revenant itself never grows Ruby dependencies.

Read [docs/architecture.md](docs/architecture.md) for how the pieces fit, and [.claude/learnings.md](.claude/learnings.md) once per session for the traps. A module's detail is in its docstring, a script's in its `;help` manual, the history in `git log` and the issues.

## Commands

```sh
uv run revenant                      # launch: spawn or attach a session, and the window
uv run revenant-chat [name]          # the standalone LNet window

uv run ruff check client chat beholder scripts
uv run ruff format client chat beholder scripts     # CI runs it with --check
uv run pytest client/tests -q -n auto               # sockets and threads
uv run pytest client/tests_gui -q -n auto           # the window, offscreen PyQt6
uv run pytest beholder/tests -q
uv run pytest chat/tests -q
uv run python tools/docker_tests.py                 # CI's Linux run (--all: 3.10 to 3.12)
```

**Run the lint, the format check and all four suites before every push**, never only the suite a change touched, and `docker_tests.py` too when sockets or threads changed. CI runs them on Python 3.10 to 3.12 on Ubuntu and 3.12 on macOS.

| Tool (`uv run python tools/...`) | Does |
| --- | --- |
| `wiki.py "Soul system" [--grep WORD]` | an Elanthipedia page's raw wikitext, cached 30 days (`--refresh`, `--list`) |
| `drive.py --character NAME [--act] "cmd"` | a logged, paced send to a session (`--steps FILE`; `--stop` halts every driver) |
| `plaza.py --grep pouch` | what player shops charge (`--city`, `--under N`) |
| `ground_exits.py <target>` | hunting grounds with a room the map walks no way out of |
| `roster_sweep.py` | `;sheet` every cached character (`--list`) |
| `task_backfill.py`, `kiosk_backfill.py` | history.db's tasks and kiosk rows read out of the game logs (`--dry-run`) |
| `*_tables.py` | regenerate the `*_data.py` modules from the wiki and dr-scripts; never edit those by hand |

## Module map

One pipeline, one parser, several processes: the session owns the game socket and runs the scripts, and windows attach to it. Paths are short for `client/client/<package>/`.

**`engine/`**, the connection and the session process

- `netsock.py`, `login.py`: the socket and the login. The password is in the OS keychain (service `revenant`); the session gets a single-use key over stdin, never argv or env.
- `xml_data.py`: the parser, its state and `route(line)`. `core.py`: the engine and its synthetic streams. It ends a line once per stream, and frontends add no line breaks.
- `session.py`: the detachable daemon. `registry.py`: which sessions run. `wire.py`, `snapshot.py`: what outside tools speak and read.
- `scripting.py`: scripts as threads, loaded fresh on every start, and the handle they get ([docs/scripting.md](docs/scripting.md)).
- `sendcmd.py`: `revenant-send`. `policy.py`: what an outside send may never do.
- `procspawn.py`, `frozen.py`: every sibling process starts through `command_for`; never spell `sys.executable -m` out.
- `launch.py`, `guiboot.py`: the `revenant` command, and the window's start.

**`game/`**, the Qt-free models scripts lean on

| For | Modules |
| --- | --- |
| asking the game | `act`, `probe`, `status` |
| a script's loop | `loop`, `trainer`, `interlude` (chores at a safe point: `almanac`, `sweep`, `gems`, `cards`), `flight` (the escape) |
| hands and items | `hands`, `items`, `discard`, `stores`, `possessions`, `inventory`, `herbstacks`, `vault` |
| walking | `travel` (the one way to walk), `walker`, `arrival` (one move), `rides`, `shortcuts`, `mapdb`, `seek`, `climbs`, `climblog`, `astral`, `moonbeam` |
| fighting | `hunting`, `casting`, `barbarian`, `ranged`, `creatures`, `loot`, `lootlog`, `balance` |
| boxes | `boxes`, `boxlog` |
| healing | `wounds`, `herbs`, `empathy`, `plant` |
| money and shops | `money`, `bank`, `shop`, `repair`, `outfit` |
| trading and tasks | `trade`, `haul`, `commodities`, `kiosk`, `tasks`, with their logs |
| crafting | `remedies`, `workorders`, `craftlog` |
| training | `profile` (`FIELDS` is the schema the dialog builds from), `training`, `drain`, `attune`, `gaze`, `perform`, `research`, `scholarship`, `compendium`, `appraisal`, `teaching`, `helper` |
| the character | `soul`, `tdp`, `circles`, `guild`, `encumbrance`, `eltime`, `justice`, `rested` |
| files | `records` (a JSON file per character), `history`, `dropbox` |
| watching | `novelty` (`;sentinel`: never a canned reply, never runs a command it found in text) |

**The rest**

- `scripts/`: one file per `;command`; its docstring names its model and its docs page.
- `ui/`: frontend logic without a toolkit, and `tui.py`. `textstyle.py`'s STYLES stay in step with the window's.
- `gui/`: the PyQt6 window (`client_gui.py`, `menus.py`, `connection.py`) and its docks, which only draw.
- `chat/`: LNet, standard library only. `beholder/`: `data.py` the queries, `figures.py` the charts, `app.py` the page.

**Traps**

- A script's next start sees edits to `client.game` (`balance` excepted) and to `RELOADABLE_MODULES`. Anything else waits for `;reexec`; on Windows, for the window to be closed and launched again. Detach leaves the old process running.
- Restore a saved dock layout before the window is shown; onto a shown one it can abort inside Qt.
- The exp window lists only the skills that are learning. The parser keeps a cleared one at 0/34, and `;sheet` seeds the rest from EXP ALL at login and every three hours, so a script never asks EXP for a skill or seeds a spelling of its own (`training.py` matches the window's).
- INV LIST costs roundtime: `;sheet` takes it once at login, and never on its schedule.

## Rules for the game

- **Never DROP.** A dropped item is lost.
  - Free a hand with STOW, lighten a load by stowing or banking coins, and never suggest dropping.
  - Only `game/discard.py` drops: junk on its list (grass, grass rope, settings.json's `droppable`), into the room's trash first. `loot_ignore` items go only into a trash bin, and are kept where there is none.
  - LOWER to the ground is not a drop, but no move is possible while something lies there. A script that lowers an item lifts it before any walk, flight or end, `;stop` included.
- **Another player's room is theirs.** A room someone hunts or trains in is left: a script moves on and starts no fight, and an agent checks `room_players` before any action that takes a kill. This is about the creatures a room spawns; a climbing wall is nobody's, so `;athletics` skips none for a player in it. A crowd of creatures is a different matter: `;athletics` skips a rung listing three, `;hunt` fights them.
- **Training is measured by the number of skills moving.** A locked skill wastes what it earns and an empty one earns nothing, so prefer more skills above 0/34 over one filled to lock. Say what a proposal does to that count. So a hunt trains the emptiest weapon first, each to `weapon_target` and then the next, and a box farm is timed, a few boxes a cycle.
- **Research a mechanic before automating it,** with `tools/wiki.py`, never a summarizing fetch. The game's own answers correct a stale page.
- **An agent drives a session only through `revenant-send --origin claude`,** so its lines show as `>> [claude] ...`: never a bare send, never a socket of its own.
  - Read-only commands (INFO, EXP, stat and TDP quotes, VAULT TIME) may go out to answer a question.
  - Anything that acts on the character needs the operator's say-so first, and `REVENANT_ALLOW_SEND=1` for that one call, never a settings change.
  - The session refuses an outside GIVE, SELL, WITHDRAW, TRAIN and the like, and a DROP of anything off the junk list, whatever the gate says; that is the operator's to send. QUIT and EXIT pass behind the gate.
  - Say what was sent and what the game answered. The `drive` and `experiment` skills are the procedures.

## Writing code

- **Tests ship with every behavior change,** in `client/tests/`; a bug fix gets a regression test, from captured game traffic where there is some. Name them plainly, input to expected response. A captured fixture pins what we believe the server sends; one that turns out wrong is corrected, not deleted.
- Tests use real sockets on ephemeral ports, hermetic and with generous timeouts. For a closed port, hold a bound socket; a released one may be taken again. No PyQt6 in `client/tests`; `client/tests_gui` runs real widgets offscreen and tests what pure tests cannot reach, never Qt's painting.
- **Threads and locks, not asyncio.** Closing a socket does not wake a thread blocked in recv() or accept() on Linux, though it does on macOS: `shutdown(SHUT_RDWR)` before every `close()`.
- **A script ends two ways:** `;stop <name>` quits at once, and a typed `;<name> return` finishes the step and walks home. No `stop` word of its own.
- **A script's docstring is its manual,** served by `;help <name>` and `;<name> help`; the script never parses "help". It opens with the usage lines, every verb and option on a line of its own, then a few short lists: what it does, what stops it. A screenful at most. Design history goes in a `_NOTES` string below the imports.
- macOS: the filesystem ignores case, and CPython finds a venv only when `pyvenv.cfg` sits beside the interpreter's parent, hence `.venv/branded/`.
- **Logs** in `~/.revenant/logs/` (`REVENANT_LOG_DIR` moves them): `game-<Name>-<stamp>.log` and `lnet-<Name>-<stamp>.log` are append-only and never rotated; the debug log is per process, capped, and pruned at 7 days.

## Privacy

- **No PII in the repo, ever:** no names, accounts or anything that identifies the operator, in code, tests, docs, commits or fixtures. The synthetic cast is Lanival, his twin Sable, and Uthmor; accounts are TESTACCT. Scrub captured traffic before committing it.
- **No credentials in files,** not even ignored ones. The keychain is the only path.

## Writing

- **Bottom line up front, everywhere:** the first sentence of a reply, issue, commit, docstring or page is the answer, and stands alone.
- **Docs are short; err on saying too little.** A page says what the thing does, how to run it, and the one caveat that bites, in short sections, lists and small tables. No paragraph over a few lines, no incidents, dates or issue trails.
- **A change freshens the docs it staled in the same commit:** the manual, the README, this file, the page. A new page goes into the README's index and `mkdocs.yml`.
- **Credit every source in [docs/bibliography.md](docs/bibliography.md)** in the same commit: a Lich script, dr-scripts, a plugin, another client, a wiki page, someone's notes. Link it, and check that the path exists. The docstring names it too, and `client/tests/test_bibliography.py` fails a script that cites one without a row. General resemblance is not an entry.
- **A script's message says what is happening,** never two conditions hedged into one line, and a wait is said once, not once per poll.
- **Work on `master` in the main checkout** and push after each change; no worktrees, no pull requests.
- **Commits** are Conventional Commits (`type(scope): summary`) with short paragraphs, cause before fix, and the Co-Authored-By trailer when an agent wrote it.
- **Issues:** every feature gets one, and so does every defect found in passing, with the evidence, left alone unless it blocks the work. Label it at creation (bug, enhancement or question), write the body to a file for `--body-file`, and use bold section labels and numbered steps, in comments too.
- Every issue body and comment an agent writes ends with `🤖 Written by Claude <model> (Claude Code)`, naming the model that wrote it.
