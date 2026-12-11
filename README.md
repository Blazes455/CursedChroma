# CursedChroma v2 — Multi-Universe RGB & OLED Command Center (PySide6 Edition)

Unified desktop lighting and SteelSeries 128×40 OLED controller built in **PySide6 (Qt 6)** featuring perceptual **OKLab** color transitions, per-device zone & channel overrides, portable zero-hardcoding friend sharing, WASAPI audio reactive visualizer, and offline hardware simulation (`--mock`).

---

## 4 Canonical Universes (22 Presets)

| Universe | Presets |
| :--- | :--- |
| **Jujutsu Kaisen** | Unlimited Void (`Gojo`), Malevolent Shrine (`Sukuna`), Hollow Purple (`Gojo`), Black Flash (`Yuji`), Domain Clash (`Gojo vs Sukuna`), Divergent Fist (`Yuji`), Chimera Shadow (`Megumi`), Idle Death Gamble (`Hakari`) |
| **Frieren: Beyond Journey's End** | Zoltraak (`Frieren`), Defensive Magic (`Frieren & Fern`), Field of Flowers (`Himmel & Frieren`), Mana Concealment (`Frieren`) |
| **Demon Slayer** | Hinokami Kagura (`Tanjiro`), Dead Calm (`Giyu`), Thunderclap & Flash (`Zenitsu`), Beast Breathing (`Inosuke`) |
| **Blood Angels (IX Legion)** | **Baal's Radiance** (`Primarch Sanguinius`), **Sanguinary Guard** (`Commander Dante`), **The Black Rage** (`High Chaplain Lemartes`), **The Red Thirst** (`IX Legion`), **Lord of Death** (`Chief Librarian Mephiston`), **Wrath of Baal** (`Baal Predator`) |

---

## Friend-Ready Portability & Full Per-Device Overrides

Share CursedChroma with anyone—zero hardware assumptions:

- **Dynamic Multi-Vendor Discovery**: Detects OpenRGB devices (`ASUS`, `MSI`, `Gigabyte`, `ASRock`, `Corsair`, `G.Skill`, `Lian Li`, `NZXT`, `Razer`, etc.) + SteelSeries GameSense keyboards/mice + Apex Pro 128×40 OLED dynamically. Auto-disables Apex OLED cleanly when no OLED hardware is present.
- **Per-Device Overrides (`🎛️ Devices & Overrides`)**:
  - Enable/Exclude any device cleanly
  - Custom friendly aliases (`"AIO Pump"`, `"RAM Sticks"`, etc.)
  - Zone assignment (`zone_a`, `zone_b`, `peripheral`, `excluded`)
  - Follow global preset or run standalone mode (`static`, `breathing`, `rainbow`, `thermal_reactive`, `off`) with custom colors, brightness & speed
  - Per-device Brightness Cap `%` and RGB Channel Order (`RGB`, `GRB`, `BRG`, `RBG`, `GBR`, `BGR`)
- **Configuration Precedence**: `DEFAULT_CONFIG` → `config.json` → `CURSEDCHROMA_*` environment variables → CLI flags (`--openrgb-host`, `--openrgb-port`, `--oled`, `--data-dir`, `--config`, `--mock`, `--tray`, `--no-tray`).
- **Sanitized Bundle Export/Import (`⚙️ Portable Settings`)**: Export presets, AI Forge creations, and device overrides cleanly as JSON with local paths and API keys automatically stripped.

---

## Quick Start

```bash
pip install -r requirements.txt
python jjk_rgb_app.py              # Launch desktop app (Close-to-Tray ON; keeps LEDs lit on quit)
python jjk_rgb_app.py --mock       # Full offline UI simulation (no RGB hardware needed)
python jjk_rgb_app.py --headless-check --mock
python scripts/verify_all.py       # Run lint, unit tests, headless check & Qt offscreen smoke test
```

## Packaging Windows Binary

```bash
python scripts/package_release.py
```
