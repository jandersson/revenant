import logging
import re
import sys
import time
from xml.etree.ElementTree import ParseError, XMLParser

from client.engine.login import simu_login
from client.game.rested import describe as describe_rested
from client.client_logger import ClientLogger
from client.engine.xml_data import LEARNING_RATES, XMLData, describe_exp_mods

LATE_SECONDS = 10  # a prompt this much later than the last one's is logged (#508)


def indicators_frame(indicator: dict) -> str:
    """The "indicators" stream's wire text: the active indicator ids,
    sorted ("IconBLEEDING IconSTANDING"); "" when none. Full state
    every time — absence means off. Shared with session.attach()."""
    return " ".join(
        sorted(name for name, visible in indicator.items() if visible == "y")
    )


def vitals_frame(vitals: dict) -> str:
    """The "vitals" stream's wire text: "health 100 stamina 95 ...",
    in the order the game first sent the bars. Shared with
    session.attach()'s replay to late attachers."""
    return " ".join(f"{vital} {value}" for vital, value in vitals.items())


def injuries_frame(injuries: dict) -> str:
    """The "injuries" stream's wire text: "head wound 1 chest scar 2 ..."
    for every hurt part, sorted by part; "" when nothing is. Full state
    every time — a part left out is clean (#163). Shared with
    session.attach()'s replay."""
    return " ".join(
        f"{part} {kind} {level}" for part, (kind, level) in sorted(injuries.items())
    )


def spells_frame(xml_data) -> str:
    """The "spells" stream's wire text (#175): "prepared<TAB>name" first
    while a spell is prepared, then "name<TAB>minutes" per running
    spell in the window's order (minutes "" when the window gives no
    count), "" when nothing runs or is prepared. Full state every
    time. Shared with session.attach()'s replay."""
    lines = []
    if xml_data.prepared_spell:
        lines.append(f"prepared\t{xml_data.prepared_spell}")
    for name, minutes in xml_data.active_spells.items():
        lines.append(f"{name}\t{'' if minutes is None else minutes}")
    return "\n".join(lines)


def hands_frame(xml_data) -> str:
    """The "hands" stream's wire text: "left name<TAB>right name", a
    half "" when that hand is empty, from the <left>/<right> tags the
    parser keeps. Full state every time; the input strip shows it
    beside the posture (2026-09-25). Shared with session.attach()'s
    replay."""

    def name(held):
        return str(held.get("name") or held.get("noun") or "") if held else ""

    return f"{name(xml_data.left_hand)}\t{name(xml_data.right_hand)}"


def room_frame(xml_data) -> str:
    """The "room" stream's wire text: "uid<TAB>title", either half ""
    when unknown; "" when neither is known. One frame per room change
    from the engine, and stated fresh to late attachers by
    session.attach() (#56) — the map dock and the surveyor follow it."""
    uid, title = xml_data.room_uid, xml_data.room_title
    if uid is None and title is None:
        return ""
    return f"{uid if uid is not None else ''}\t{title or ''}"


# "&" followed by neither an entity name nor a character reference is
# the game's own ampersand, not markup (captured 2026-09-12: the Carousel
# Desk's 'a large bin labeled "Lost & Found"' broke the parser for the
# rest of the session).
_BARE_AMPERSAND = re.compile(r"&(?![A-Za-z]+;|#[0-9]+;|#x[0-9A-Fa-f]+;)")


def escape_bare_ampersands(line: str) -> str:
    return _BARE_AMPERSAND.sub("&amp;", line)


# The game's bytes are Windows-1252, not ASCII: MEDITATE RESEARCH
# PREDICTION's answer carries a curly apostrophe, byte 0x92 ("the
# Barbarian's"), and an ASCII decode raised on it and dropped the whole
# read — 47 times in one evening's session, every PREDICTION research,
# its answer and the exp window's Utility line lost with it (2026-09-26).
# cp1252 is one byte per character, so a read split anywhere decodes the
# same; its five undefined bytes become U+FFFD rather than an error.
GAME_ENCODING = "cp1252"


class Engine(ClientLogger):
    """Parses the game stream into (text, stream, style) segments and
    synthetic state frames. Owns a connection (a SocketClient, logged in
    by connect()); read() drains it once and hands every segment to the
    output callback — the session fans those out to front ends."""

    def __init__(self):
        self._connection = None
        self.xml_data = XMLData()
        self.description = "Connected (direct)"
        # Tail of the last read that didn't end in a newline: a TCP chunk
        # can end mid-line — even mid-tag — and parsing the fragment leaks
        # broken XML into the output. Held here until its line completes.
        self._partial_line = ""
        # What each synthetic stream last said (_changed). "indicators"
        # starts as "" so a fresh engine doesn't emit an empty frame before
        # any indicator parses; "spells" is compared because a pulse wipes
        # and refills the window, a change of state and back (#175).
        self._last_frames = {
            "room": "",
            "roundtime": 0,
            "casttime": 0,
            "character": None,
            "indicators": "",
            "hands": "\t",
            "spells": None,
        }
        # Last emitted server-minus-local clock delta ("timesync"
        # stream, #102); public so session.attach() can state it
        # fresh to late attachers. The delta is only meaningful at
        # the instant a fresh prompt arrives — computing it against a
        # stale prompt makes it decay one second per second, and the
        # first live rollout emitted that decay as a frame-per-second
        # flood. _last_server_time gates on prompt freshness.
        self.timesync_delta = None
        self._last_server_time = 0
        self._last_delta = None  # the previous fresh prompt's delta (#508)

    @property
    def connection(self):
        return self._connection

    @connection.setter
    def connection(self, conn):
        self._connection = conn

    def connect(self):
        try:
            connection = simu_login()
        except Exception as error:
            self.log.error("Could not establish a connection :(")
            self.log.error(error)
            sys.exit(1)
        self.connection = connection

    def read(self, output_callback=None):
        """Drain the connection once: every styled piece, then the
        synthetic frames of what changed, to `output_callback(text,
        stream, style)`; without one the text goes to stdout."""
        printed = []

        def to_console(text, stream, style):
            if style != "clear":
                printed.append(text if not stream else f"[{stream}] {text}")

        show = output_callback or to_console
        emit = output_callback or (lambda text, stream, style: None)

        for line in self._complete_lines():
            # A blank line ("\n\n" in the chunk) has nothing to parse or route.
            if line:
                logging.getLogger("game").info(line)
                self._parse(line)
                self._show_line(line, show)
                self._emit_room(emit)
                self._emit_compass(emit)
                self._emit_exp(emit)

        self._emit_timers(emit)
        self._emit_character(emit)
        self._emit_shutdown(emit)
        self._emit_vitals(emit)
        self._emit_injuries(emit)
        self._emit_spells(emit)
        self._emit_indicators(emit)
        self._emit_hands(emit)
        self._emit_timesync(emit)

        if not output_callback:
            sys.stdout.write("".join(printed))
            sys.stdout.flush()

    def _complete_lines(self):
        """The whole lines received since the last read; an incomplete
        last one is kept back for the next chunk."""
        try:
            read_data = self.connection.read_very_eager().decode(
                GAME_ENCODING, errors="replace"
            )
        except EOFError:
            # No story line of its own: the session (or, in direct mode,
            # the reader's status bar) says what the close meant — one
            # event was three lines once (#152).
            self.log.info("Connection closed")
            raise
        lines = (self._partial_line + read_data).split("\n")
        self._partial_line = lines.pop()  # "" when the chunk ended cleanly
        return lines

    def _parse(self, line):
        depth = len(self.xml_data.active_tags)
        try:
            # Wrap in a synthetic root so multiple top-level
            # self-closing tags on one line (e.g. successive
            # <indicator .../> elements) all get walked. Without
            # this, expat raises ParseError after the first tag
            # and everything else on the line is silently lost.
            # Bare ampersands ("Lost & Found") are escaped first:
            # the game writes them, XML forbids them.
            XMLParser(target=self.xml_data).feed(
                f"<r>{escape_bare_ampersands(line)}</r>"
            )
        except ParseError:
            # A line that failed halfway left its tags open, and an
            # open <component> made every later <compass> look
            # decorative — no arrival frames for the rest of the
            # session, every walk stalled (#171). Close them.
            del self.xml_data.active_tags[depth:]

    def _show_line(self, line, show):
        """The line's styled pieces; the last piece per stream carries the
        newline so front ends never have to guess where lines end.
        Control frames carry none."""
        segments = self.xml_data.route(line)
        final_piece = {
            stream: index
            for index, (stream, _, style) in enumerate(segments)
            if style != "clear"
        }
        for index, (stream, text, style) in enumerate(segments):
            if index == final_piece.get(stream):
                text += "\n"
            show(text, stream, style)

    def _taken(self, flag):
        """The parser's `flag`, lowered."""
        raised = getattr(self.xml_data, flag)
        setattr(self.xml_data, flag, False)
        return raised

    def _changed(self, stream, frame):
        """True when `frame` is not what the stream last said; kept."""
        if frame == self._last_frames[stream]:
            return False
        self._last_frames[stream] = frame
        return True

    def _emit_room(self, emit):
        """One "uid\\ttitle" frame per room change: the surveyor and the
        GUI's map dock (#56) follow it."""
        room = room_frame(self.xml_data)
        if room and self._changed("room", room):
            emit(room, "room", "")

    def _emit_compass(self, emit):
        """The exits, one frame per room — front ends drive their widget
        from it, and scripts treat it as the room-arrival signal
        (identical-exit rooms included)."""
        if self._taken("compass_updated"):
            emit(" ".join(self.xml_data.compass), "compass", "")

    def _emit_exp(self, emit):
        """The exp window: on any change the whole stream again (wipe,
        one line per learning skill, the footers), the pattern the game
        itself uses for resident windows. The rested footer (#176) is
        the window's last line, so its change is a rewrite too."""
        rested = self._taken("rested_updated")
        if not self._taken("exp_updated") and not rested:
            return
        emit("", "exp", "clear")
        for skill in sorted(self.xml_data.experience):
            # .get: a script may seed an entry from an EXP answer
            # (;perform, ;scholarship) — one without a rate took the
            # session down (2026-09-20, #239); a missing field is
            # blank, never a crash.
            entry = self.xml_data.experience[skill]
            # The parser keeps every skill, a cleared one at 0/34
            # (#295); the window, like the game's, lists only the
            # learning ones.
            if entry.get("rate") == LEARNING_RATES[0] or entry.get("mindstate") == 0:
                continue
            emit(
                f"{skill:<18} {entry.get('rank', ''):>5} "
                f"{entry.get('percent', ''):>3}%  {entry.get('rate', '')}\n",
                "exp",
                "",
            )
        if self.xml_data.exp_mods:
            emit(describe_exp_mods(self.xml_data.exp_mods) + "\n", "exp", "")
        if self.xml_data.tdps is not None:
            # The window's own footer lines (#282).
            favors = self.xml_data.favors
            footer = f"TDPs {self.xml_data.tdps}"
            if favors is not None:
                footer += f"   Favors {favors}"
            emit(footer + "\n", "exp", "")
        if self.xml_data.rested:
            emit(describe_rested(self.xml_data.rested) + "\n", "exp", "")

    def _emit_timers(self, emit):
        """Roundtime and casttime: the game states the END as
        server-epoch seconds ("end<TAB>server now" per frame); frontends
        count down from end - now, skew-free. Emitted after the whole
        burst parses, not per line — the fresh <prompt> follows the
        <roundTime> tag in the same burst, and pairing with the
        pre-command prompt would inflate an idle player's first
        roundtime by the idle time."""
        for timer in ("roundtime", "casttime"):
            end = getattr(self.xml_data, timer)
            if self._changed(timer, end):
                now = self.xml_data.server_time or int(time.time())
                emit(f"{end}\t{now}", timer, "")

    def _emit_character(self, emit):
        """Who is logged in, from the game's <app char="..."/> login tag,
        once. The session also replays it to late attachers — see
        attach()."""
        if self.xml_data.name and self._changed("character", self.xml_data.name):
            emit(self.xml_data.name, "character", "")

    def _emit_shutdown(self, emit):
        """The maintenance countdown (#277): "end<TAB>server now" like the
        roundtime frames, once per announcement; the GUI's strip counts
        it down and ;train winds down before it."""
        if not self._taken("shutdown_updated"):
            return
        end, now = self.xml_data.shutdown_at, self.xml_data.server_time
        if end and now:
            emit(f"{end}\t{now}", "shutdown", "")

    def _emit_vitals(self, emit):
        """The game updates its minivitals bars piecemeal; every change
        emits the full accumulated set so frontends always hold complete
        state."""
        if self._taken("vitals_updated"):
            emit(vitals_frame(self.xml_data.vitals), "vitals", "")

    def _emit_injuries(self, emit):
        """The panel the game pushes on every change (#163): the full hurt
        set each time, "" once everything is clean."""
        if self._taken("injuries_updated"):
            emit(injuries_frame(self.xml_data.injuries), "injuries", "")

    def _emit_spells(self, emit):
        """The running spells and the prepared one (#175), for the Spells
        dock's countdowns."""
        if self._taken("spells_updated"):
            frame = spells_frame(self.xml_data)
            if self._changed("spells", frame):
                emit(frame, "spells", "")

    def _emit_indicators(self, emit):
        """Posture, stunned, bleeding, dead, ...: the GUI's status strip
        (#75). Full active set on any change."""
        active = indicators_frame(self.xml_data.indicator)
        if self._changed("indicators", active):
            emit(active, "indicators", "")

    def _emit_hands(self, emit):
        """What the hands hold: the input strip's L/R (2026-09-25)."""
        if self._taken("hands_updated"):
            held = hands_frame(self.xml_data)
            if self._changed("hands", held):
                emit(held, "hands", "")

    def _emit_timesync(self, emit):
        """The server states its own clock on every <prompt>; the frame
        carries server-minus-local seconds so frontends compute server
        time between prompts (the Elanthian clock anchors to it — local
        clock drift stops mattering, #102). Measured ONLY at the instant a
        fresh prompt arrives: against a stale prompt the delta just decays
        one second per second (the first rollout emitted that decay as a
        frame per second, flooding old frontends). Re-emitted when it
        moves more than two seconds — beyond whole-second quantization
        plus network jitter — so it fires effectively once per session on
        a sane machine."""
        server_time = self.xml_data.server_time
        if not server_time or server_time == self._last_server_time:
            return
        self._last_server_time = server_time
        delta = server_time - time.time()
        # A prompt parsed well after the server stamped it: the game's
        # lines reached us late, or the reader was held (#508: a walk
        # stalled while the parser sat 30 s behind the game).
        if self._last_delta is not None and self._last_delta - delta > LATE_SECONDS:
            self.log.warning(
                f"game lines {self._last_delta - delta:.0f}s late: a prompt "
                "parsed long after the server stamped it"
            )
        self._last_delta = delta
        if self.timesync_delta is None or abs(delta - self.timesync_delta) > 2.0:
            self.timesync_delta = delta
            emit(f"{delta:.1f}", "timesync", "")
