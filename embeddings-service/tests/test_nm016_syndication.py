from __future__ import annotations

import json
import unittest
from pathlib import Path

from embedding_service.syndication.benchmark import DEFAULT_FIXTURE, evaluate
from embedding_service.syndication.detector import (
    Doc,
    containment,
    first_sentence,
    lede_names,
    pair_signals,
    same_origin_guarded,
    same_origin_guarded_credit,
    shingles,
)

BENCHMARK = DEFAULT_FIXTURE.parent


def doc(doc_id: str, body: str, outlet: str = "Daily Ledger", event: str | None = "E") -> Doc:
    return Doc(doc_id, f"{doc_id}.example", outlet, "Headline", body, event)


WIRE = ("ROTTERDAM, Netherlands (Meridian Press) — Dock workers at the port of Rotterdam walked off the job "
        "on Wednesday in protest at a plan to automate three container terminals. Union leader Marieke Valk "
        "said the plan would cut about 1,200 jobs over five years.")


class DetectorTest(unittest.TestCase):
    def test_trimmed_copy_is_fully_contained(self) -> None:
        trimmed = WIRE.split(" Union leader")[0]
        self.assertEqual(containment(shingles(WIRE), shingles(trimmed)), 1.0)

    def test_dateline_credit_identifies_the_author_of_a_republished_copy(self) -> None:
        self.assertEqual(doc("copy", WIRE, outlet="Harbour Times").credit, "Meridian Press")
        self.assertEqual(doc("own", "Reporting from the docks.", outlet="Harbour Times").credit, "Harbour Times")

    def test_lede_names_skip_calendar_words_and_the_dateline(self) -> None:
        self.assertEqual(lede_names(WIRE), {"rotterdam"})

    def test_lede_parsing_handles_real_world_datelines_and_names(self) -> None:
        self.assertEqual(lede_names("WARSAW (Northstar Wire) — Poland's central bank kept its rate."), {"poland"})
        self.assertEqual(lede_names("BERLIN (Meridian Press) – Police arrested a man in Hamburg."), {"hamburg"})
        self.assertEqual(lede_names("A quake hit Zürich and Évora on Monday."), {"zürich", "évora"})
        self.assertEqual(first_sentence("Gov. Smith said the U.S. Senate would vote. Then more."),
                         "Gov. Smith said the U.S. Senate would vote.")
        self.assertEqual(lede_names("Shipping firms in the region warned of delays on Wednesday."), set())
        self.assertEqual(doc("ticker", "Lumora Systems (LUMO) - shares rose.", outlet="Pressroom").credit, "Pressroom")
        self.assertEqual(doc("dash", "ZÜRICH (Meridian Press) -- Banks rose.").credit, "Meridian Press")

    def test_shared_trailer_is_not_a_copy(self) -> None:
        trailer = (" Meridian Press is an independent news cooperative. Its reports may be republished by member "
                   "outlets with attribution, and corrections are listed on the agency's standards page.")
        left = doc("a", "Rescue teams reached eight miners in the Atacama on Friday." + trailer)
        right = doc("b", "Ferry operators cancelled dozens of crossings near Bergen on Friday." + trailer)
        signals = pair_signals(left, right)
        self.assertGreaterEqual(signals.containment, 0.3)
        self.assertFalse(same_origin_guarded(signals))

    def test_credit_counts_only_inside_one_event(self) -> None:
        wire = doc("wire", WIRE, outlet="Meridian Press")
        rewrite = doc("brief", "Cargo work largely stopped, Meridian Press reported.", outlet="Quick Brief")
        elsewhere = doc("brief", "Cargo work largely stopped, Meridian Press reported.", outlet="Quick Brief", event="F")
        self.assertTrue(same_origin_guarded_credit(pair_signals(wire, rewrite)))
        self.assertFalse(same_origin_guarded_credit(pair_signals(wire, elsewhere)))


class BenchmarkRegressionTest(unittest.TestCase):
    """Committed results are the baseline. Update them deliberately with the CLI."""

    def assert_matches_committed(self, fixture: str, results: str) -> None:
        current = evaluate(BENCHMARK / fixture)
        committed = json.loads((BENCHMARK / results).read_text(encoding="utf-8"))
        for name, method in committed["methods"].items():
            with self.subTest(method=name):
                got = current["methods"][name]
                self.assertEqual(
                    (got["falsePositives"], got["misses"], got["truePositives"]),
                    (method["falsePositives"], method["misses"], method["truePositives"]),
                )
                self.assertEqual(got["independentReports"], method["independentReports"])

    def test_development_fixture(self) -> None:
        self.assert_matches_committed("articles.json", "results.json")

    def test_holdout_fixture(self) -> None:
        self.assert_matches_committed("holdout.json", "holdout-results.json")

    def test_guarded_credit_has_no_false_positives_on_development_set(self) -> None:
        method = evaluate(BENCHMARK / "articles.json")["methods"]["guarded+credit"]
        self.assertEqual(method["falsePositives"], 0)

    def test_fixture_is_synthetic_and_redistributable(self) -> None:
        for name in ("articles.json", "holdout.json"):
            fixture = json.loads((BENCHMARK / name).read_text(encoding="utf-8"))
            self.assertTrue(fixture["license"].startswith("CC0"))
            self.assertTrue(all(row["source"].endswith(".example") for row in fixture["articles"]))


if __name__ == "__main__":
    unittest.main()
