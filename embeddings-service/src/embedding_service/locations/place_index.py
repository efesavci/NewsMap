"""Country and city coordinates, looked up by reported name."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import sqlite3
import unicodedata
import zipfile
from pathlib import Path
from typing import NamedTuple


logger = logging.getLogger(__name__)

COUNTRY_ALIASES = {"US": "US", "U.S.": "US", "USA": "US", "UK": "GB", "U.K.": "GB", "Türkiye": "TR"}
# A name shared by several cities is accepted only when one clearly dominates.
DOMINANT_POPULATION_RATIO = 5
MIN_CITY_POPULATION = 25_000


class Place(NamedTuple):
    name: str
    country_code: str
    lat: float
    lon: float
    scope: str


def normalize_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def load_countries(path: Path) -> dict[str, Place]:
    countries: dict[str, Place] = {}
    for feature in json.loads(path.read_text(encoding="utf-8"))["features"]:
        properties = feature["properties"]
        code = properties.get("iso_a2_eh") or properties.get("iso_a2")
        if not isinstance(properties.get("label_y"), (int, float)) or not code or len(code) != 2:
            continue
        place = Place(properties["name_long"], code, properties["label_y"], properties["label_x"], "COUNTRY")
        countries[properties["name"]] = place
        countries[properties["name_long"]] = place
    for alias, code in COUNTRY_ALIASES.items():
        match = next((place for place in countries.values() if place.country_code == code), None)
        if match:
            countries[alias] = match
    return countries


def _city_rows(archive: Path):
    with zipfile.ZipFile(archive) as bundle, bundle.open("cities500.txt") as table:
        for line in io.TextIOWrapper(table, encoding="utf-8"):
            row = line.rstrip("\n").split("\t")
            for key in {normalize_name(row[1]), normalize_name(row[2])}:
                yield key, row[1], row[8], float(row[4]), float(row[5]), int(row[14])


def open_cities(archive: Path, cache_dir: Path) -> sqlite3.Connection:
    """Index the GeoNames archive once; a changed archive gets a new index."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()[:16]
    connection = sqlite3.connect(cache_dir / f"geonames-{digest}.db")
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'city'").fetchone():
        with connection:
            connection.execute("BEGIN")
            connection.execute("CREATE TABLE city (key TEXT, name TEXT, country TEXT, lat REAL, lon REAL, population INTEGER)")
            connection.executemany("INSERT INTO city VALUES (?, ?, ?, ?, ?, ?)", _city_rows(archive))
            connection.execute("CREATE INDEX city_key ON city (key)")
    return connection


class PlaceIndex:
    def __init__(self, countries: dict[str, Place], cities: sqlite3.Connection | None) -> None:
        self.countries = countries
        self.cities = cities
        self.country_names = {place.country_code: place.name for place in countries.values()}

    @classmethod
    def load(cls, countries: Path, archive: Path, cache_dir: Path) -> "PlaceIndex":
        cities = None
        if archive.is_file():
            cities = open_cities(archive, cache_dir)
        else:
            logger.warning("GeoNames archive %s not found; only countries can be placed", archive)
        return cls(load_countries(countries), cities)

    def close(self) -> None:
        if self.cities is not None:
            self.cities.close()

    def resolve(self, name: str, mentioned_countries: set[str]) -> Place | None:
        if name in self.countries:
            return self.countries[name]
        if self.cities is None:
            return None
        rows = self.cities.execute(
            "SELECT name, country, lat, lon, population FROM city WHERE key = ? ORDER BY population DESC",
            (normalize_name(name),),
        ).fetchall()
        in_mentioned_country = [row for row in rows if row[1] in mentioned_countries]
        rows = in_mentioned_country or rows
        if not rows:
            return None
        city, code, lat, lon, population = rows[0]
        if len(rows) > 1 and population < DOMINANT_POPULATION_RATIO * max(1, rows[1][4]):
            return None
        if not in_mentioned_country and population < MIN_CITY_POPULATION:
            return None
        # Location follows compare this label, so spell the country as model placements do.
        return Place(f"{city}, {self.country_names.get(code, code)}", code, lat, lon, "CITY")
