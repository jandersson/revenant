"""The PyQt6 window: docks, layout, dispatch, rendering.

The window's other halves live beside this module: menus.py (the menus
and what they do) and connection.py (the reader thread, reconnect). So
do the docks' widgets — compass_dock.py (the rose), clocks_dock.py (the
clocks panel), input_strip.py (the command line with its vitals bars,
status strip and timers), map_dock.py (the map) and text_views.py (the
story and stream views, fonts). This file builds the window around them,
restores the saved layout, routes each frame of game text to the widget
or dock it belongs to, appends styled text, and closes the window
(detach, quit).
"""

import argparse
import os
import sys
import time
from functools import partial
from pathlib import Path
from threading import Thread

from PyQt6.QtWidgets import (
    QApplication,
    QDockWidget,
    QMainWindow,
    QMenu,
    QTextBrowser,
)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QTextCharFormat,
    QTextCursor,
)
from PyQt6.QtCore import QEvent, QSettings, Qt, pyqtSignal

from client.ui import crashguard, window_layout

from client.engine.core import Engine
from client.client_logger import ClientLogger
from client.gui.clocks_dock import ClocksPanel
from client.gui import dock_collapse
from client.gui.compass_dock import CompassRose
from client.gui.connection import WindowConnection
from client.gui.injuries_dock import InjuriesPanel
from client.gui.spells_dock import SpellsPanel
from client.gui import jumplist
from client.gui.input_strip import InputStrip
from client.gui.jumplist import APP_USER_MODEL_ID
from client.gui.map_dock import MapView
from client.gui.menus import WindowMenus
from client.gui.text_views import GameTextView, font_for, style_experience_view
from client.ui.highlights import load_rules, spans
from client.ui.inputfocus import click_focuses_input, forwardable
from client.ui.roomids import RoomIdTracker, room_id_suffix
from client.engine.registry import character_for_port
from client.engine.session import AttachedEngine
from client.engine.wire import DEFAULT_HOST, DEFAULT_PORT
from client.settings import load_settings, setting
from client.ui.streamroute import STREAM_WINDOWS as STREAM_WINDOW_TITLES, clears_window


def layout_settings():
    """The window-layout store: QSettings("revenant", "revenant") — the
    registry on Windows, ~/.config on Linux — or the ini file
    REVENANT_QSETTINGS names. The tests set the latter: on Windows the
    two-argument constructor ignores QSettings.setDefaultFormat and
    setPath, so the GUI suite's synthetic "Lanival" layouts had been
    landing in the real registry on every run (found 2026-09-13 under
    #180, when a test's folded docks came back folded in a fresh
    window)."""
    path = os.environ.get("REVENANT_QSETTINGS")
    if path:
        return QSettings(path, QSettings.Format.IniFormat)
    return QSettings("revenant", "revenant")


ICON_PATH = str(Path(__file__).with_name("revenant.svg"))


def claim_taskbar_identity():
    """Windows groups taskbar buttons by AppUserModelID (jumplist.py has
    the story); claiming ours merges the running window with the pinned
    icon."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)


# A dock cleared for a rewrite holds its scroll position for this long:
# the exp stream refill arrives in one burst, a later append is new text.
HOLD_SECONDS = 1.0


class ClientGUI(QMainWindow, WindowMenus, WindowConnection, ClientLogger):
    # Game text arrives on the reader thread, but Qt widgets may only be
    # touched from the GUI thread — hand it over via a queued signal.
    # Args: text, stream id ("" = main window), style ("" = plain).
    game_text = pyqtSignal(str, str, str)

    # Connection status changes also arrive on worker threads (the reader
    # noticing EOF, the reconnect worker) — same rule, same remedy.
    connection_state = pyqtSignal(str)

    # The map database loads on a worker thread (13MB of JSON must not
    # freeze startup); the loaded db arrives here. Args: db (or None
    # when there is none on disk), the local survey overlay's room ids.
    map_ready = pyqtSignal(object, object)

    # style id -> (bold, color). The game's own styling markers, rendered
    # the way Stormfront players expect: amber room names, blue speech.
    # client/ui/textstyle.py keeps the TUI's copy in step.
    STYLE_FORMATS = {
        "roomName": (True, "#d8b465"),
        "bold": (True, None),
        "speech": (False, "#8fc7e8"),
        "whisper": (False, "#8fc7e8"),
        "thought": (False, "#b39ddb"),
        # Ours, not the game's: markup-less lines that must not be
        # missed (the idle check) — see xml_data._ALERT_LINE.
        "alert": (True, "#e05252"),
        # Sent commands, dim: your own (echoed locally) and everyone
        # else's on this session (broadcast by the session).
        "sent": (False, "#8a8a96"),
    }

    # stream id -> dock window title; a stream not listed here has no dock
    # of its own, and its text falls through to the main window. The table
    # lives in client.ui.streamroute, Qt-free, so tests can exercise the
    # routing rules headless (#109).
    STREAM_WINDOWS = STREAM_WINDOW_TITLES

    def __init__(self, engine=None, character=None):
        super().__init__()
        self.log.debug("Initializing ClientGUI instance")
        self.status_bar = self.statusBar()
        self.highlight_rules = load_rules()
        # Who is playing — known up front when the launcher or the
        # session registry says so (`character`), otherwise from the
        # "character" stream — names the title bar and scopes the saved
        # window layout (#74). Known up front, the layout is restored
        # before the first show, the only order Qt has restored every
        # saved dock state safely (#140); learned later, it is applied
        # once, on first identification: a reattach re-states the
        # character and must not stomp a live arrangement.
        self._character = character or None
        self._layout_applied = False
        # The map room id after each room title (client/ui/roomids.py):
        # a cursor parked at the end of the last title line, filled in
        # when the Map dock has resolved the room, if Settings say so.
        self._room_ids = RoomIdTracker()
        self._title_cursor = None
        # A dock's scroll position across a clear-and-refill: the exp
        # stream is rewritten whole on every change, and a reader
        # scrolled up to the top skills was yanked to the bottom each
        # time (the operator, 2026-10-08). {view: (value, following, when)}.
        self._held_scroll = {}
        self._show_room_ids = bool(setting("show_room_ids"))
        self.client = engine if engine is not None else Engine()
        self.__init_ui()
        self.game_text.connect(self.dispatch_game_text)
        self.connection_state.connect(self.status_bar.showMessage)
        # An exception escaping any Qt slot would abort the whole
        # process — PyQt spares only apps with their own excepthook
        # (#94). Emitters go through the queued signals above, so the
        # hook is safe from any thread.
        crashguard.install(
            self.log,
            emit_text=lambda text: self.game_text.emit(f"{text}\n", "", "alert"),
            emit_status=self.connection_state.emit,
        )
        self._reader_thread = None
        self.client.connect()
        self.status_bar.showMessage(getattr(self.client, "description", "Connected"))
        self.input.setEnabled(True)
        self.input.setFocus()
        self.gui_reactor()

    # -- building the window ------------------------------------------------

    def __init_ui(self):
        self.log.debug("Initializing UI")
        self.setWindowTitle("Revenant")
        self.setWindowIcon(QIcon(ICON_PATH))
        # TODO: Update this with some sort of connection string when connected
        self.status_bar.showMessage("Not Connected")

        # Dock creation order and object names are what a saved layout
        # restores onto (#140): keep both stable.
        self.stream_docks = {}
        # A folded dock tabbed into a group caps the group's height;
        # switching the group's tab unfolds it (2026-09-25).
        self.tabifiedDockWidgetActivated.connect(dock_collapse.unfold_group)
        self.__add_output_window()
        self.__add_stream_docks()
        self.__add_compass_dock()
        self.__add_clocks_dock()
        self.__add_map_dock()
        self.__add_injuries_dock()
        self.__add_spells_dock()
        self.__add_input_field()
        self.__add_frame_slots()
        self._apply_text_font()
        self._add_menus()
        self._restore_startup_layout()
        self.show()

    def _restore_startup_layout(self):
        # Window size and dock layout persist between launches. The
        # character's own layout when the character is known up front,
        # the legacy unscoped pair otherwise — restored before the
        # first show (#140). A character learned later, from the
        # "character" frame, gets the hide-restore-show path (#74).
        settings = layout_settings()
        geometry, state, scoped = window_layout.startup_layout(
            settings.value, self._character
        )
        if geometry:
            self.restoreGeometry(geometry)
        if state:
            self.restoreState(state)
        dock_collapse.apply_collapsed(
            self.findChildren(QDockWidget),
            window_layout.startup_collapsed(settings.value, self._character, scoped),
        )
        if scoped:
            self._layout_applied = True
            self.setWindowTitle(f"Revenant — {self._character}")

    def _dock(self, title, widget, object_name=None):
        """A dock on the right, registered under stream_docks so the
        View menu gets its toggle; the object name is what saveState()
        keys the layout by, so it never changes."""
        dock = QDockWidget(title)
        dock.setObjectName(object_name or title)
        dock.setWidget(widget)
        dock_collapse.install(dock)  # the title bar with the fold button (#180)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        self.stream_docks[title] = dock
        return dock

    def _make_view(self):
        return GameTextView(self._follow_link, self)

    def __add_output_window(self):
        self.main_window = self._make_view()
        self.setCentralWidget(self.main_window)
        # The platform font, kept so "use the default" in Settings can
        # restore it after a custom font was applied.
        self._default_text_font = QFont(self.main_window.font())

    # Stream titles a widget dock draws instead of a text view: the
    # Spells dock renders the parser's spell state, not the raw window
    # (#175); the TUI still prints the raw lines under that title.
    WIDGET_DOCKS = ("Spells",)

    def __add_stream_docks(self):
        """One dock window per title in STREAM_WINDOWS, stacked on the
        right — except the titles a widget dock takes (WIDGET_DOCKS)."""
        self.stream_windows = {}
        for title in dict.fromkeys(self.STREAM_WINDOWS.values()):
            if title in self.WIDGET_DOCKS:
                continue
            view = self._make_view()
            if title == "Experience":
                style_experience_view(view)
            else:
                # Timestamps per dock, Talk's on until switched off (#492).
                key = f"timestamps/{title}"
                view.stamps = layout_settings().value(key, title == "Talk", type=bool)
                view.save_stamps = lambda on, key=key: layout_settings().setValue(
                    key, on
                )
            self._dock(title, view)
        for stream, title in self.STREAM_WINDOWS.items():
            if title not in self.WIDGET_DOCKS:
                self.stream_windows[stream] = self.stream_docks[title].widget()

    def __add_compass_dock(self):
        self.compass = CompassRose(send=self.write)
        self._dock("Compass", self.compass)

    def __add_clocks_dock(self):
        self.clocks = ClocksPanel()
        self._dock("Clocks", self.clocks)

    def __add_injuries_dock(self):
        """The game's injuries panel as badges (#163): fed by the
        "injuries" stream, which states the hurt parts on every change."""
        self.injuries = InjuriesPanel()
        self._dock("Injuries", self.injuries)

    def __add_spells_dock(self):
        """The running spells with countdowns and the prepared one
        (#175): fed by the "spells" stream. Keeps the "Spells" object
        name the raw text dock had, so saved layouts keep its place."""
        self.spells = SpellsPanel()
        self._dock("Spells", self.spells)

    def __add_map_dock(self):
        """The visual map (#56): the community map drawn around the
        character, following the "room" stream; a click on a room walks
        there via ;go2. The database loads on a worker thread. On the
        right with the other docks: alone on the left it got whatever
        width the story window left over, a strip (#146)."""
        self.map_view = MapView(send=self.write)
        self._dock("Map", self.map_view)
        self.map_ready.connect(self.map_view.set_database)
        # After the dock has the database (the slot above runs first),
        # a title shown while it was still loading gets its id.
        self.map_ready.connect(self._map_loaded)
        Thread(target=self._load_map_database, daemon=True).start()

    def _map_loaded(self, db, local_ids):
        self._annotate_title(
            self._room_ids.room_resolved(
                self.map_view.room_id, self.map_view.room_title
            )
        )

    def _load_map_database(self):
        """Worker: load the community map (plus the survey overlay's ids)
        and hand it to the dock. A missing database is reported, never
        downloaded here — ;go2 update owns fetching the 13MB."""
        from client.game.mapdb import MapDB, mapdb_path
        from client.ui.maplayout import local_room_ids

        if not mapdb_path().is_file():
            self.map_ready.emit(None, set())
            return
        try:
            db = MapDB.load()
        except (OSError, ValueError):
            self.log.exception("map database failed to load")
            self.map_ready.emit(None, set())
            return
        self.map_ready.emit(db, local_room_ids())

    def __add_input_field(self):
        self.input_strip = InputStrip()
        self.input = self.input_strip.input
        self.input_dock = QDockWidget()
        self.input_dock.setObjectName("Input")
        # TODO: Fix the bottom dock. BottomDock thingy is incompatible with Qt6
        self.input_dock.setAllowedAreas(
            Qt.DockWidgetArea.BottomDockWidgetArea | Qt.DockWidgetArea.TopDockWidgetArea
        )
        self.input_dock.setWidget(self.input_strip)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.input_dock)
        self.input.returnPressed.connect(self.send_input)

    def _apply_text_font(self):
        """Settings' font on the main window, every stream dock, and the
        input line (#118), each view resolved on its own (#132)."""
        settings = load_settings()
        for title, dock in self.stream_docks.items():
            if title in STREAM_WINDOW_TITLES.values():
                dock.widget().setFont(
                    font_for(settings, title, self._default_text_font)
                )
        self.main_window.setFont(font_for(settings, "Main", self._default_text_font))
        self.input.setFont(font_for(settings, "Input", self._default_text_font))

    # -- layout, focus, closing ------------------------------------------------

    def _restore_character_layout(self, name):
        """This character's own saved arrangement, if any — without one
        the legacy layout restored at startup simply stays. Applied
        with the window hidden: dock state restored onto the shown
        window crashed the process at the next setVisible (#124)."""
        settings = layout_settings()
        geometry_key, state_key = window_layout.layout_keys(name)
        if window_layout.apply(
            self, settings.value(geometry_key), settings.value(state_key)
        ):
            dock_collapse.apply_collapsed(
                self.findChildren(QDockWidget),
                window_layout.collapsed_from(
                    settings.value(window_layout.collapsed_key(name))
                ),
            )

    def toggle_dock_of(self, widget):
        """Fold or open the dock holding `widget`; False when no dock
        holds it (the story, the menu bar, nothing focused)."""
        dock = dock_collapse.dock_of(widget)
        return dock is not None and dock_collapse.toggle(dock)

    def toggle_focused_dock(self):
        """View → Collapse/Expand Dock (Ctrl+Shift+D)."""
        return self.toggle_dock_of(QApplication.focusWidget())

    def detach(self):
        """File → Detach: close the window, stay logged in. The session
        keeps the game connection; a new launch reattaches to it."""
        self._detaching = True
        self.close()

    def closeEvent(self, event):
        settings = layout_settings()
        pairs = window_layout.save_pairs(
            self._character,
            self.saveGeometry(),
            self.saveState(),
            dock_collapse.collapsed_names(self.findChildren(QDockWidget)),
        )
        for key, value in pairs.items():
            settings.setValue(key, value)
        # Closing the window means leaving the game — send quit so the
        # character logs out instead of lingering to a link-death, and
        # the session winds down on the resulting EOF. File → Detach
        # skips this, and Settings can turn it off (quit_on_close).
        if not getattr(self, "_detaching", False) and setting("quit_on_close"):
            connection = getattr(self.client, "connection", None)
            if connection is not None:
                try:
                    connection.write(b"quit\n")
                except OSError:
                    pass  # already disconnected: nothing to quit
        super().closeEvent(event)

    def eventFilter(self, obj, event):
        """A click on a game text view without selecting text focuses
        the input line; a printable keystroke that lands on a view is
        typed into the input line instead of being discarded (#150).
        Selections, control chords and scrolling keys stay with the
        view (client/ui/inputfocus.py holds the rule)."""
        if isinstance(obj, QTextBrowser):
            kind = event.type()
            if kind == QEvent.Type.MouseButtonRelease:
                if click_focuses_input(obj.textCursor().hasSelection()):
                    self.input.setFocus()
            elif kind == QEvent.Type.KeyPress:
                chord = (
                    Qt.KeyboardModifier.ControlModifier
                    | Qt.KeyboardModifier.MetaModifier
                )
                if forwardable(event.text(), bool(event.modifiers() & chord)):
                    self.input.setFocus()
                    self.input.insert(event.text())
                    return True
        return super().eventFilter(obj, event)

    def _follow_link(self, command):
        if command:
            self.write(command)

    def contextMenuEvent(self, event):
        context_menu = QMenu(self)
        exit_action = context_menu.addAction("Quit")
        action = context_menu.exec(self.mapToGlobal(event.pos()))

        if action == exit_action:
            self.close()  # through closeEvent: quit the game, save layout

    # -- game text in, commands out ------------------------------------------

    def __add_frame_slots(self):
        """What takes each synthetic stream's frame; a stream not listed
        here is text for a view."""
        strip = self.input_strip
        self.frame_slots = {
            "bell": self._ring_bell,
            "character": self._learn_character,
            "compass": self.compass.set_exits,
            "roundtime": partial(strip.update_timer, "roundtime"),
            "casttime": partial(strip.update_timer, "casttime"),
            "shutdown": strip.update_shutdown,
            "timesync": self._set_server_delta,
            "vitals": strip.update_vitals,
            "indicators": strip.update_indicators,
            "hands": strip.update_hands,
            "injuries": self.injuries.show_frame,
            "spells": self._show_spells,
            "room": self._show_room,
        }

    def dispatch_game_text(self, text: str, stream: str, style: str = ""):
        if stream == "attached":
            return  # the end of the replay, for outside readers (#287)
        if stream == "percWindow":
            # The raw Spells window: the parser reads it and the Spells
            # dock draws the result from the "spells" stream (#175), so
            # neither its lines nor its clear land anywhere here.
            return
        if style == "clear":
            # A clear names one stream, so it is answered before the
            # synthetic streams' frames: the game has its own "room"
            # stream whose clear would otherwise reach the map dock as
            # an empty room frame.
            self._clear_stream(stream)
            return
        if stream in self.frame_slots:
            self.frame_slots[stream](text)
            return
        # An undocked stream's text still belongs in the main window;
        # only the clear control above is stream-exclusive.
        self._append(self.stream_windows.get(stream, self.main_window), text, style)

    def _clear_stream(self, stream):
        """Wipe the stream's window. Streams with no window of their own
        (inv, experience) have nothing to wipe — the main window is not
        a stand-in, or every GET/PUT would blank the story (#109)."""
        if not clears_window(stream):
            return
        view = self.stream_windows[stream]
        bar = view.verticalScrollBar()
        self._held_scroll[view] = (
            bar.value(),
            bar.value() >= bar.maximum() - 4,
            time.monotonic(),
        )
        view.clear()

    def _ring_bell(self, text):
        """The game rang its bell (the idle warning): sound it, as the
        official frontend does (#131). Nothing to display."""
        QApplication.beep()

    def _learn_character(self, text):
        name = text.strip()
        self.setWindowTitle(f"Revenant — {name}" if name else "Revenant")
        self._character = name or self._character
        if name and not self._layout_applied:
            self._layout_applied = True
            self._restore_character_layout(name)

    def _set_server_delta(self, text):
        try:
            self.clocks.server_delta = float(text.strip())
        except ValueError:
            pass  # a malformed delta never breaks the dispatch

    def _show_spells(self, text):
        self.spells.show_frame(text)
        self.input_strip.update_spells(text)  # the prepared spell (#326)

    def _show_room(self, text):
        """uid\\ttitle per room change — the map dock follows it."""
        uid_text, _, title = text.partition("\t")
        uid = int(uid_text) if uid_text.strip().isdigit() else None
        self.map_view.update_room(uid, title.strip())
        self._annotate_title(
            self._room_ids.room_resolved(self.map_view.room_id, title.strip())
        )

    def write_to_main_window(self, text: str):
        if not text.endswith("\n"):
            text = text + "\n"
        self._append(self.main_window, text)

    def _append(self, view, text: str, style: str = ""):
        # Frames carry their own newlines: a line may arrive as several
        # styled pieces, and only the last one ends with "\n".
        scrollbar = view.verticalScrollBar()
        held = self._held_position(view)
        # Follow the text only when the user is already at the bottom;
        # scrolled-up reading must not be yanked back down.
        if held:
            follow = held[1]
        else:
            follow = scrollbar.value() >= scrollbar.maximum() - 4
        cursor = QTextCursor(view.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if view.stamps and view.at_line_start and text.strip():
            self._insert_stamp(cursor)
        # shortcut: a piece holding several lines is stamped once, at its
        # start; split it here if a stamped dock's stream ever sends such.
        view.at_line_start = text.endswith("\n")
        if style.startswith("link:"):
            cursor.insertText(text, self._link_format(style[5:]))
        else:
            self._insert_highlighted(cursor, text, self._style_format(style))
        self._settle(scrollbar, follow, held)
        if view is self.main_window and style == "roomName":
            # Park a cursor before the title's newline; the map id lands
            # there once the room is resolved (or now, if it already is).
            anchor = QTextCursor(view.document())
            anchor.setPosition(cursor.position() - (1 if text.endswith("\n") else 0))
            self._title_cursor = anchor
            self._annotate_title(self._room_ids.title_shown(text))

    def _held_position(self, view):
        """The (value, following, when) of a view just cleared for a
        rewrite (the exp dock): the lines of the refill arrive within
        the hold window. None once that is over."""
        held = self._held_scroll.get(view)
        if held and time.monotonic() - held[2] > HOLD_SECONDS:
            del self._held_scroll[view]
            return None
        return held

    def _insert_stamp(self, cursor):
        stamp = QTextCharFormat()
        stamp.setForeground(QColor(self.STYLE_FORMATS["sent"][1]))
        stamp.setToolTip(self.map_view.room_title or "")
        cursor.insertText(time.strftime("[%H:%M] "), stamp)

    @staticmethod
    def _link_format(command):
        """A <d> command link: clicking sends the command (issue #54)."""
        link = QTextCharFormat()
        link.setAnchor(True)
        link.setAnchorHref(command)
        link.setForeground(QColor("#6db3f2"))
        link.setFontUnderline(True)
        return link

    def _style_format(self, style):
        bold, color = self.STYLE_FORMATS.get(style, (False, None))
        text_format = QTextCharFormat()
        if bold:
            text_format.setFontWeight(QFont.Weight.Bold)
        if color:
            text_format.setForeground(QColor(color))
        return text_format

    def _insert_highlighted(self, cursor, text, text_format):
        """User highlights color just the matched spans, lich-style,
        over whatever base style the piece arrived with."""
        position = 0
        for start, end, rule in spans(text, self.highlight_rules):
            if start > position:
                cursor.insertText(text[position:start], text_format)
            highlight_format = QTextCharFormat(text_format)
            if rule["bold"]:
                highlight_format.setFontWeight(QFont.Weight.Bold)
            if rule["color"]:
                highlight_format.setForeground(QColor(rule["color"]))
            cursor.insertText(text[start:end], highlight_format)
            position = end
        cursor.insertText(text[position:], text_format)

    @staticmethod
    def _settle(scrollbar, follow, held):
        """The bar after an append: at the bottom when following, else
        back where a cleared view's reader was (clamped: the refill is
        still growing), else untouched."""
        if follow:
            scrollbar.setValue(scrollbar.maximum())
        elif held:
            scrollbar.setValue(min(held[0], scrollbar.maximum()))

    def _annotate_title(self, room_id):
        """Append " (1420)" to the last room title, once, when Settings
        show room ids and the tracker handed an id back."""
        if room_id is None or not self._show_room_ids or self._title_cursor is None:
            return
        view = self.main_window
        scrollbar = view.verticalScrollBar()
        follow = scrollbar.value() >= scrollbar.maximum() - 4
        dim = QTextCharFormat()
        dim.setForeground(QColor(self.STYLE_FORMATS["sent"][1]))
        self._title_cursor.insertText(room_id_suffix(room_id), dim)
        self._title_cursor = None
        if follow:
            scrollbar.setValue(scrollbar.maximum())

    def send_input(self):
        text = self.input.text()
        self.write(text)
        self.input.history.record(text)
        # Leave the text selected: plain Enter repeats it, typing
        # replaces it — the classic frontends' feel.
        self.input.selectAll()

    def write(self, write_data: str):
        if self.client.connection is None:
            self.status_bar.showMessage("Not connected yet")
            return
        write_data = write_data + "\n"
        try:
            self.client.connection.write(write_data.encode("ASCII"))
        except OSError:
            # Session mid-;reexec: the old connection is gone and the
            # reader thread is busy reattaching. An exception escaping a
            # Qt slot would take the whole GUI down.
            self.status_bar.showMessage("Connection lost — reattaching, try again")
            return
        # One echo per command, here, whatever sent it — typed, a link
        # click, a compass button. Typed commands used to echo a second
        # time in send_input (#143).
        self._append(self.main_window, f"> {write_data}", "sent")
        self.input.clear()


def main(argv=None):
    argparser = argparse.ArgumentParser(description="Revenant PyQt6 front end")
    argparser.add_argument(
        "--attach",
        nargs="?",
        const=f"{DEFAULT_HOST}:{DEFAULT_PORT}",
        default=None,
        metavar="HOST:PORT",
        help="attach to a running client.engine.session instead of logging in directly",
    )
    args = argparser.parse_args(argv)
    claim_taskbar_identity()  # before any window exists
    app = QApplication(sys.argv[:1])
    jumplist.install()  # the button's "launch another character" tasks (#226)
    # On macOS this also sets the Dock icon for the running app.
    app.setWindowIcon(QIcon(ICON_PATH))
    if args.attach:
        host, _, port = args.attach.rpartition(":")
        engine = AttachedEngine(host or DEFAULT_HOST, int(port))
    else:
        engine = Engine()
    if args.attach:
        character = character_for_port(port)
    else:
        character = os.environ.get("REVENANT_CHARACTER")
    # noqa: F841 -- must outlive app.exec()
    client_app = ClientGUI(engine, character=character)  # noqa: F841
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
