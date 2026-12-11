"""In-window modal dialogs (Keyboard Shortcuts & Gemini API Key)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ShortcutsDialog(QDialog):
    """Documents strictly in-window Qt shortcuts (zero global hotkeys)."""

    SHORTCUTS = [
        ("1 - 9", "Activate preset card 1 through 9 in current view"),
        ("Space", "Toggle master RGB illumination power ON/OFF"),
        ("M", "Toggle voice & SFX audio mute"),
        ("D", "Expand / collapse the 5-tab Studio Drawer"),
        ("F", "Focus the Domain / Technique search bar"),
        ("F1", "Open this shortcuts reference"),
        ("Esc", "Close active modal or collapse drawer"),
    ]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("In-Window Shortcuts")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        hdr = QLabel("Keyboard Shortcuts (In-Window Focus Only)")
        hdr.setObjectName("sectionTitle")
        layout.addWidget(hdr)

        note = QLabel("All shortcuts operate exclusively when CursedChroma is focused. No global hooks are registered.")
        note.setObjectName("mutedLabel")
        note.setWordWrap(True)
        layout.addWidget(note)

        for key_label, desc in self.SHORTCUTS:
            row = QHBoxLayout()
            k_lbl = QLabel(key_label)
            k_lbl.setFixedWidth(92)
            k_lbl.setStyleSheet("background:#181D2C;border:1px solid #2C3652;border-radius:5px;padding:3px 6px;font-weight:700;")
            k_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            d_lbl = QLabel(desc)
            row.addWidget(k_lbl)
            row.addWidget(d_lbl, 1)
            layout.addLayout(row)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)


class ApiKeyDialog(QDialog):
    """Configures optional Gemini API key in user data directory."""

    def __init__(self, current_key: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("AI Forge — Gemini API Key")
        self.setMinimumWidth(420)
        self.saved_key: Optional[str] = None

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("Gemini API Key (Optional)")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        desc = QLabel(
            "Enter your Google Gemini API key to forge custom RGB domains with Gemini 2.5 Flash. "
            "Leave blank to use CursedChroma's built-in offline synthesizer."
        )
        desc.setWordWrap(True)
        desc.setObjectName("mutedLabel")
        layout.addWidget(desc)

        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("AIza...")
        if current_key:
            self.key_edit.setText(current_key)
        layout.addWidget(self.key_edit)

        btns = QHBoxLayout()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Key")
        save_btn.setProperty("accent", "true")
        save_btn.clicked.connect(self._on_save)
        btns.addStretch()
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

    def _on_save(self):
        self.saved_key = self.key_edit.text().strip()
        self.accept()
