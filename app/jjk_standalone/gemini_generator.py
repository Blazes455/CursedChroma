"""Gemini AI Cursed Technique generator with curated offline fallback archetypes."""

from __future__ import annotations

import json
import os
import random
from typing import Any, Dict, List, Optional

from app.backend.config import atomic_write_json
from app.backend.paths import get_user_data_dir

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except Exception:
    genai = None  # type: ignore
    types = None  # type: ignore
    GENAI_AVAILABLE = False

from pydantic import BaseModel, Field


class CursedTechniqueSchema(BaseModel):
    name: str = Field(description="Dramatic Technique name (max 24 chars)")
    character: str = Field(description="Archetype / Wielder Title (max 22 chars)")
    badge: str = Field(description="Short 2-word rank tag (max 16 chars)")
    kanji: str = Field(description="2-4 character Japanese Kanji seal matching theme")
    universe: str = Field(description="One of: jujutsu_kaisen, frieren, demon_slayer, blood_angels")
    primary_hex: str = Field(description="Primary LED color #RRGGBB")
    secondary_hex: str = Field(description="Secondary LED color #RRGGBB")
    mode: str = Field(description="Effect style: plasma_surge, void_rift, crimson_slash, aurora_bloom, thunder_arc")
    speed: int = Field(description="Animation speed 20..90", ge=20, le=90)
    sound: str = Field(description="Built-in sound name")
    description: str = Field(description="Short one-sentence description")


OFFLINE_PRESETS: List[Dict[str, Any]] = [
    {
        "name": "Starlight Singularity",
        "character": "Astral Archon",
        "badge": "CELESTIAL CORE",
        "kanji": "星辰",
        "universe": "jujutsu_kaisen",
        "primary_hex": "#38BDF8",
        "secondary_hex": "#C084FC",
        "mode": "void_rift",
        "speed": 48,
        "sound": "jjk_unlimited_void",
        "description": "Orbiting sapphire & ultraviolet event-horizon drift across every zone.",
    },
    {
        "name": "Phantom Vermilion",
        "character": "Oni Blade",
        "badge": "CRIMSON LOTUS",
        "kanji": "紅蓮",
        "universe": "demon_slayer",
        "primary_hex": "#F43F5E",
        "secondary_hex": "#FB923C",
        "mode": "crimson_slash",
        "speed": 64,
        "sound": "demon_sun",
        "description": "Razor-fast rose-scarlet kinetic slashes with molten amber embers.",
    },
    {
        "name": "Aurora Sanctuary",
        "character": "Ancient Mage",
        "badge": "NORTHERN LIGHTS",
        "kanji": "極光",
        "universe": "frieren",
        "primary_hex": "#2DD4BF",
        "secondary_hex": "#6366F1",
        "mode": "aurora_bloom",
        "speed": 36,
        "sound": "frieren_barrier",
        "description": "Soft seafoam teal & twilight indigo breathing across the desk.",
    },
    {
        "name": "Sanguine Halo",
        "character": "BA Chaplain",
        "badge": "ANGELIC FURY",
        "kanji": "聖光",
        "universe": "blood_angels",
        "primary_hex": "#F59E0B",
        "secondary_hex": "#DC2626",
        "mode": "plasma_surge",
        "speed": 56,
        "sound": "sanguinary",
        "description": "Burnished relic gold surges braided with deep Baal crimson arcs.",
    },
    {
        "name": "Tempest Raijin",
        "character": "Storm Pillar",
        "badge": "HIGH VOLTAGE",
        "kanji": "雷神",
        "universe": "demon_slayer",
        "primary_hex": "#FACC15",
        "secondary_hex": "#3B82F6",
        "mode": "thunder_arc",
        "speed": 78,
        "sound": "demon_thunder",
        "description": "Crackling static gold arcs tearing through storm-blue atmosphere.",
    },
]


class GeminiTechniqueGenerator:
    """Calls Gemini 2.5 Flash structured output or synthesizes curated offline presets."""

    def __init__(self, user_data_dir: Optional[str] = None):
        self._user_data_dir = user_data_dir

    def _custom_path(self, user_data_dir: Optional[str] = None) -> str:
        root = user_data_dir or self._user_data_dir or get_user_data_dir()
        return os.path.join(root, "custom_techniques.json")

    def set_user_data_dir(self, user_data_dir: str):
        self._user_data_dir = user_data_dir

    def get_api_key(self) -> str:
        env_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if env_key:
            return env_key
        key_file = os.path.join(self._user_data_dir or get_user_data_dir(), "gemini_api_key.txt")
        if os.path.exists(key_file):
            try:
                with open(key_file, "r", encoding="utf-8") as f:
                    return f.read().strip()
            except Exception:
                pass
        return ""

    def save_api_key(self, api_key: str):
        key_dir = self._user_data_dir or get_user_data_dir()
        os.makedirs(key_dir, exist_ok=True)
        key_file = os.path.join(key_dir, "gemini_api_key.txt")
        with open(key_file, "w", encoding="utf-8") as f:
            f.write(api_key.strip())

    def load_custom_techniques(self, user_data_dir: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        path = self._custom_path(user_data_dir)
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def save_custom_techniques(self, data: Dict[str, Dict[str, Any]], user_data_dir: Optional[str] = None):
        path = self._custom_path(user_data_dir)
        atomic_write_json(path, data)

    def generate_technique(self, prompt: str, api_key: Optional[str] = None) -> Dict[str, Any]:
        clean_prompt = (prompt or "").strip() or "Cursed Cosmic Singularity"
        key = (api_key or self.get_api_key()).strip()

        if key and GENAI_AVAILABLE and genai is not None and types is not None:
            try:
                client = genai.Client(api_key=key)
                sys_inst = (
                    "Design an anime/dark-sci-fi RGB lighting preset. Choose vivid contrasting hex colors, "
                    "a 2-4 char Kanji badge, universe (jujutsu_kaisen, frieren, demon_slayer, blood_angels), "
                    "mode (plasma_surge, void_rift, crimson_slash, aurora_bloom, thunder_arc), and sound "
                    "(jjk_unlimited_void, jjk_malevolent_shrine, jjk_hollow_purple, frieren_zoltraak, "
                    "demon_sun, demon_thunder, warhorn, sanguinary, black_rage, baal_horn)."
                )
                resp = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=clean_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=sys_inst,
                        response_mime_type="application/json",
                        response_schema=CursedTechniqueSchema,
                        temperature=0.85,
                    ),
                )
                data = json.loads(resp.text)
                validated = CursedTechniqueSchema(**data)
                return validated.model_dump()
            except Exception as e:
                print(f"[AI Forge] Gemini fallback to offline synthesizer ({e})")

        return self._synthesize_offline(clean_prompt)

    def _synthesize_offline(self, prompt: str) -> Dict[str, Any]:
        low = prompt.lower()
        for preset in OFFLINE_PRESETS:
            if any(tok in low for tok in preset["name"].lower().split()):
                return dict(preset)

        if any(w in low for w in ("blood", "baal", "sanguin", "angel", "dante", "horus", "red", "crimson")):
            base = dict(OFFLINE_PRESETS[3])
        elif any(w in low for w in ("thunder", "lightning", "storm", "volt", "yellow", "gold")):
            base = dict(OFFLINE_PRESETS[4])
        elif any(w in low for w in ("forest", "emerald", "aurora", "teal", "ice", "frost", "snow")):
            base = dict(OFFLINE_PRESETS[2])
        elif any(w in low for w in ("fire", "flame", "blade", "slash", "oni")):
            base = dict(OFFLINE_PRESETS[1])
        else:
            base = dict(random.choice(OFFLINE_PRESETS))

        words = [w.strip(".,!?:;") for w in prompt.split() if len(w.strip(".,!?:;")) > 1]
        if words:
            custom_name = " ".join(w.capitalize() for w in words[:3])[:24]
            base["name"] = custom_name
        base["description"] = f"Synthesized offline from prompt: {prompt[:80]}"
        return base


gemini_generator = GeminiTechniqueGenerator()
