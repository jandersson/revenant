"""The window's File and View menus, and what their entries do.

`WindowMenus` is mixed into client_gui.py's ClientGUI: the entries act
on the window itself, its highlight rules, fonts, status bar and docks.
"""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QDockWidget

from client.settings import load_settings, save_settings, setting, settings_path
from client.ui.highlights import highlights_path, load_rules

DASHBOARD_URL = "http://127.0.0.1:8050"

# Qt WebEngine wants importing before the QApplication exists; absence
# is fine (the dashboard falls back to the system browser).
try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
except ImportError:  # pragma: no cover — depends on the install
    QWebEngineView = None


class WindowMenus:
    def _add_menus(self):
        self._add_file_menu()
        self._add_view_menu()

    def _action(self, text, tip, slot, shortcut=None):
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(shortcut)
        action.setStatusTip(tip)
        action.triggered.connect(slot)
        return action

    def _add_file_menu(self):
        # Exit goes through close() so closeEvent runs: geometry is
        # saved and the game gets its quit.
        exit_action = self._action(
            "&Exit", "Quit the game and close the window", self.close, "Ctrl+Q"
        )
        exit_action.setIcon(QIcon("exit.png"))

        menu = self.menuBar().addMenu("&File")
        for action in (
            self._action(
                "&Reconnect",
                "Start or attach to a game session after a disconnect",
                self.reconnect,
                "Ctrl+R",
            ),
            self._action(
                "&Settings…",
                "Font, autostarts and window-close behavior (~/.revenant/settings.json)",
                self.edit_settings,
            ),
            self._action(
                "Character &Profile…",
                "What ;hunt does for this character (~/.revenant/profiles/<name>.json)",
                self.edit_profile,
            ),
            self._action(
                "Training Pla&n…",
                "What ;train runs for this character (~/.revenant/training/<name>.yaml)",
                self.edit_plan,
            ),
            self._action(
                "LNet Pass&word…",
                "Store this character's LNet password in the OS keychain, for ;lnet",
                self.store_lnet_password,
            ),
            self._action(
                "&Detach",
                "Close this window but stay logged in (reattach with a new launch)",
                self.detach,
                "Ctrl+D",
            ),
            exit_action,
        ):
            menu.addAction(action)

    def _add_view_menu(self):
        status_bar_action = self._action(
            "Status Bar", "Show the status bar", self.toggle_menu
        )
        status_bar_action.setCheckable(True)
        status_bar_action.setChecked(True)
        # Fold the dock holding the keyboard focus to its title bar, or
        # open it again (#180); the title bar's button and a double-click
        # on the title do the same with the mouse.
        self.collapse_dock_action = self._action(
            "Collapse/Expand &Dock",
            "Fold the focused dock to its title bar, or expand it again",
            self.toggle_focused_dock,
            "Ctrl+Shift+D",
        )

        menu = self.menuBar().addMenu("View")
        for action in (
            status_bar_action,
            self._action(
                "Experience &History",
                "The beholder dashboard: mindstate and rank over time",
                self.show_experience_history,
            ),
            self._action(
                "Beholder in Bro&wser",
                f"Open the experience dashboard in your browser ({DASHBOARD_URL})",
                self.open_beholder,
            ),
            self._action(
                "Edit High&lights…",
                f"Add and edit highlight patterns ({highlights_path()})",
                self.edit_highlights,
            ),
            self._action(
                "Reload Highlights",
                f"Re-read your highlight patterns from {highlights_path()}",
                self.reload_highlights,
            ),
        ):
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self.collapse_dock_action)
        for dock in self.stream_docks.values():
            menu.addAction(dock.toggleViewAction())

    def toggle_menu(self, state):
        if state:
            self.status_bar.show()
        else:
            self.status_bar.hide()

    def reload_highlights(self):
        """View → Reload Highlights: re-read the patterns file so edits
        take effect without a restart."""
        self.highlight_rules = load_rules()
        self.status_bar.showMessage(
            f"{len(self.highlight_rules)} highlight rules loaded "
            f"from {highlights_path()}"
        )

    def edit_settings(self):
        """File → Settings…: toggles and the font over settings.json.
        Quit-on-close and the font apply immediately; autostarts apply
        to the next session, but Dropbox sync starts or stops ;dropbox
        in this one too (#548) — nobody should need to restart for it."""
        from client.gui.settings_dialog import SettingsDialog

        before = load_settings()
        dialog = SettingsDialog(before, self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        values = dialog.values()
        save_settings(values)
        if values["dropbox_sync"] != bool(before.get("dropbox_sync")):
            self.write(";dropbox" if values["dropbox_sync"] else ";stop dropbox")
        self._apply_text_font()
        self.clocks.reload_settings()
        self._show_room_ids = bool(setting("show_room_ids"))
        self.status_bar.showMessage(f"Settings saved to {settings_path()}")

    def store_lnet_password(self):
        """File → LNet Password…: the password ;lnet logs this window's
        character in with, asked in a masked field and kept in the OS
        keychain (service revenant-lnet, one entry per name) — the
        game-window way in, beside revenant-chat's ask-and-remember
        (the operator, 2026-09-22, #290). Never a file, never echoed."""
        from client.engine import lnet_login
        from client.gui.chat_window import PasswordDialog

        character = self._character or ""
        if not character:
            self.status_bar.showMessage("No character in this window yet")
            return
        dialog = PasswordDialog(
            character,
            "",
            self,
            intro=(
                f"The LNet password for {character}, used by ;lnet.\n"
                "It goes into the OS keychain and nowhere else."
            ),
        )
        dialog.remember.setChecked(True)
        dialog.remember.hide()  # storing it is the point here
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        password = dialog.password.text()
        if not password:
            self.status_bar.showMessage("No password entered — nothing stored")
            return
        if lnet_login.remember(character, password):
            self.status_bar.showMessage(
                f"LNet password stored for {character} — ;lnet to log in"
            )
        else:
            self.status_bar.showMessage(
                "No usable OS keychain — the password was not stored"
            )

    def edit_profile(self):
        """File → Character Profile…: the ;hunt settings for the
        character this window plays, over profiles/<name>.json; the
        next ;hunt start reads them."""
        from client.gui.profile_dialog import ProfileDialog
        from client.game.profile import load_profile, save_profile

        character = self._character or ""
        dialog = ProfileDialog(character, load_profile(character), self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        path = save_profile(character, dialog.values())
        self.status_bar.showMessage(f"Profile saved to {path}")

    def edit_plan(self):
        """File → Training Plan…: the ;train plan for the character this
        window plays, over training/<name>.yaml — the starter plan
        (;train init's) when there is none yet; the next ;train start
        reads it."""
        from client.gui.plan_dialog import PlanDialog
        from client.game.training import load_plan, plan_path, save_plan, starter_plan

        character = self._character or ""
        plan = (
            load_plan(character)
            if plan_path(character).is_file()
            else starter_plan(character)
        )
        dialog = PlanDialog(character, plan, self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        path = save_plan(character, dialog.values())
        self.status_bar.showMessage(f"Training plan saved to {path}")

    def edit_highlights(self):
        """View → Edit Highlights…: the table editor over the patterns
        file; saving reloads the rules immediately."""
        from client.ui.highlights import load_entries, save_entries
        from client.gui.highlights_dialog import HighlightsDialog

        dialog = HighlightsDialog(load_entries(), self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        entries = dialog.entries()
        save_entries(entries)
        self.highlight_rules = load_rules()
        broken = dialog.broken_patterns()
        message = (
            f"{len(self.highlight_rules)} of {len(entries)} highlight rules active"
        )
        if broken:
            message += f" — {len(broken)} pattern(s) don't compile: {', '.join(broken)}"
        self.status_bar.showMessage(message)

    def open_beholder(self):
        """View → Beholder in Browser: the dashboard in a full tab,
        embedded view or not (the session autostarts the server, so
        the page is normally already answering)."""
        import webbrowser

        webbrowser.open(DASHBOARD_URL)
        self.status_bar.showMessage(f"Opened the dashboard ({DASHBOARD_URL})")

    def show_experience_history(self):
        """View → Experience History: the beholder dashboard, embedded.

        The dock is created lazily (WebEngine costs memory only when
        used) and toggled thereafter. Without QtWebEngine installed the
        dashboard opens in the system browser instead. The session
        autostarts the dashboard server, so the page is normally
        already answering on localhost."""
        if QWebEngineView is None:
            import webbrowser

            webbrowser.open(DASHBOARD_URL)
            self.status_bar.showMessage(
                "QtWebEngine not installed — opened the dashboard in your browser"
            )
            return
        dock = getattr(self, "_history_dock", None)
        if dock is None:
            from urllib.parse import quote

            from PyQt6.QtCore import QUrl

            from client.engine.login import load_login_defaults

            # The compact /dock view (issue #59); the full dashboard
            # stays a browser away via ;beholder. Character comes from
            # the saved login default, the server falling back to the
            # latest-logged character without one.
            character = load_login_defaults().get("character") or ""
            url = DASHBOARD_URL + "/dock"
            if character:
                url += f"?character={quote(character)}"
            view = QWebEngineView()
            view.load(QUrl(url))
            dock = QDockWidget("Experience History")
            dock.setObjectName("ExperienceHistory")
            dock.setWidget(view)
            self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
            self._history_dock = dock
        else:
            dock.widget().reload()  # a fresh look picks up new characters
        dock.show()
        dock.raise_()
