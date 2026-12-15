"""NM-018 time and role extraction on hand-made sentences that appear in no fixture. These tests
skip when spaCy or WordNet is missing (the main CI); the NM-018 workflow installs both."""
from __future__ import annotations

import importlib.util
import unittest
from datetime import date, datetime, timezone

from embedding_service.experiments.eventtime import EPOCH, TimeOptions, extract_time
from embedding_service.experiments.eventtime import NM018 as NM018_TIME
from embedding_service.experiments.roles import NM018 as NM018_ROLES
from embedding_service.experiments.roles import RoleOptions, extract_roles, overlap, same_actor

HAS_SPACY = importlib.util.find_spec("spacy") is not None and importlib.util.find_spec("en_core_web_sm") is not None


def _has_wordnet() -> bool:
    if importlib.util.find_spec("nltk") is None:
        return False
    try:
        from nltk.corpus import wordnet
        wordnet.ensure_loaded()
        return True
    except LookupError:
        return False


HAS_WORDNET = _has_wordnet()


def day(iso: str) -> int:
    return (date.fromisoformat(iso) - EPOCH).days


# Thursday 2027-03-11, 09:00 UTC
PUB = datetime(2027, 3, 11, 9, 0, tzinfo=timezone.utc)


@unittest.skipUnless(HAS_SPACY, "spaCy and en_core_web_sm are installed by the NM-018 workflow")
class TimeTest(unittest.TestCase):
    def check(self, title: str, excerpt: str, expected: str, options: TimeOptions = NM018_TIME):
        got = extract_time(title, excerpt, PUB, options)
        self.assertEqual(got.day, day(expected), f"{title} | {excerpt}: {got}")
        return got

    def test_relative_parts_of_days(self) -> None:
        self.check("Warehouse fire in Leeds", "The blaze started late on Tuesday.", "2027-03-09")
        self.check("Warehouse fire in Leeds", "Flames were seen on Monday night.", "2027-03-08")
        self.check("Raid in Turin", "Officers arrived before dawn on Wednesday.", "2027-03-10")
        self.check("Storm hits coast", "Winds peaked yesterday evening.", "2027-03-10")

    def test_publication_day_without_a_date(self) -> None:
        got = self.check("Storm hits coast", "Winds reached 120 km/h.", "2027-03-11")
        self.assertEqual(got.source, "publication")

    def test_preview_resolves_forward(self) -> None:
        got = self.check("Council to vote on Saturday", "The vote will take place on Saturday.", "2027-03-13")
        self.assertEqual(got.source, "scheduled")
        self.check("Council to vote on Saturday", "The vote will take place on Saturday.", "2027-03-06",
                   TimeOptions(future=False))

    def test_references_are_not_the_occurrence(self) -> None:
        got = self.check("Union strikes again", "Workers walked out on Wednesday, a week after Monday's talks failed.",
                         "2027-03-10")
        self.assertIn(("day", day("2027-03-08")), got.references)
        self.assertIn(("day", day("2027-03-03")), got.references)

    def test_offsets_after_the_own_event(self) -> None:
        self.check("Ferry sinking leaves nine dead", "Divers found the hull on Wednesday, a day after the sinking.",
                   "2027-03-09")

    def test_historical_references(self) -> None:
        got = self.check("Town marks flood anniversary", "Residents gathered on Thursday, 30 years after the 1997 flood "
                         "and since the record of March 2011.", "2027-03-11")
        self.assertIn(("year", 1997), got.references)
        self.assertIn(("month", 201103), got.references)

    def test_ongoing_event(self) -> None:
        self.check("Rail strike enters third day", "", "2027-03-09")

    def test_possessive_fallback(self) -> None:
        self.check("Clean-up after Tuesday's hailstorm", "Insurers expect large claims.", "2027-03-09")
        self.check("Clean-up after Tuesday's hailstorm", "Insurers expect large claims.", "2027-03-11",
                   TimeOptions(possessive_fallback=False))


@unittest.skipUnless(HAS_SPACY and HAS_WORDNET, "spaCy and WordNet are installed by the NM-018 workflow")
class RoleTest(unittest.TestCase):
    def roles(self, title: str, excerpt: str = "", options: RoleOptions = NM018_ROLES):
        return extract_roles(title, excerpt, options)

    def test_passive_with_agent(self) -> None:
        r = self.roles("Cargo plane seized by customs officers in Lagos")
        self.assertTrue(overlap(r.agents, {"customs officers"}), r)
        self.assertTrue(overlap(r.targets, {"cargo plane"}), r)

    def test_agentless_headline_passive(self) -> None:
        r = self.roles("Two journalists detained in Minsk")
        self.assertTrue(overlap(r.targets, {"journalists"}), r)
        self.assertFalse(r.agents, r)

    def test_common_noun_actors(self) -> None:
        r = self.roles("Smugglers attack border guards")
        self.assertTrue(overlap(r.agents, {"smugglers"}), r)
        self.assertTrue(overlap(r.targets, {"border guards"}), r)
        r = self.roles("Smugglers attack border guards", options=RoleOptions(common_nouns=False))
        self.assertFalse(r.agents, r)

    def test_reporting_verb_is_not_the_agent(self) -> None:
        r = self.roles("Ministry says rebels shelled the airport")
        self.assertTrue(overlap(r.agents, {"rebels"}), r)
        self.assertFalse(overlap(r.agents, {"ministry"}), r)

    def test_accusation(self) -> None:
        r = self.roles("Uruguay accuses fishermen of blocking the harbour")
        self.assertTrue(overlap(r.agents, {"fishermen"}), r)

    def test_reversal(self) -> None:
        r = self.roles("Norway fall to Denmark in handball semi-final")
        self.assertTrue(overlap(r.agents, {"denmark"}), r)
        self.assertTrue(overlap(r.targets, {"norway"}), r)

    def test_unaccusative_subject_is_target(self) -> None:
        r = self.roles("Cargo ship capsizes off Sicily")
        self.assertTrue(overlap(r.targets, {"cargo ship"}), r)
        self.assertFalse(r.agents, r)

    def test_nominal_roles(self) -> None:
        r = self.roles("Rebels' attack on convoy condemned by UN")
        self.assertTrue(overlap(r.agents, {"rebels"}), r)
        self.assertTrue(overlap(r.targets, {"convoy"}), r)

    def test_matching(self) -> None:
        self.assertTrue(same_actor("Nigerian navy", "navy"))
        self.assertTrue(same_actor("the Army", "army"))
        self.assertFalse(same_actor("Fiji women", "Fiji"))


if __name__ == "__main__":
    unittest.main()
