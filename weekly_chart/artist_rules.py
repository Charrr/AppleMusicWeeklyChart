"""Shared artist settings for chart generation, movies and standalone players."""

import json
import unicodedata
from pathlib import Path


RULES_PATH = Path(__file__).resolve().parents[1] / "artist-rules.json"
FIELDS = {"ARTISTS_TO_IGNORE", "ARTIST_ALIASES", "GROUP_NAMES"}


def normalize_name(name):
    return unicodedata.normalize("NFC", " ".join(name.split()))


def _validate(data):
    if not isinstance(data, dict) or set(data) != FIELDS:
        raise ValueError("expected exactly " + ", ".join(sorted(FIELDS)))
    for field in ("ARTISTS_TO_IGNORE", "GROUP_NAMES"):
        entries = data[field]
        if not isinstance(entries, list) or not all(isinstance(s, str) for s in entries):
            raise ValueError(f"{field} must be an array of names")
        names = [normalize_name(s) for s in entries]
        if field == "GROUP_NAMES" and "" in names:
            raise ValueError("GROUP_NAMES cannot contain an empty name")
        if len({s.casefold() for s in names}) != len(names):
            raise ValueError(f"{field} contains a duplicate name")
        data[field] = names

    aliases = data["ARTIST_ALIASES"]
    if not isinstance(aliases, dict):
        raise ValueError("ARTIST_ALIASES must map names to names")
    cleaned = {}
    seen = set()
    for source, target in aliases.items():
        if not isinstance(target, str) or not source.strip() or not target.strip():
            raise ValueError("ARTIST_ALIASES requires nonempty names on both sides")
        source = normalize_name(source)
        if source.casefold() in seen:
            raise ValueError(f"ARTIST_ALIASES contains a duplicate name: {source}")
        seen.add(source.casefold())
        cleaned[source] = normalize_name(target)
    data["ARTIST_ALIASES"] = cleaned
    return data


def load_artist_rules(path=RULES_PATH):
    path = Path(path)
    try:
        return _validate(json.loads(path.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


_rules = load_artist_rules()
ARTISTS_TO_IGNORE = tuple(_rules["ARTISTS_TO_IGNORE"])
ARTIST_ALIASES = _rules["ARTIST_ALIASES"]
GROUP_NAMES = tuple(_rules["GROUP_NAMES"])
