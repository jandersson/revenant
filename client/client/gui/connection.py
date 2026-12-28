"""The window's connection: the reader thread and File → Reconnect.

`WindowConnection` is mixed into client_gui.py's ClientGUI. A worker
thread here reaches the widgets only through the window's queued
signals, `game_text` and `connection_state`.
"""

from threading import Thread

from client.engine import reader
from client.engine.session import AttachedEngine


class WindowConnection:
    def gui_reactor(self):
        def output_loop():
            # reader.pump surfaces EOF and crashes in the status bar —
            # a dead reader must never leave the window claiming
            # Connected (#96). Ending the thread re-arms File →
            # Reconnect (reconnect() checks is_alive).
            reader.pump(
                lambda: self.client.read(output_callback=self.game_text.emit),
                self.connection_state.emit,
                self.log,
            )

        self._reader_thread = Thread(target=output_loop, daemon=True)
        self._reader_thread.start()

    def reconnect(self):
        """File → Reconnect: bring a dead frontend back into the game.

        Attaches to a session if one is listening; otherwise gathers login
        (keychain first, dialog if needed — GUI thread, so the dialog may
        show) and spawns a fresh session, then reattaches from a worker
        thread so the wait never freezes the window."""
        if self._reader_thread is not None and self._reader_thread.is_alive():
            self._say_connected()
            return
        if not isinstance(self.client, AttachedEngine):
            # Direct mode has no session to respawn; log in again.
            self._say("reconnect: logging in again (direct mode) ...")
            Thread(target=self._reconnect_direct, daemon=True).start()
            return
        from client.engine.launch import (
            session_running,
            spawn_session,
            wait_for_session,
        )

        process = None
        if not session_running(self.client.host, self.client.port):
            try:
                account, character, key = self._gather_login()
            except SystemExit:
                self._say("reconnect: cancelled")
                return
            process = spawn_session(
                self.client.host,
                self.client.port,
                character,
                key=key,
                account=account,
            )
        self._say(
            "reconnect: attaching to the session ..."
            if process is None
            else "reconnect: no session was listening — starting one and attaching ..."
        )
        Thread(
            target=self._finish_reconnect,
            args=(process, wait_for_session),
            daemon=True,
        ).start()

    def _say_connected(self):
        """The reader is up: the session is fine, or it dropped and the
        reader is reattaching by itself. Say which in the story, not
        only the status bar — a click that only changed the status bar
        read as "does nothing" (#120)."""
        if getattr(self.client, "reattaching", False):
            self._say(
                "reconnect: the session dropped and the window is "
                "reattaching now — give it ten seconds"
            )
        elif isinstance(self.client, AttachedEngine):
            self._say(
                f"reconnect: already connected to the session on "
                f"{self.client.host}:{self.client.port} — nothing to do"
            )
        else:
            self._say("reconnect: already connected to the game — nothing to do")

    def _gather_login(self):
        """(account, character, key) for this window's character, on the
        account that owns it — gather_login(None) took the saved login
        default and logged the account's other character in (2026-09-19).
        SystemExit when the login is cancelled."""
        from client.engine.launch import (
            account_for_character,
            gather_login,
            load_login_defaults,
        )

        character = self._character or None
        if character:
            account = account_for_character(load_login_defaults(), character)
        else:
            account = None
            self._say(
                "reconnect: this window never learned its character — "
                "logging in the saved default"
            )
        return gather_login(character, account=account)

    def _say(self, text):
        """A line in the story window and the status bar both: what the
        reconnect is doing, where it cannot be missed (#120)."""
        self._append(self.main_window, f"{text}\n", "sent")
        self.status_bar.showMessage(text)

    def _finish_reconnect(self, process, wait_for_session):
        try:
            if process is not None:
                wait_for_session(process, self.client.host, self.client.port)
        except SystemExit as error:
            self.game_text.emit(f"reconnect failed: {error}\n", "", "alert")
            self.connection_state.emit(str(error))
            return
        if not self.client.reattach():
            self.game_text.emit(
                "reconnect failed: no session came up on "
                f"{self.client.host}:{self.client.port}\n",
                "",
                "alert",
            )
            self.connection_state.emit("Reconnect failed — no session came up")
            return
        self.game_text.emit("reconnect: attached\n", "", "sent")
        self.connection_state.emit(self.client.description)
        self.gui_reactor()

    def _reconnect_direct(self):
        try:
            self.client.connect()
        except SystemExit:
            self.game_text.emit(
                "reconnect failed: login did not complete\n", "", "alert"
            )
            self.connection_state.emit("Reconnect failed — login did not complete")
            return
        self.connection_state.emit(getattr(self.client, "description", "Connected"))
        self.gui_reactor()
