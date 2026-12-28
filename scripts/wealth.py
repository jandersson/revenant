"""Track your money: the BANK ACCOUNT report now and every few hours:  ;wealth

    ;wealth          (autostarts) ask BANK ACCOUNT after login and every 3 hours,
                     log every branch, and keep listening for tellers
    ;wealth now      ask again now — typed at the running script, or from cold
                     for one report and out

BANK ACCOUNT works from anywhere: a local runs to the Estate Holders'
Council and comes back with a slip listing every branch (captured
2026-09-12, "You flag down a local you know works with the Estate
Holders' Council ..."); the option is free on a Premium account and an
urchin-runner (SimuCoins) service otherwise, so a silent answer is
reported as such and not retried until the next interval — except a
BANK ACCOUNT the game refused for roundtime ("...wait 1 seconds."),
asked again once the seconds have passed (#268). A character with no
account gets the slip with zero totals and "You have no open bank
accounts!" (captured 2026-09-26): that ends the report with nothing on
deposit, said so, and WEALTH and the summary follow as for any other —
it read as a silent answer and drew the Premium advice until #330.
The first ask waits START_DELAY (45 s) past the start, clear of the
autostarted ;sheet's login INV LIST, whose roundtime refused a BANK
ACCOUNT sent in the same second (#330). Each branch
line becomes a `bank` wealth row in ~/.revenant/history.db (the branch
in the `bank` column, the report's own copper total as the amount; its
Totals block is skipped, the branches add up to it); WEALTH follows
(INFO's Wealth and Debt blocks without the character sheet), its
carried coin and provincial debt logged as `carried` and `debt` rows
(the shape ;sheet writes), and the two are echoed as a summary per
currency as a list: its net, then each bank, carrying and owing, each
amount in its largest coin. A teller's balance
line ("Your current balance is ...", "As expected, there are ...")
heard in passing is logged the same way. The beholder Wealth view
reads the table, newest row per item. Stop with:  ;stop wealth;
REVENANT_NO_WEALTH=1 or the Settings dialog turns the autostart off.

Balance grammar per lich's common-money (amounts like "1 platinum,
3 gold, 5 silver and 2 copper" convert at 10000/1000/100/10/1).
"""

import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from client.game import probe
from client.game.history import database_path as history_database_path
from client.game.money import parse_wealth, phrase, short, to_copper

INTERVAL = 3 * 3600  # seconds between BANK ACCOUNT asks
# Seconds after the start before the first ask: past the login noise and
# ;sheet's INV LIST (sent about 20 s in, 3-4 s of roundtime), which
# refused a BANK ACCOUNT sent in the same second (#330, 2026-09-26).
START_DELAY = 45
REPORT_WAIT = 20  # seconds a report gets to arrive before it counts as none
REPORT_SETTLE = 3  # seconds of silence after a branch line that end a report
PURSE_SECONDS = 3  # WEALTH's answer, opening window
PURSE_TAIL = 1.5  # ... and the tail past its (nonexistent) roundtime
NO_REPORT = (
    "bank account gave no report — the ACCOUNT option is free on a Premium "
    "account and an urchin-runner service otherwise"
)
clock = time.monotonic  # tests replace it

_BALANCE = re.compile(
    r"(?:current balance is|As expected, there are) "
    r"(?P<amounts>.+?) (?P<currency>Kronars?|Lirums?|Dokoras?)\b"
)
# A branch line of the BANK ACCOUNT report: name, the copper total,
# a bar, the denominations, the currency last. The Totals block's
# lines end in a denomination, not a currency, so they never match.
_DEPOSIT = re.compile(
    r"^\s*(?P<bank>[A-Za-z][A-Za-z' \-]*?):\s+(?P<copper>\d+)\s*\|\s.*?"
    r"\b(?P<currency>Kronars|Lirums|Dokoras)\s*$"
)
_REPORT_END = re.compile(r"You have \d+ open bank accounts?")
# The report of a character with no account: zero totals, then this
# (captured 2026-09-26, #330) — a report of nothing, not a silence.
_NO_ACCOUNTS = re.compile(r"You have no open bank accounts")
NO_ACCOUNTS = "no bank account open — nothing on deposit"
# BANK ACCOUNT sent inside a roundtime did not run (#268, 2026-09-21):
# "...wait 1 seconds." — asked again once the seconds have passed.
_WAIT = re.compile(r"^\.\.\.wait (\d+) seconds?\.")
WAIT_PAD = 0.5


def parse_balance(line):
    """(currency, copper) from a teller's balance line, or None."""
    match = _BALANCE.search(line)
    if not match:
        return None
    total = to_copper(match.group("amounts"))
    currency = match.group("currency")
    if not currency.endswith("s"):
        currency += "s"
    return currency, total


def parse_deposit(line):
    """(bank, currency, copper) from a BANK ACCOUNT branch line, or None."""
    match = _DEPOSIT.match(line)
    if not match:
        return None
    return (
        match.group("bank").strip(),
        match.group("currency"),
        int(match.group("copper")),
    )


def database_path() -> Path:
    return history_database_path()


SCHEMA = """
CREATE TABLE IF NOT EXISTS wealth (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    logged_at TEXT NOT NULL,
    character_name TEXT NOT NULL,
    kind TEXT NOT NULL,
    currency TEXT NOT NULL,
    copper INTEGER NOT NULL,
    bank TEXT
)
"""


def ensure_schema(connection):
    """The table, and the `bank` column on a table from before it."""
    connection.execute(SCHEMA)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(wealth)")}
    if "bank" not in columns:
        connection.execute("ALTER TABLE wealth ADD COLUMN bank TEXT")
    connection.commit()


def record(connection, character, currency, copper, bank=None, logged_at=None):
    """One `bank` row; a report's branches share a logged_at."""
    ensure_schema(connection)
    connection.execute(
        "INSERT INTO wealth (logged_at, character_name, kind, currency, copper, bank)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (
            logged_at or datetime.now(timezone.utc).isoformat(),
            character,
            "bank",
            currency,
            copper,
            bank,
        ),
    )
    connection.commit()


def record_held(connection, character, wealth, logged_at=None):
    """WEALTH's carried and debt as `carried`/`debt` rows, one per
    currency, the shape ;sheet writes; {(kind, currency): copper}."""
    ensure_schema(connection)
    stamp = logged_at or datetime.now(timezone.utc).isoformat()
    held = {}
    for kind in ("carried", "debt"):
        for currency, copper in wealth.get(kind, {}).items():
            connection.execute(
                "INSERT INTO wealth (logged_at, character_name, kind, currency, copper)"
                " VALUES (?, ?, ?, ?, ?)",
                (stamp, character, kind, currency, copper),
            )
            held[(kind, currency)] = copper
    connection.commit()
    return held


def latest_carried_and_debt(connection, character):
    """{(kind, currency): copper} — the newest carried and debt rows
    logged, per currency (;sheet's from INFO or this script's from WEALTH)."""
    ensure_schema(connection)
    latest = {}
    for kind, currency, copper in connection.execute(
        "SELECT kind, currency, copper FROM wealth"
        " WHERE character_name = ? AND kind IN ('carried', 'debt')"
        " ORDER BY logged_at, seq",
        (character,),
    ):
        latest[(kind, currency)] = copper
    return latest


def summary(report, held):
    """The money as a list (the operator, 2026-10-12: "people like
    lists"): a heading per currency with its net, then a line per bank
    branch, largest first, and the coins carried and owed when there are
    any; each amount money.short's. No column padding: the main window's
    font is proportional, where padded columns drift.
    report is {(bank, currency): copper}; held is latest_carried_and_debt's."""
    blocks = []
    currencies = sorted({c for _, c in report} | {c for _, c in held})
    for currency in currencies:
        branches = {b: v for (b, c), v in report.items() if c == currency}
        carried = held.get(("carried", currency), 0)
        owed = held.get(("debt", currency), 0)
        if not (sum(branches.values()) or carried or owed):
            continue  # a currency the character has nothing in
        rows = sorted(branches.items(), key=lambda kv: -kv[1])
        rows += [
            (label, v) for label, v in (("carrying", carried), ("owing", owed)) if v
        ]
        net = sum(branches.values()) + carried - owed
        blocks.append((f"{currency}: {short(net)} net", rows))
    lines = []
    for heading, rows in blocks:
        lines.append(heading)
        lines.extend(f"  {label}  {short(copper)}" for label, copper in rows)
    return lines


class Ledger:
    """The connection the rows go to, when to ask next, and the BANK
    ACCOUNT report being read."""

    def __init__(self, connection, character, next_ask):
        self.connection = connection
        self.character = character
        self.next_ask = next_ask
        self.clear()

    def clear(self):
        self.asked_at = None  # when the last BANK ACCOUNT went out, until answered
        self.report = {}  # (bank, currency): copper
        self.report_stamp = None
        self.last_branch_at = None

    @property
    def unanswered(self):
        """A BANK ACCOUNT is out and no branch has come back."""
        return self.asked_at is not None and not self.report


def ask_account(s, ledger):
    s.put("bank account")
    ledger.asked_at, ledger.next_ask = clock(), clock() + INTERVAL
    ledger.report, ledger.report_stamp = {}, None


def finish(s, ledger):
    """The report is in: WEALTH for what is carried and owed right now
    (logged like ;sheet's), then the summary of both."""
    held = record_held(
        ledger.connection,
        ledger.character,
        parse_wealth(probe.ask(s, "wealth", PURSE_SECONDS, PURSE_TAIL)),
    )
    if not held:  # WEALTH went unanswered: the newest logged figures
        held = latest_carried_and_debt(ledger.connection, ledger.character)
    if lines := summary(ledger.report, held):
        # One block, one prefix: the list reads as a list in the window.
        s.echo("\n".join(["wealth:", *lines]))
    ledger.clear()


def on_silence(s, ledger):
    """A second without a line: True when it ends the report, or the wait
    for one."""
    if ledger.report:
        if ledger.last_branch_at and clock() - ledger.last_branch_at > REPORT_SETTLE:
            finish(s, ledger)
            return True
    elif ledger.asked_at and clock() - ledger.asked_at > REPORT_WAIT:
        s.echo(f"wealth: {NO_REPORT}")
        ledger.asked_at = None
        return True
    return False


def on_line(s, ledger, line):
    """A game line read for a balance, a branch or the report's end: True
    when it ends the report."""
    held_back = _WAIT.match(line.strip())
    if held_back and ledger.unanswered:
        # BANK ACCOUNT went out inside a roundtime and did not
        # run (#268, 2026-09-21): ask again once it has passed.
        ledger.next_ask = clock() + int(held_back.group(1)) + WAIT_PAD
        ledger.asked_at = None
    elif balance := parse_balance(line):
        currency, copper = balance
        record(ledger.connection, ledger.character, currency, copper)
        s.echo(f"bank balance noted: {phrase(copper, currency)}")
    elif "on deposit" in line:
        ledger.report_stamp = datetime.now(timezone.utc).isoformat()
    elif deposit := parse_deposit(line):
        note_branch(ledger, *deposit)
    elif ledger.report and _REPORT_END.search(line):
        finish(s, ledger)
        return True
    elif ledger.unanswered and _NO_ACCOUNTS.search(line):
        s.echo(f"wealth: {NO_ACCOUNTS}")
        finish(s, ledger)
        return True
    return False


def note_branch(ledger, bank, currency, copper):
    record(
        ledger.connection,
        ledger.character,
        currency,
        copper,
        bank=bank,
        logged_at=ledger.report_stamp,
    )
    ledger.report[(bank, currency)] = copper
    ledger.last_branch_at = clock()


def main(s):
    character = (
        (s.state.name if s.state else None)
        or os.environ.get("REVENANT_CHARACTER")
        or "unknown"
    )
    once = "now" in [str(arg).lower() for arg in (s.args or [])]
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    if not once:
        s.echo(
            "tracking money — BANK ACCOUNT now and every 3 hours, tellers "
            "overheard; ;wealth now asks again, ;stop wealth stops"
        )
    ledger = Ledger(connection, character, clock() + (0 if once else START_DELAY))
    try:
        while True:
            request = s.command(timeout=0)
            if request is not None and "now" in request.lower():
                ledger.next_ask = clock()
            if clock() >= ledger.next_ask:
                ask_account(s, ledger)
            line = s.get(timeout=1)
            if line is None:
                over = on_silence(s, ledger)
            else:
                over = on_line(s, ledger, line)
            if over and once:
                return
    finally:
        connection.close()
