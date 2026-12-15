"""NM-017 aspect extraction and pair features. spaCy tests skip when spaCy is not installed
(the main CI); the NM-017 workflow installs it and runs them."""
from __future__ import annotations

import importlib.util
import unittest
from datetime import datetime, timezone

import numpy as np

from embedding_service.experiments import aspects

HAS_SPACY = importlib.util.find_spec("spacy") is not None and importlib.util.find_spec("en_core_web_sm") is not None


def article(title: str, excerpt: str = "", when: str = "2026-09-09T12:00:00Z") -> dict:
    return {"id": title[:8], "title": title, "excerpt": excerpt, "publishedAt": when, "source": "test.example"}


class OccurrenceTest(unittest.TestCase):
    def test_on_weekday_moves_the_event_day_back(self) -> None:
        wednesday = datetime(2026, 9, 9, 12, tzinfo=timezone.utc)
        day, refs = aspects.occurrence("The bridge collapsed on Monday, officials said.", wednesday)
        self.assertEqual(day, (wednesday.date() - aspects.EPOCH).days - 2)
        self.assertEqual(refs, set())

    def test_possessive_weekday_is_only_a_reference(self) -> None:
        wednesday = datetime(2026, 9, 9, 12, tzinfo=timezone.utc)
        day, refs = aspects.occurrence("The Cranes avenged Saturday's defeat.", wednesday)
        self.assertEqual(day, (wednesday.date() - aspects.EPOCH).days)
        self.assertEqual(refs, {day - 4})


@unittest.skipUnless(HAS_SPACY, "spaCy and en_core_web_sm are installed by requirements-nm017.txt")
class SpacyAspectTest(unittest.TestCase):
    def test_roles_follow_the_headline_and_flip_on_defeat(self) -> None:
        win = aspects.extract(article("Uganda thrash Kenya 3-0 in Kampala return leg"))
        self.assertEqual((win.agents, win.targets), ({"uganda"}, {"kenya"}))
        loss = aspects.extract(article("Pakistan fall to India in Dubai"))
        self.assertEqual((loss.agents, loss.targets), ({"india"}, {"pakistan"}))

    def test_city_in_subject_position_is_a_place_not_an_actor(self) -> None:
        x = aspects.extract(article("Baidoa helicopter crash kills four", "The Somali army aircraft went down."))
        self.assertNotIn("baidoa", x.agents)
        self.assertIn("Somalia", x.countries)

    def test_country_adjectives_become_the_country(self) -> None:
        x = aspects.extract(article("Iranian navy detains Ocean Pearl tanker"))
        self.assertIn("iran", x.agents)

    def test_quantities_keep_units_and_skip_names_and_years(self) -> None:
        x = aspects.extract(article("Korvane recalls 120,000 SUVs over brake defect",
                                    "The Mi-17 models built in 2023 were checked; Kenya won 2-1."))
        self.assertEqual(x.quantities.get("suv"), {120000.0})
        self.assertEqual(x.quantities.get("score"), {2001.0})
        self.assertNotIn(17.0, {v for values in x.quantities.values() for v in values})
        self.assertNotIn(2023.0, {v for values in x.quantities.values() for v in values})

    def test_strike_is_labour_or_attack_by_context(self) -> None:
        self.assertIn("labour", aspects.extract(article("French rail workers strike over pensions")).actions)
        self.assertIn("attack", aspects.extract(article("Drone strike hits fuel depot")).actions)

    def test_action_text_drops_names_and_numbers(self) -> None:
        x = aspects.extract(article("Korvane recalls 45,000 Lyra sedans over airbag sensor"))
        self.assertNotIn("korvane", x.action_text)
        self.assertNotIn("45", x.action_text)
        self.assertIn("recall", x.action_text)


@unittest.skipUnless(HAS_SPACY, "spaCy and en_core_web_sm are installed by requirements-nm017.txt")
class PipelineTest(unittest.TestCase):
    def test_hashing_pipeline_beats_plain_cosine_on_tuning_folds(self) -> None:
        from embedding_service.experiments import nm017
        fixture = nm017.load("nm017-tuning")
        pairs, labels, hard = nm017.pairs_and_labels(fixture)
        self.assertEqual(set(np.unique(labels)), {0, 1, 2})
        self.assertGreater(hard.sum(), 50)
        x = nm017.features(fixture, nm017.vectors_for(fixture, "hashing"), pairs)
        fold = nm017.group_folds(fixture, pairs)
        general = nm017.Config("general only", ("general",)).columns()
        every = nm017.Config("all", nm017.GROUPS[:-1], lexical_only=False).columns()
        _, _, cv_general = nm017.fit(x[:, general], labels, fold)
        _, _, cv_all = nm017.fit(x[:, every], labels, fold)
        self.assertGreater(cv_all, cv_general)

    def test_gate_only_blocks_merges(self) -> None:
        from embedding_service.experiments.hybrid import HybridParams
        from embedding_service.experiments.nm017 import AspectGatedHybrid
        rows = [article("Flood hits Valencia", "Spain's east coast under water.", "2026-01-01T00:00:00Z"),
                article("Valencia flooding closes schools", "Spain's east coast under water.", "2026-01-01T05:00:00Z")]
        rows[1]["id"] = "second"
        vectors = np.array([[1.0, 0.0], [0.7, np.sqrt(0.51)]], dtype=np.float32)
        params = HybridParams(merge_floor=0.6)
        merged = AspectGatedHybrid(rows, vectors, params, np.ones((2, 2)), gate=0.5).run()
        self.assertEqual(len(set(merged.values())), 1)
        blocked = AspectGatedHybrid(rows, vectors, params, np.eye(2), gate=0.5)
        self.assertEqual(len(set(blocked.run().values())), 2)
        self.assertIn("aspect", {e.get("check") for e in blocked.log})


if __name__ == "__main__":
    unittest.main()
