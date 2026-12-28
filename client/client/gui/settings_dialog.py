"""The settings editor: File → Settings… in the client.

Checkboxes over ~/.revenant/settings.json, plus the game text's font
(family and point size, applied to every text view the moment the
dialog is accepted, #118) and, under it, one row per text view to
override that pair for the view alone — tick the view, pick its font
(#132); an unticked row follows the default — except the status docks,
Experience (fixed-pitch, its dashboard) and Spells (the platform font),
which keep their own size and change only through their row (#173, #179). The pickers open on the font the window
is using — the platform's until you choose one — and always save an
explicit choice; a "use the default" checkbox that locked the pickers
read as broken (#130), and a reset button would only exist to be
hit by accident. The autostart
toggles take effect when the next session starts (a running session
already made its choices) — Dropbox sync excepted, which the window
starts or stops in the running session too (#548); quit-on-close is
read live at window close, and the clocks dock picks its row up within
a minute. The Dropbox row names the folder it found, or says there is
none and stays off.
"""

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFontComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from client.game import dropbox
from client.gui.text_views import fixed_pitch_font
from client.ui.textfont import MAX_SIZE, MIN_SIZE, TEXT_VIEWS, font_choice, view_font


# The on/off settings, one checkbox each, in the dialog's order.
TOGGLES = {
    "autostart_xp": "Log experience history in every session (;xp)",
    "autostart_beholder": "Keep the dashboard server running (quiet ;beholder)",
    "autostart_sheet": "Snapshot the character sheet every few hours (;sheet)",
    "autostart_deathwatch": "Depart safely if you die unattended (;deathwatch)",
    "deathwatch_young_depart": (
        "... and depart at once while circle 1 with fewer than 6 deaths"
    ),
    "autostart_wealth": (
        "Track money: BANK ACCOUNT after login and every few hours (;wealth)"
    ),
    "autostart_sentinel": (
        "Flag what is new or addressed at you while away (;sentinel)"
    ),
    "dropbox_sync": "Sync logs to Dropbox, filed by character",
    "quit_on_close": "Quit the game when the window closes (File → Detach skips this)",
    "answer_idle_warning": (
        "Answer the game's idle warning with TIME so a quiet window stays in"
    ),
    "clocks_earth_moon": "Show Earth's moon in the clocks dock (for fun)",
    "show_room_ids": "Show the map room id after each room name (the id ;go2 takes)",
    "dev_mode": "Developer mode: report script starts that are slow to load",
    "allow_external_send": (
        "Allow external tools to send any command (revenant-send); "
        "read-only commands always pass"
    ),
}


def font_pickers(family, size, shown):
    """The family and size boxes for one font choice, opened on `shown`,
    the font on screen, where the choice names none."""
    family_box = QFontComboBox()
    family_box.setCurrentFont(QFont(family) if family else shown)
    size_box = QSpinBox()
    size_box.setRange(MIN_SIZE, MAX_SIZE)
    size_box.setSuffix(" pt")
    size_box.setValue(size or max(MIN_SIZE, shown.pointSize()))
    return family_box, size_box


def font_row(lead, family_box, size_box, indent=0):
    """One line of the dialog: the label or tick, then its pickers."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(indent, 0, 0, 0)
    layout.addWidget(lead)
    layout.addWidget(family_box, 1)
    layout.addWidget(size_box)
    return row


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Revenant — Settings")
        layout = QVBoxLayout(self)
        self.toggles = {}
        for key, label in TOGGLES.items():
            tick = self.toggles[key] = QCheckBox(label)
            tick.setChecked(bool(settings.get(key)))
            layout.addWidget(tick)
            if key == "dropbox_sync":
                self._add_dropbox_folder(settings, tick)
        layout.addWidget(QLabel("Also autostart these scripts (comma-separated):"))
        self.autostart_extra = QLineEdit(
            ", ".join(settings.get("autostart_extra") or [])
        )
        self.autostart_extra.setPlaceholderText("lnet, athletics")
        layout.addWidget(self.autostart_extra)
        note = QLabel("Autostart changes apply from the next session.")
        note.setStyleSheet("color: #808090;")
        layout.addWidget(note)
        self._add_fonts(settings)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _add_dropbox_folder(self, settings, tick):
        """Dropbox sync (#548): the folder found here, or none to sync
        with and the tick off."""
        folder = dropbox.shared_dir(settings)
        found = folder is not None and folder.is_dir()
        self.dropbox_sync = tick
        tick.setChecked(found and tick.isChecked())
        tick.setEnabled(found)
        self.dropbox_folder = QLabel(
            f"Dropbox folder: {folder}"
            if found
            else "Dropbox is not installed on this computer"
        )
        self.dropbox_folder.setStyleSheet("color: #808090; margin-left: 24px;")
        self.layout().addWidget(self.dropbox_folder)

    def _add_fonts(self, settings):
        # The game text's font, pre-filled with what the window uses now:
        # the saved choice, or the platform font while nothing is saved.
        self.font_family, self.font_size = font_pickers(
            *font_choice(settings), self.font()
        )
        self.layout().addWidget(
            font_row(QLabel("Game text font:"), self.font_family, self.font_size)
        )
        self.layout().addWidget(QLabel("Per-view fonts (ticked views keep their own):"))
        # Per-view overrides (#132): a ticked row keeps its own pair.
        overrides = settings.get("dock_fonts") or {}
        self.view_rows = {}
        for view in TEXT_VIEWS:
            entry = overrides.get(view) if isinstance(overrides, dict) else None
            tick = QCheckBox(view)
            tick.setChecked(isinstance(entry, dict) and bool(entry))
            # Pre-filled with the font the view shows now: the Experience
            # dock's is the fixed-pitch one, not the dialog's (#173).
            shown = fixed_pitch_font() if view == "Experience" else self.font()
            pickers = font_pickers(*view_font(settings, view), shown)
            for box in pickers:
                box.setEnabled(tick.isChecked())
                tick.toggled.connect(box.setEnabled)
            self.view_rows[view] = (tick, *pickers)
            self.layout().addWidget(font_row(tick, *pickers, indent=24))

    def values(self):
        return {
            **{key: tick.isChecked() for key, tick in self.toggles.items()},
            "autostart_extra": [
                entry.strip()
                for entry in self.autostart_extra.text().split(",")
                if entry.strip()
            ],
            "font_family": self.font_family.currentFont().family(),
            "font_size": self.font_size.value(),
            "dock_fonts": {
                view: {
                    "family": family_box.currentFont().family(),
                    "size": size_box.value(),
                }
                for view, (tick, family_box, size_box) in self.view_rows.items()
                if tick.isChecked()
            },
        }
