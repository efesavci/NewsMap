"""The NM-020 held-out set stays as frozen and is well formed."""
import hashlib
import json
import unittest
from pathlib import Path

REAL = Path(__file__).resolve().parents[1] / "benchmarks" / "nm-020" / "real.json"
FROZEN_SHA256 = "67832f024a95580afd06881cc541c0a460446fa3467c2ec603f215ad1edd00b5"


class RealFixtureTest(unittest.TestCase):
    def test_unchanged_since_freeze(self):
        self.assertEqual(hashlib.sha256(REAL.read_bytes()).hexdigest(), FROZEN_SHA256)

    def test_well_formed(self):
        fixture = json.loads(REAL.read_text(encoding="utf-8"))
        keys = {e["key"] for e in fixture["events"]}
        articles = [a for e in fixture["events"] for a in e["articles"]]
        self.assertEqual(len({a["id"] for a in articles}), len(articles))
        self.assertTrue(all(r["a"] in keys and r["b"] in keys for r in fixture["related"]))
        for a in articles:
            self.assertIn(a["leadKind"], {"quoted", "truncated", "paraphrased"})
            self.assertTrue(a["url"].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
