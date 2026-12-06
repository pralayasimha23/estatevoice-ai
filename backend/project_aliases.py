"""
Project Codename & Pseudonymization Utilities.
Ensures official project names are never exposed in chat, voice, or frontend UI,
while transparently resolving codenames back to internal DB/file identifiers.
"""

import re
from typing import Any, Optional

# Ordered longest-first so compound names are replaced before short codes
_MASK_PATTERNS = [
    (re.compile(r"\bOn[\s_-]+Cloud[\s_-]*33(?:\s*-\s*Main)?\b", re.I), "BeCloud"),
    (re.compile(r"\bOn[\s_-]*Cloud[\s_-]*33\b", re.I), "BeCloud"),
    (re.compile(r"\bOC33\b", re.I), "BeCloud"),
    (re.compile(r"\bCodename[\s_-]+Sky[\s_-]+Habitat(?:\s*-\s*Main)?\b", re.I), "SkyIsTheLimit"),
    (re.compile(r"\bCodename[\s_-]+Sky[\s_-]+Habitat\b", re.I), "SkyIsTheLimit"),
    (re.compile(r"\bSky[\s_-]+Habitat\b", re.I), "SkyIsTheLimit"),
    (re.compile(r"\bTWOJ\b", re.I), "SkyIsTheLimit"),
    (re.compile(r"\bCodename[\s_-]+10X[\s_-]+in[\s_-]+10Y(?:\s*Main)?\b", re.I), "Gusian"),
    (re.compile(r"\bGalleria[\s_-]+Gardens\b", re.I), "Gusian"),
    (re.compile(r"\bCodename[\s_-]+10X[\s_-]+in[\s_-]+10Y\b", re.I), "Gusian"),
    (re.compile(r"\b10X[\s_-]*in[\s_-]*10Y\b", re.I), "Gusian"),
    (re.compile(r"\b10X\b", re.I), "Gusian"),
    (re.compile(r"\bGG\b", re.I), "Gusian"),
    (re.compile(r"\bSIITA\b", re.I), "Sphere"),
]

_DB_PROJECT_MAP = {
    "becloud": "On Cloud 33",
    "on cloud 33": "On Cloud 33",
    "oncloud33": "On Cloud 33",
    "oc33": "On Cloud 33",
    "skyisthelimit": "Codename Sky Habitat",
    "sky is the limit": "Codename Sky Habitat",
    "sky habitat": "Codename Sky Habitat",
    "twoj": "Codename Sky Habitat",
    "gusian": "Codename 10X in 10Y",
    "galleria gardens": "Codename 10X in 10Y",
    "10xin10y": "Codename 10X in 10Y",
    "10x": "Codename 10X in 10Y",
    "gg": "Codename 10X in 10Y",
    "sphere": "SIITA",
    "siita": "SIITA",
}


def resolve_to_db_project(name: Optional[str]) -> Optional[str]:
    """Maps a user/codename project string to the internal SQLite project name."""
    if not name:
        return None
    low = name.strip().lower()
    if low in ("all", "all projects", "portfolio"):
        return None
    if low in _DB_PROJECT_MAP:
        return _DB_PROJECT_MAP[low]
    for k, v in _DB_PROJECT_MAP.items():
        if k in low:
            return v
    return name


def mask_project_names(text: str) -> str:
    """Replaces all official project names with their codenames."""
    if not text:
        return text
    out = text
    for pattern, codename in _MASK_PATTERNS:
        out = pattern.sub(codename, out)
    return out


def mask_payload(obj: Any) -> Any:
    """Recursively masks project names across dicts, lists, and strings."""
    if isinstance(obj, str):
        return mask_project_names(obj)
    if isinstance(obj, list):
        return [mask_payload(item) for item in obj]
    if isinstance(obj, dict):
        return {
            (mask_project_names(k) if isinstance(k, str) else k): mask_payload(v)
            for k, v in obj.items()
        }
    return obj
