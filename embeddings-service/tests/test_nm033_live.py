import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from embedding_service.events.event_matcher import parse_timestamp
from embedding_service.experiments import nm018, nm033
from embedding_service.experiments.aspects import Aspects


def article(i, title, hour, excerpt=""):
    return {"id": i, "title": title, "source": f"{i}.example", "publishedAt": f"2026-12-27T{hour:02d}:00:00Z", "excerpt": excerpt}


def fixed_aspects(a):
    """Hand-written extraction, so the test runs without spaCy, which the main CI job does not install."""
    ferry = "ferry" in a["title"].lower()
    published = parse_timestamp(a["publishedAt"]).timestamp()
    return Aspects(actions={"accident" if ferry else "economy"}, action_text="capsize" if ferry else "hold", agents=set(), targets=set(),
                   actor_text="", countries={"Indonesia" if ferry else "Norway"}, places={"java"} if ferry else set(),
                   day=int(published // 86400), reference_days=set(), published=published, quantities={"killed": {6.0}} if ferry else {},
                   entities={"java"} if ferry else {"norges bank"}, words=set(a["title"].lower().split()))


class LiveComparison(unittest.TestCase):
    def test_lead_keeps_whole_sentences(self):
        self.assertEqual(nm033.lead("One  here. Two is longer than that.", 20), "One here.")
        self.assertEqual(nm033.lead("no sentence end in this text", 12), "no sentence")

    def test_batches_keep_the_first_copy(self):
        with tempfile.TemporaryDirectory() as d:
            for n, ids in ((1, "ab"), (2, "bc")):
                folder = Path(d) / str(n)
                folder.mkdir()
                rows = [{"id": i, "title": i, "body": "Text.", "source": "s", "publishTime": "2026-12-27T10:00:00Z"} for i in ids]
                (folder / "x.jsonl").write_text("\n".join(map(json.dumps, rows)))
            found = nm033.load_batches([Path(d) / "1", Path(d) / "2"])
        self.assertEqual({a["id"]: a["batch"] for a in found}, {"a": 1, "b": 1, "c": 2})

    def test_pool_and_scores(self):
        articles = [article(i, i, 1) for i in "abcd"]
        assignment = {"a": "1", "b": "1", "c": "1", "d": "2"}
        cosine = np.eye(4)
        cosine[2, 3] = 0.9
        pairs = nm033.pool(articles, cosine, {"m": assignment})
        self.assertEqual(set(pairs), {("a", "b"), ("a", "c"), ("b", "c"), ("c", "d")})
        labels = {("a", "b"): "same", ("a", "c"): "next-step", ("b", "c"): "different", ("c", "d"): "same"}
        result = nm033.pair_scores(labels, pairs | {("c", "d"): 3.0}, assignment)
        self.assertEqual((result["precision"], result["estimatedRecall"]), (0.333, 0.25))
        self.assertEqual((result["falseNextStep"], result["falseDifferent"]), (1, 1))
        with self.assertRaises(ValueError):
            nm033.pair_scores({("a", "b"): "same"}, pairs, assignment)

    def test_sampled_pairs_stand_for_their_band(self):
        articles = [article(f"{k:02d}", "t", 1) for k in range(20)]
        cosine = np.full((20, 20), 0.82)
        pairs = nm033.pool(articles, cosine, {"m": {a["id"]: a["id"] for a in articles}})
        self.assertEqual(len(pairs), 60)
        self.assertAlmostEqual(sum(pairs.values()), 190)

    def test_frozen_matcher_joins_only_the_same_event(self):
        articles = [article("a", "Ferry capsizes off Java, six killed", 9, "A ferry capsized off Java on Sunday, killing six."),
                    article("b", "Six dead after ferry capsizes off Java", 10, "Six people died when a ferry capsized off Java."),
                    article("c", "Central bank of Norway holds interest rates", 11, "Norges Bank kept rates unchanged.")]
        with mock.patch.object(nm033.aspects, "extract", fixed_aspects):
            fixture = nm033.as_fixture(articles)
        unit = np.eye(4, dtype=np.float32)
        close = np.array([0.97, np.sqrt(1 - 0.97 ** 2), 0, 0], dtype=np.float32)
        matrix = np.vstack([unit[0], close, unit[2]])
        with mock.patch.object(nm018, "NM018_VARIANT", nm018.NM017_VARIANT):          # its extractors need spaCy too
            got = nm033.match_nm019(fixture, {k: matrix for k in ("general", "action", "actors")})
        self.assertEqual(got["a"], got["b"])
        self.assertNotEqual(got["a"], got["c"])


if __name__ == "__main__":
    unittest.main()
