# Revenant Client

The game client: a session process that owns the connection to [DragonRealms](https://www.play.net/dr/) and runs scripts, and a PyQt6 window that attaches to it. Start it from the repository root with `uv run revenant`.

- **Using it:** [running.md](../docs/running.md), and the [root README](../README.md) for the rest of the docs.
- **How it fits together:** [architecture.md](../docs/architecture.md), and [protocol.md](../docs/protocol.md) for what the game sends.
- **Writing a script:** [scripting.md](../docs/scripting.md).

## Layout

| Path | Holds |
| --- | --- |
| [client/engine/](client/engine/) | the connection, login, parser, engine, session and script engine |
| [client/game/](client/game/) | the Qt-free models scripts lean on: travel, hunting, healing, training, money |
| [client/ui/](client/ui/) | frontend logic without a toolkit, and the terminal client |
| [client/gui/](client/gui/) | the PyQt6 window, its docks and dialogs |
| [client/settings.py](client/settings.py) | `~/.revenant/settings.json`, shared by all |
| [tests/](tests/) | the Qt-free suite: captured traffic, sockets, every script's logic |
| [tests_gui/](tests_gui/) | the window and docks on Qt's offscreen platform, no display needed |

## Without the launcher

```sh
uv run python -m client.engine.session            # the session alone; keeps running
uv run python -m client.gui.client_gui --attach   # a window for it (HOST:PORT, default 127.0.0.1:4242)
uv run revenant --direct                          # login and window in one process
```

`REVENANT_SESSION_PORT` sets the port, `REVENANT_ACCOUNT` and `REVENANT_CHARACTER` answer the login's first two questions, and `REVENANT_SCRIPTS` names another scripts folder. The password comes from the OS keychain (`uv run keyring set revenant YOURACCOUNT`), or is asked for and used once.

## Tests

```sh
uv run pytest client/tests -q -n auto
uv run pytest client/tests_gui -q -n auto
```
