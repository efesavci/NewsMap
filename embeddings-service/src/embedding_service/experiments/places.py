"""Country mentions for consistency checks in the hybrid clusterer.

Reads country names from the repository's resources/world.json (read-only; the
location pipeline itself is not used or changed) and adds adjective forms such as
"Somali" or "Indonesian". Only country level: a city that is not paired with its
country contributes nothing, so a missing place never blocks a merge. Two events
conflict only when both name countries and the sets are disjoint.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

WORLD_JSON = Path(__file__).resolve().parents[4] / "resources" / "world.json"
WORD_RE = re.compile(r"[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,3}")

# Adjectives that suffix rules miss. Lower-case forms map to the country's name_long.
IRREGULAR = {
    "French": "France", "Dutch": "Netherlands", "British": "United Kingdom", "Spanish": "Spain",
    "Swiss": "Switzerland", "Greek": "Greece", "Thai": "Thailand", "Chinese": "China",
    "Filipino": "Philippines", "Philippine": "Philippines", "Turkish": "Turkey", "Polish": "Poland",
    "Swedish": "Sweden", "Danish": "Denmark", "Irish": "Ireland", "Finnish": "Finland",
    "Japanese": "Japan", "Vietnamese": "Vietnam", "Lebanese": "Lebanon", "Portuguese": "Portugal",
    "Iraqi": "Iraq", "Israeli": "Israel", "Pakistani": "Pakistan", "Bangladeshi": "Bangladesh",
    "Yemeni": "Yemen", "Kuwaiti": "Kuwait", "Qatari": "Qatar", "Saudi": "Saudi Arabia",
    "Afghan": "Afghanistan", "Peruvian": "Peru", "Chilean": "Chile", "Malagasy": "Madagascar",
    "Congolese": "Democratic Republic of the Congo", "Icelandic": "Iceland", "Welsh": "United Kingdom",
    "Scottish": "United Kingdom", "English": "United Kingdom", "American": "United States",
    "German": "Germany", "Hungarian": "Hungary", "Norwegian": "Norway", "Ukrainian": "Ukraine",
    "Brazilian": "Brazil", "Argentine": "Argentina", "Mexican": "Mexico", "Nepalese": "Nepal",
    "Nepali": "Nepal", "Sudanese": "Sudan", "Somali": "Somalia", "Kenyan": "Kenya",
    "Bolivian": "Bolivia", "Georgian": "Georgia", "Russian": "Russia", "Italian": "Italy",
    "Indian": "India", "Indonesian": "Indonesia", "Nigerian": "Nigeria", "Egyptian": "Egypt",
    "Iranian": "Iran", "Syrian": "Syria", "Moroccan": "Morocco", "Ethiopian": "Ethiopia",
}
ALIASES = {"US": "United States", "U.S.": "United States", "USA": "United States", "UK": "United Kingdom",
           "U.K.": "United Kingdom", "Britain": "United Kingdom", "Türkiye": "Turkey"}
# "Indian Ocean", "Dutch dock unions" and similar phrases still name a country adjective;
# only these known non-country phrases are skipped.
NOT_COUNTRIES = {"Indian Ocean", "New Mexico", "Georgia county", "French Guiana"}


@lru_cache(maxsize=1)
def lexicon() -> dict[str, str]:
    names: dict[str, str] = {}
    if WORLD_JSON.exists():
        for feature in json.loads(WORLD_JSON.read_text(encoding="utf-8"))["features"]:
            p = feature["properties"]
            canonical = p.get("name_long") or p["name"]
            for key in ("name", "name_long", "admin", "brk_name", "name_en"):
                if p.get(key):
                    names[p[key]] = canonical
    canonical_of = {v: v for v in names.values()}
    def resolve(name: str) -> str | None:
        return canonical_of.get(name) or names.get(name)
    for alias, target in {**ALIASES, **IRREGULAR}.items():
        found = resolve(target)
        if found:
            names[alias] = found
    return names


def countries(text: str) -> set[str]:
    names = lexicon()
    found = set()
    for skip in NOT_COUNTRIES:
        text = text.replace(skip, " ")
    for match in WORD_RE.finditer(text):
        words = [strip_possessive(w) for w in match.group().split()]
        # longest country name inside each capitalised run
        for size in range(len(words), 0, -1):
            hits = {names[" ".join(words[i:i + size])] for i in range(len(words) - size + 1)
                    if " ".join(words[i:i + size]) in names}
            if hits:
                found |= hits
                break
    return found


def strip_possessive(word: str) -> str:
    for suffix in ("'s", "’s"):
        if word.endswith(suffix):
            return word[:-len(suffix)]
    return word
