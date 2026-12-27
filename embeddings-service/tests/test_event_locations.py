import importlib.util
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from embedding_service.cli import locate_events as cli
from embedding_service.locations import locator, place_index
from embedding_service.locations.locator import (
    Mention, Report, find_mentions, locate, locate_events, select_reports)
from embedding_service.locations.place_index import PlaceIndex

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "experiments/geo/bench.py"
COUNTRIES = [("Peru", "PE", -9.2, -74.4), ("France", "FR", 46.7, 2.5), ("Norway", "NO", 61.4, 9.7),
             ("Germany", "DE", 51.0, 9.7), ("United States", "US", 39.5, -97.5),
             ("United Kingdom", "GB", 54.4, -2.1), ("Congo", "CG", 0.1, 15.9),
             ("Democratic Republic of the Congo", "CD", -1.9, 23.5)]
CITIES = [("Lima", "PE", -12.04, -77.03, 7_700_000), ("Lima", "US", 40.74, -84.11, 38_000),
          ("Oslo", "NO", 59.91, 10.74, 580_000), ("Berlin", "DE", 52.52, 13.41, 3_400_000),
          ("Springfield", "US", 37.2, -93.3, 167_000), ("Springfield", "US", 42.1, -72.6, 155_000),
          ("Tinyville", "US", 40.0, -90.0, 900), ("New York City", "US", 40.71, -74.01, 8_800_000),
          ("Middle East", "US", 39.3, -76.6, 60_000), ("Hong Kong", "HK", 22.28, 114.17, 7_400_000)]


def write_gazetteer(folder: Path) -> tuple[Path, Path]:
    world = folder / "world.json"
    world.write_text(json.dumps({"features": [
        {"properties": {"name": n, "name_long": n, "iso_a2": c, "iso_a2_eh": c, "label_y": y, "label_x": x}}
        for n, c, y, x in COUNTRIES]}), encoding="utf-8")
    rows = []
    for name, code, lat, lon, population in CITIES:
        row = [""] * 19
        row[1] = row[2] = name
        row[4], row[5], row[8], row[14] = str(lat), str(lon), code, str(population)
        rows.append("\t".join(row))
    archive = folder / "cities.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("cities500.txt", "\n".join(rows) + "\n")
    return world, archive


def report(text: str, article_id: str = "a1", source: str = "one") -> Report:
    return Report(article_id, source, text)


class EventLocationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.world, self.archive = write_gazetteer(self.folder)
        self.index = PlaceIndex.load(self.world, self.archive, self.folder)
        self.addCleanup(self.index.close)

    def locate(self, *texts_and_names):
        reports, mentions = [], {}
        for number, (text, names) in enumerate(texts_and_names):
            reports.append(report(text, f"a{number}", f"s{number}"))
            mentions[text] = [Mention(name, text.index(name)) for name in names]
        return locate(reports, mentions, self.index)

    def test_event_site_beats_the_speaker(self):
        result = self.locate(("Berlin condemns flooding in Lima\n", ["Berlin", "Lima"]))
        self.assertEqual(result["place"].name, "Lima, Peru")
        self.assertEqual(result["evidence"], [{"articleId": "a0", "quote": "Berlin condemns flooding in Lima"}])

    def test_equal_places_stay_unresolved(self):
        self.assertIsNone(self.locate(("Floods in Lima and in Oslo\n", ["Lima", "Oslo"])))

    def test_ambiguous_or_tiny_city_is_not_guessed(self):
        self.assertIsNone(self.locate(("Fire in Springfield\n", ["Springfield"])))
        self.assertIsNone(self.locate(("Fire in Tinyville\n", ["Tinyville"])))

    def test_mentioned_country_selects_the_city(self):
        result = self.locate(("Fire in Lima, United States\n", ["Lima", "United States"]))
        self.assertEqual(result["place"].name, "Lima, United States")

    def test_everyday_names_reach_their_country(self):
        for name, country in [("England", "United Kingdom"), ("Scotland's", "United Kingdom"),
                              ("the United States", "United States"), ("Texas", "United States"),
                              ("the Democratic Republic of Congo", "Democratic Republic of the Congo"),
                              ("Congo", "Democratic Republic of the Congo"), ("the Republic of Congo", "Congo")]:
            self.assertEqual(self.index.resolve(name, set()).name, country, name)

    def test_everyday_city_names(self):
        self.assertEqual(self.index.resolve("New York", set()).name, "New York City, United States")
        self.assertEqual(self.index.resolve("Hong Kong's", set()).name, "Hong Kong, HK")
        # A region with an article is not the town of the same name.
        self.assertIsNone(self.index.resolve("the Middle East", set()))

    def test_state_selects_its_city(self):
        result = self.locate(("Fire in Lima, Ohio\n", ["Lima", "Ohio"]))
        self.assertEqual(result["place"].name, "Lima, United States")

    def test_dr_congo_is_not_the_other_congo(self):
        text = "Ebola spreads in DR Congo as DRC clinics strike\n"
        found = locator._with_missed_names(text, [Mention("Congo", text.index("Congo"))])
        self.assertEqual([m.name for m in found], ["DR Congo", "DRC"])
        result = locate([report(text)], {text: found}, self.index)
        self.assertEqual(result["place"].name, "Democratic Republic of the Congo")

    def test_quote_is_the_sentence_with_the_place(self):
        text = "Festival opens\nCrowds arrived early. Thousands gathered in Oslo on Friday. It ends Sunday."
        result = self.locate((text, ["Oslo"]))
        self.assertEqual(result["evidence"][0]["quote"], "Thousands gathered in Oslo on Friday.")

    def test_reports_are_newest_first_with_one_per_publisher(self):
        articles = [{"articleId": str(i), "title": str(i), "source": str(i // 2), "publishTime": f"2026-01-{i + 10}"}
                    for i in range(10)]
        self.assertEqual([r.article_id for r in select_reports({"articles": articles})], ["9", "7", "5", "3"])

    def test_missing_model_falls_back_to_capitalised_names(self):
        with mock.patch.dict(sys.modules, {"spacy": None}), self.assertLogs(level="WARNING"):
            names = [m.name for m in find_mentions(["Flooding in Lima\n"])["Flooding in Lima\n"]]
        self.assertIn("Lima", names)

    def test_missing_archive_still_places_countries(self):
        with self.assertLogs(level="WARNING"):
            index = PlaceIndex.load(self.world, self.folder / "absent.zip", self.folder)
        self.assertEqual(index.resolve("Peru", set()).scope, "COUNTRY")
        self.assertIsNone(index.resolve("Lima", set()))

    def test_cli_updates_the_feed_and_keeps_other_fields(self):
        path = self.folder / "events.json"
        path.write_text(json.dumps({"generatedAt": "x", "events": [
            {"id": "placed", "articles": [
                {"articleId": "a", "title": "Flooding hits Lima, Peru", "source": "s", "publishTime": "2026-01-01"}]},
            {"id": "unplaced", "articles": [
                {"articleId": "b", "title": "Markets steady", "source": "s", "publishTime": "2026-01-01"}]},
        ]}), encoding="utf-8")
        argv = ["locate_events", "--events-json", str(path), "--countries", str(self.world),
                "--geonames", str(self.archive), "--cache-dir", str(self.folder)]
        with mock.patch.object(sys, "argv", argv):
            cli.main()
        feed = json.loads(path.read_text(encoding="utf-8"))
        placed, unplaced = feed["events"]
        self.assertEqual(feed["generatedAt"], "x")
        self.assertEqual((placed["location"], placed["locationMethod"], placed["locationScope"]),
                         ("Lima, Peru", "geonames", "CITY"))
        self.assertEqual(unplaced["locationMethod"], "unresolved")
        self.assertNotIn("locationScope", unplaced)

    @unittest.skipUnless(BENCH.exists(), "the location lab is not shipped with the service")
    def test_same_answers_as_the_measured_method(self):
        # Compare the method itself, without the everyday names added on top of it.
        for target, name, value in [(place_index, "COMMON_COUNTRY_NAMES", {}), (place_index, "COMMON_CITY_NAMES", {}),
                                    (place_index, "trim_name", str), (place_index, "trim_possessive", str),
                                    (locator, "MISSED_NAMES", re.compile(r"(?!)"))]:
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        spec = importlib.util.spec_from_file_location("geo_bench", BENCH)
        bench = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench)
        fixtures = [ROOT / "experiments/geo/holdout.json", ROOT / "embeddings-service/benchmarks/nm-011/events.json"]
        examples = [event for path in fixtures for event in json.loads(path.read_text(encoding="utf-8"))["events"]]
        lab = self.folder / "lab"
        lab.mkdir()
        # Both sides use the full country list, so most fixture events can be placed.
        countries, cities = bench.catalog(self.archive, lab)
        self.addCleanup(cities.close)
        index = PlaceIndex.load(ROOT / "resources/world.json", self.archive, self.folder)
        self.addCleanup(index.close)
        groups = [bench.representatives(event) for event in examples]
        annotations = bench.annotate(list(dict.fromkeys(text for group in groups for _, text in group)), "spacy")
        expected = [bench.predict(group, annotations, "context", countries, cities) for group in groups]
        actual = [{"articles": [dict(a, articleId=str(i), publishTime=a.get("publishTime") or a.get("publishedAt", ""))
                                for i, a in enumerate(event["articles"])]} for event in examples]
        self.assertGreaterEqual(locate_events(actual, index), 5)
        for want, got in zip(expected, actual, strict=True):
            self.assertEqual(got["locationMethod"] != "unresolved", bool(want))
            if want:
                self.assertEqual((got["lat"], got["lon"], got["locationScope"]),
                                 (want["lat"], want["lon"], want["locationScope"]))


if __name__ == "__main__":
    unittest.main()
