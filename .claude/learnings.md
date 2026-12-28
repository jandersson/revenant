# Learnings for agents working on revenant

What tripped an agent up before, and the way that worked. Read it once per session. Add a line when something new bites: the trap and the way round it in one to three lines, under the topic it belongs to, with an issue number where there is one. The story stays in the issue.

## Editing and committing

- **Edit scripts:** write them with the Write tool and run the file. Python fed from a Bash heredoc loses its backslash escapes (`\n` becomes a newline, `\b` a backspace) and non-ASCII; a hook refuses it.
- Run `ruff format` before writing an exact-match edit against a file you just created; the formatter re-wraps it.
- **Never gate a commit on a piped pytest.** `pytest ... | tail -1 && git commit` runs on tail's exit code. Send the output to a file, keep `$?`, print the tail, and gate on the variable.
- Moving a module a directory deeper breaks every `Path(__file__).parents[n]` in it silently. Grep `__file__` in whatever moves.
- Generated data modules keep `# fmt: off` / `# fmt: on` around the literal, so the generator and `ruff format --check` agree.
- The README has several screenshots. "The screenshot" names none: ask which one before capturing anything.

## Tests

- **Intercept through the script, not the shared module.** `script.discard.droppable = ...` patches `client.game.discard` for every later test in the process. Use monkeypatch, or replace the script's attribute (`script.discard = SimpleNamespace(...)`).
- Scripts ask through `act.ask`, walk through `travel.go`, and train through `trainer.train`. A test sets `script.ask = fake.ask` and passes `db=` and `walk=` to the script's `run()`; the conftest shortens the waits.
- A fake that advances its timeline on every `sleep` gets eaten by inner waits the test did not count. Hold the last state once it is dry, and end the run on a sleep budget.
- On the arena's fake clock (`fast_clock`), a second answer part must be scheduled past the two empty gets an ask spends. A script's own wait loop reads `probe.clock()`, never `time.monotonic()`.
- Two clocks need two fakes: `;train`'s loop is monotonic, a stored record is wall time. One fake serving both hides a mix-up (#491).
- A fake's `waitfor` matches with `re.search`, as the handle does, or it hides an unescaped pattern.
- A fake map uses int room ids, like `MapDB.rooms`; a lookup by text finds nothing and says so quietly.
- Feed a fixture to the parser line by line, newline split off, as `core.py` does. Two lines in one string hide a gluing bug (#175).
- Fixtures shared across files go in `conftest.py`; importing one beside its use is ruff's F811.
- **GUI tests** can pass and still exit 139 on Linux and macOS when a widget or reader thread outlives the QApplication. Join every thread, `deleteLater()` and flush.
- `QSettings("revenant", "revenant")` is the Windows registry whatever `setPath` says. Go through `client_gui.layout_settings()`, which the conftest points at a temp file.
- A bound but not listening socket refuses a connection on Linux and Windows, and times out on macOS. A test that wants a refusing port listens, then closes.

## Sessions, reload and Windows

- **What sees an edit:** a script on its next start; a `client.game` helper (all but `balance.py`) on the next start of a script that uses it; anything else (parser, engine, session) after `;reexec`, on Windows after closing the window and launching again. Detach is not a restart.
- A brand-new module needs no restart; the first script to import it loads it from disk.
- A running script keeps the helper code it started with. The log's "loaded ... (reloaded: [...])" lines say what each got; a traceback's source lines are the current files, so its line numbers can mislead (#181).
- A reloadable module must not import a new name from one that reloads only with the session. Put a shared constant in a game module of its own (`balance.py`).
- `;reexec` on Windows writes the child's errors to `~/.revenant/logs/reexec-<stamp>.err` (#162).
- `;stop all` keeps the background monitors (`KEEP_ON_STOP_ALL`): deathwatch, xp, wealth, sheet, beholder, lnet.
- PowerShell `Stop-Process` kills what `taskkill` silently does not.
- **Relaunching a character from a shell:** close its window with `(Get-Process -Id <gui pid>).CloseMainWindow()`, then start the base interpreter's `pythonw.exe tools/desktop.py <Name>` through `Invoke-CimMethod Win32_Process Create`, so it outlives the shell. The venv's `pythonw.exe` hops through python.exe and opens a console that kills the session when closed.

## Finding out what happened

- **Game logs** (`~/.revenant/logs/game-*.log`) are the record of what the game said. Grep them before assuming a wording, and after every live run.
- **The debug log** (`revenant_client-<Name>-*.log`) has script starts, every script echo and every command a script sent. It never has what the operator typed, so a game line with no send beside it was typed by hand. Match the two logs by the second before blaming a script (#437).
- **When a script misses a line the window shows**, look in the raw log for the `<pushStream id=` around it. Swings and kills come on `combat`, a contract's text and an Empath's TOUCH on `familiar`, a sea mammoth's lines on `atmospherics`. Read them with `streams=`.
- When walks or docks go quiet mid-session, replay the raw log through the parser and find the line after which the signal stops. A bare `&` once broke it (#171).
- Hand tags are separate elements, sent one at a time. Grep `<left` and `<right` on their own.
- GET from the STOW container can glue its "You get ..." to the end of the stow window's `<inv>` line. Grep raw lines whole, never cut to a width.
- Before calling a cast failed, read `--state spells`: the active spells are the outcome.
- INFO's "Wealth:" is the coins carried. The banks are history.db's `wealth` rows of kind `bank`, or BANK ACCOUNT.
- PREMIUM 10 says whether the account is Premium; the walker goes by the profile's `premium` flag.

## The wiki

- Read a page with `uv run python tools/wiki.py "<Title>"`, never a summarizing fetch: a large table does not survive one.
- Item pages 404 under guessed names; shop pages list items with coverage and price.
- A shop page's "RoomID" is the wiki's own number, not the map's. Find the shop by its title in the map before any walk.

## Watching and driving a session

- **Never poll with `;list`,** which echoes in the operator's window every time. Read `--state scripts`, or wait with `--wait-for`.
- `--wait-for` takes one literal piece of a story line, never a regex, and never sees a script's echo.
- A log watch piped through `cut`, or any stage that buffers by the block, delivers nothing: end it at `grep --line-buffered`. On Windows `tail -F` over two logs missed lines even so; poll the state and read each log from its last byte offset.
- **Casting by hand:** PREPARE with `--wait-for "fully prepared to cast"`, then CAST. Polling the casttime reads the old zero, and the spell backfires. After a backfire read HEALTH: nerve damage makes later casts harder.
- **Never park a character in a hunting ground,** not for a minute. Two characters meeting for a GIVE meet in a safe room both may enter; a guild's ground can refuse another guild. Check `room_creatures` before sending anyone there.
- A loop that hunts ends by leaving the ground, whatever ended it.
- "bleeding" in a state read is the alert, whatever the health number says (#499).

## Writing scripts

- **Parsed state lags the story line.** Posture, hands and roundtime arrive after the text. Wait the roundtime out, or send a harmless command (STAND) anyway.
- **Ask into a variable, then test the answer.** `any(w in ask(s, cmd) for w in WORDS)` sends the command once per word.
- A script's line queue fills whether it reads or not, so a parent waiting on a child reads the child's old lines first. `probe.ask` clears it; code that calls `s.get()` after `s.put()` calls `s.clear()` before (#392).
- `waitfor` patterns are regexes: escape dots and brackets.
- `money.parse_wealth` wants the game's own case; a lowercased answer reads as an empty purse.
- Collapse the whitespace before parsing a `familiar` answer; its line breaks may be missing.
- A script that writes parser state writes the parser's whole entry, under the window's own spelling, or nothing (#239, #295).
- A script's words are split on spaces and nothing else: a manual never shows quotes, and the script joins a two-word name.
- A creature's spell lines land in any answer window. Add them to `act.NOISE` the day a ground is first hunted (#489).
- A new "container is full" wording goes in three tables: `items.NO_ROOM`, `hands.STOW_FULL`, `hands.STOW_REFUSED` (#481).

## Naming an item to the game

- **A bare noun takes the first item of that noun,** whatever kind. Say adjective and noun ("bundling rope"), or `#id` when it is held or listed.
- Never three words: `get my massive coal nugget` answers "Please rephrase that command." A size word is no adjective either (#488).
- PUT MY <herb> IN MY MORTAR takes the whole stack. Mortar and pestle fill both hands, so STOW the pestle before fetching anything.
- CRUSH's WITH clause refuses an adjective. Fetch the tool by its whole name, then use the bare noun.
- An ordinal counts within one place: with one contract in hand, READ MY SECOND CONTRACT reads the backpack's second. Stow every one before counting.
- A machine can rename what it makes ("muljin sap" becomes "some crushed muljin"). Read the product's noun off the answer.
- Hand tags can drop an adjective: [protocol.md](../docs/protocol.md#items-by-id).

## Hands, weapons and spells

- WIELD draws a weapon from wherever it is, and a bare SHEATHE puts it back. One that was not WIELDed wants `SHEATHE <weapon> IN <container>`. DRAW is an attack maneuver.
- ATTACK cycles the moves of whatever is in hand, bare hands too, so an answer that belongs to a named move (PUNCH, KICK) can follow ATTACK.
- STOW BOX into a full container leaves the box in a hand. With both hands full every SKIN fails, so count what is carried at the start of every run (#545).
- A wet instrument refuses CLEAN until WIPEd with the cloth, and CLEAN wants it in hand.
- **Learning a spell** takes three asks: ASK <leader> ABOUT MAGIC lists the books, ASK <leader> ABOUT <book> BOOK offers the spells, CHOOSE <spell> SPELL learns one.
- **A ritual spell** is cast at "You feel fully prepared to cast your spell.", not at the ritual's own lines before it. Too early backfires; about 50 seconds after the INVOKE it is lost, focus use included.
- `STUDY SHARD` studies the sky. A Grazhir shard is studied by its name (`study aevargwem`); the rooms are in dr-scripts' `bescort.lic`.

## Shops

| Kind | How it sells |
| --- | --- |
| Catalog merchant (Berolt's, Grek's) | haggling: ORDER quotes, OFFER <amount> closes. A second ORDER or a slow answer spoils the deal |
| Society shop (the Alchemy Society) | ORDER # twice: a quote, then the item in a hand. STOW between purchases |
| Plain shop | BUY takes the first item of the noun, whatever the adjectives say. LOOK ON the display first |
| Surfaces with a clerk (Fenwyrthie's, the skate rack) | GET calls the clerk and quotes, then BUY pays. BUY alone answers "You can't order anything here." |

- Carry no more than the item's price when a wrong pick is possible; a dearer one is then refused.
- `;bank keep=N` changes every foreign coin back. `;bank lirums=300` keeps and tops up a named coin (#507).

## Places and creatures

- **A ground teaches by its creatures' ranks,** not by the kill count. Check `;hunt grounds <rank>` for each skill (#525). Learning registers at once, so 0/34 after a landed cast means the target teaches none.
- The Forest of Night's ossein amalgams teach no Debilitation and no Targeted Magic, but carry more boxes than wood trolls (#489).
- Hara'jaal's Glaren Kweld grass has dozens of rooms under one title and three on the map. By hand: NORTHEAST until a rock is listed, SOUTH, GO TRAIL (#519). Hunt there one step at a time, not between map rooms.
- A creature that vanishes there still holds you ("You can't do that while engaged!"). Wait for it to come out.
- The Faldesu swim (map 1375 to 473) is beyond Athletics 119 with Strength 20, whatever the wiki says. The way back out of its first room is CLIMB BRIDGE (#479).
- A dark room has no title and keeps the last lit room's id. When a walk stops in an unnamed room, LOOK, then take the way back the map lists.
