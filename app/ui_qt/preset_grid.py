"""4-Universe preset switcher, search bar, and responsive character portrait grid."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.backend.paths import get_assets_dir
from app.jjk_standalone.presets import (
    UNIVERSES,
    get_presets_by_universe,
    resolve_preset_image_path,
)
from app.ui_qt.theme import load_rounded_pixmap


def _readable_hex(primary_hex: str, secondary_hex: str) -> str:
    """Picks high-contrast legible subtitle accent against dark obsidian cards."""
    for h in (secondary_hex, primary_hex):
        c = QColor(h)
        if c.isValid():
            lum = 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()
            if lum >= 78.0:
                return h
    return "#CBD5E1"


class PresetCard(QFrame):
    """Clickable character portrait card with favorite, voice replay, and OLED action controls."""

    clicked = Signal(str)
    favorite_clicked = Signal(str)
    sound_clicked = Signal(str)
    oled_action_clicked = Signal(str)
    delete_clicked = Signal(str)

    def __init__(self, preset: Dict[str, Any], is_favorite: bool = False, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("presetCard")
        self.preset_id = str(preset["id"])
        self.preset = preset
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(260)
        self.setFixedHeight(112)

        accent = str(preset.get("accent_hex") or "#A855F7")
        secondary = str(preset.get("secondary_hex") or accent)
        sub_color = _readable_hex(accent, secondary)

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        # Rounded 76x76 portrait
        self.img_lbl = QLabel()
        self.img_lbl.setFixedSize(76, 76)
        img_path = resolve_preset_image_path(preset)
        pix = load_rounded_pixmap(img_path, size=76, radius=12, border_hex=accent, border_w=2)
        self.img_lbl.setPixmap(pix)
        root.addWidget(self.img_lbl)

        # Center metadata
        info = QVBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(3)

        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        self.title_lbl = QLabel(str(preset.get("name") or self.preset_id))
        self.title_lbl.setStyleSheet("font-size:13px;font-weight:800;color:#F8FAFC;")
        title_row.addWidget(self.title_lbl)

        kanji = str(preset.get("kanji") or "")[:4]
        if kanji:
            k_lbl = QLabel(kanji)
            k_lbl.setStyleSheet(
                f"font-size:10px;font-weight:700;padding:1px 5px;border-radius:4px;"
                f"background:#181D2C;color:{_readable_hex(accent, accent)};border:1px solid {accent};"
            )
            title_row.addWidget(k_lbl)
        title_row.addStretch()
        info.addLayout(title_row)

        char_txt = f"{preset.get('character', '')} · {preset.get('badge', '')}"
        sub_lbl = QLabel(char_txt)
        sub_lbl.setStyleSheet(f"font-size:10.5px;font-weight:700;color:{sub_color};")
        info.addWidget(sub_lbl)

        desc_lbl = QLabel(str(preset.get("description") or ""))
        desc_lbl.setObjectName("mutedLabel")
        desc_lbl.setWordWrap(True)
        desc_lbl.setMaximumHeight(36)
        info.addWidget(desc_lbl)
        info.addStretch()

        root.addLayout(info, 1)

        # Right mini icon column
        tools = QVBoxLayout()
        tools.setSpacing(4)
        tools.setContentsMargins(0, 0, 0, 0)

        self.fav_btn = QPushButton("★" if is_favorite else "☆")
        self.fav_btn.setFixedSize(26, 24)
        self.fav_btn.setToolTip("Toggle Favorite")
        self.fav_btn.setStyleSheet(
            f"padding:0px;font-size:13px;color:{'#FACC15' if is_favorite else '#64748B'};"
        )
        self.fav_btn.clicked.connect(lambda _=False: self.favorite_clicked.emit(self.preset_id))
        tools.addWidget(self.fav_btn)

        self.sfx_btn = QPushButton("🔊")
        self.sfx_btn.setFixedSize(26, 24)
        self.sfx_btn.setToolTip("Replay Voice / Sound")
        self.sfx_btn.setStyleSheet("padding:0px;font-size:11px;")
        self.sfx_btn.clicked.connect(lambda _=False: self.sound_clicked.emit(self.preset_id))
        tools.addWidget(self.sfx_btn)

        self.anim_btn = QPushButton("▶")
        self.anim_btn.setFixedSize(26, 24)
        self.anim_btn.setToolTip("Play OLED Cut-In & Action Animation")
        self.anim_btn.setStyleSheet("padding:0px;font-size:11px;")
        self.anim_btn.clicked.connect(lambda _=False: self.oled_action_clicked.emit(self.preset_id))
        tools.addWidget(self.anim_btn)

        if preset.get("is_custom"):
            self.del_btn = QPushButton("✕")
            self.del_btn.setFixedSize(26, 20)
            self.del_btn.setToolTip("Delete custom AI preset")
            self.del_btn.setStyleSheet("padding:0px;font-size:10px;color:#F87171;")
            self.del_btn.clicked.connect(lambda _=False: self.delete_clicked.emit(self.preset_id))
            tools.addWidget(self.del_btn)

        root.addLayout(tools)

    def mousePressEvent(self, event: QMouseEvent):  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.preset_id)
        super().mousePressEvent(event)

    def set_active(self, active: bool):
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def set_favorite(self, fav: bool):
        self.fav_btn.setText("★" if fav else "☆")
        self.fav_btn.setStyleSheet(
            f"padding:0px;font-size:13px;color:{'#FACC15' if fav else '#64748B'};"
        )


class PresetBrowserWidget(QWidget):
    """4-Universe tabs + Favorites + Search + responsive grid of character portrait cards."""

    preset_activated = Signal(str)
    universe_changed = Signal(str)
    favorite_toggled = Signal(str)
    sound_requested = Signal(str)
    oled_action_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._active_universe = "jujutsu_kaisen"
        self._active_preset = "unlimited_void"
        self._favorites: List[str] = []
        self._cards: Dict[str, PresetCard] = {}
        self._last_cols = 3

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # Universe Bar + Search
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self._univ_buttons: Dict[str, QPushButton] = {}

        tab_specs = [("all", "All Domains", "")]
        for uid in sorted(UNIVERSES.keys(), key=lambda k: UNIVERSES[k]["order"]):
            u = UNIVERSES[uid]
            tab_specs.append((uid, u["name"], u.get("icon_file", "")))
        tab_specs.append(("favorites", "★ Favorites", ""))

        assets_dir = get_assets_dir()
        for uid, label, icon_file in tab_specs:
            btn = QPushButton(label)
            btn.setFixedHeight(30)
            btn.setProperty("selectedTab", "false")
            if icon_file:
                icon_p = os.path.join(assets_dir, icon_file)
                if os.path.exists(icon_p):
                    btn.setIcon(QIcon(icon_p))
            btn.clicked.connect(lambda _=False, u_id=uid: self._on_universe_clicked(u_id))
            self._univ_buttons[uid] = btn
            bar.addWidget(btn)

        bar.addStretch()

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("🔍 Filter domain, character, badge...")
        self.search_edit.setFixedWidth(230)
        self.search_edit.setFixedHeight(30)
        self.search_edit.textChanged.connect(lambda _: self.rebuild_grid())
        bar.addWidget(self.search_edit)
        root.addLayout(bar)

        # Scrollable grid
        self.scroll = QScrollArea()
        self.scroll.setObjectName("gridScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.grid_host = QWidget()
        self.grid_host.setObjectName("gridHost")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(2, 2, 6, 2)
        self.grid.setSpacing(10)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.grid_host)
        root.addWidget(self.scroll, 1)

        self.rebuild_grid()

    def _on_universe_clicked(self, uid: str):
        self._active_universe = uid
        self.universe_changed.emit(uid)
        self.rebuild_grid()

    def focus_search(self):
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def get_visible_presets(self) -> List[Dict[str, Any]]:
        presets = get_presets_by_universe(self._active_universe, self._favorites)
        query = self.search_edit.text().strip().lower()
        if not query:
            return presets
        return [
            p for p in presets
            if query in f"{p.get('name','')} {p.get('character','')} {p.get('badge','')} {p.get('description','')}".lower()
        ]

    def _sync_universe_tabs(self):
        for uid, btn in self._univ_buttons.items():
            want = "true" if uid == self._active_universe else "false"
            if btn.property("selectedTab") != want:
                btn.setProperty("selectedTab", want)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

    def rebuild_grid(self):
        self._sync_universe_tabs()

        self._cards.clear()
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        presets = self.get_visible_presets()
        if not presets:
            empty = QLabel("No matching domains found. Clear search or switch universe tab.")
            empty.setObjectName("mutedLabel")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(140)
            self.grid.addWidget(empty, 0, 0)
            return

        cols = 3 if self.width() >= 1060 else 2
        self._last_cols = cols

        fav_set = set(self._favorites)
        for idx, p in enumerate(presets):
            card = PresetCard(p, is_favorite=(p["id"] in fav_set))
            card.set_active(p["id"] == self._active_preset)
            card.clicked.connect(self.preset_activated.emit)
            card.favorite_clicked.connect(self.favorite_toggled.emit)
            card.sound_clicked.connect(self.sound_requested.emit)
            card.oled_action_clicked.connect(self.oled_action_requested.emit)
            card.delete_clicked.connect(self.delete_requested.emit)
            self._cards[p["id"]] = card
            self.grid.addWidget(card, idx // cols, idx % cols)

        for c in range(cols):
            self.grid.setColumnStretch(c, 1)

    def sync_state(self, active_universe: str, active_preset: str, favorites: List[str], force_rebuild: bool = False):
        need_rebuild = force_rebuild or (active_universe != self._active_universe) or (set(favorites) != set(self._favorites))
        self._active_universe = active_universe
        self._active_preset = active_preset
        self._favorites = list(favorites)
        self._sync_universe_tabs()
        if need_rebuild or set(self._cards.keys()) != {p["id"] for p in self.get_visible_presets()}:
            self.rebuild_grid()
        else:
            for pid, card in self._cards.items():
                card.set_active(pid == active_preset)
                card.set_favorite(pid in favorites)

    def resizeEvent(self, event):  # type: ignore[override]
        super().resizeEvent(event)
        desired = 3 if self.width() >= 1060 else 2
        if self._cards and desired != self._last_cols:
            self.rebuild_grid()
