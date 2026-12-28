"""Measure what shorter feed text does to pins and event grouping, against the same articles with full text.

Needs the embeddings-service environment. Full text is the reference, not a verified correct answer.
"""
import argparse
from itertools import combinations
import json
from pathlib import Path
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "embeddings-service/src"))

import numpy as np  # noqa: E402

from embedding_service.embedding.jina_embedder import JinaEmbedder  # noqa: E402
from embedding_service.io.articles import load_articles  # noqa: E402
from embedding_service.io.embeddings import save_embeddings_h5  # noqa: E402
from embedding_service.locations.locator import locate_events  # noqa: E402
from embedding_service.locations.place_index import PlaceIndex  # noqa: E402
from embedding_service.pipelines.embed_pipeline import MAX_BODY_CHARS  # noqa: E402
from embedding_service.pipelines.event_pipeline import run_event_pipeline  # noqa: E402


def pins(articles, index):
    events = [{"articles": [{"articleId": a.article_id, "source": a.source, "title": a.title,
                             "excerpt": a.metadata["excerpt"], "publishTime": a.metadata["publishTime"]}]}
              for a in articles]
    locate_events(events, index)
    return {a.article_id: None if e["locationMethod"] == "unresolved" else e["location"]
            for a, e in zip(articles, events, strict=True)}


def grouped(articles, vectors, work, now):
    save_embeddings_h5(str(work / "a.h5"), articles, vectors)
    state = work / "events.db"
    state.unlink(missing_ok=True)
    run_event_pipeline(input_h5=str(work / "a.h5"), state_db=str(state), output_json=str(work / "e.json"), now=now)
    with sqlite3.connect(state) as db:
        event = dict(db.execute("SELECT article_id, event_id FROM event_articles"))
    members = {}
    for article_id, event_id in event.items():
        members.setdefault(event_id, []).append(article_id)
    return len(members), {frozenset(p) for ids in members.values() for p in combinations(sorted(ids), 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="output folder of compare.py")
    parser.add_argument("--geonames", type=Path, required=True)
    parser.add_argument("--now", required=True, help="ISO time of the capture")
    args = parser.parse_args()
    from datetime import datetime
    now = datetime.fromisoformat(args.now.replace("Z", "+00:00"))

    embedder = JinaEmbedder(model_name="jinaai/jina-embeddings-v3", max_length=512)
    result, changes = {}, []
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        index = PlaceIndex.load(ROOT / "resources/world.json", args.geonames, work)
        for reference, variants in {"paired-full": ["paired-feed", "paired-headline"], "all-full": ["all-lead"]}.items():
            data = {}
            for name in [reference, *variants]:
                articles = load_articles(str(args.data / name))
                texts = [f"{a.title or ''}\n\n{a.body[:MAX_BODY_CHARS]}".strip() for a in articles]
                vectors = embedder.embed(texts=texts, batch_size=4)
                count, pairs = grouped(articles, vectors, work, now)
                data[name] = articles, vectors, pins(articles, index), count, pairs
            articles, vectors, base_pins, count, base_pairs = data[reference]
            titles = {a.article_id: f"{a.source}: {a.title}" for a in articles}
            result[reference] = {"articles": len(articles), "events": count, "joinedPairs": len(base_pairs),
                                 "pinned": sum(p is not None for p in base_pins.values())}
            for name in variants:
                other, short, other_pins, count, pairs = data[name]
                assert [a.article_id for a in other] == [a.article_id for a in articles]
                unit = [v / np.linalg.norm(v, axis=1, keepdims=True) for v in (vectors, short)]
                cosine = np.sum(unit[0] * unit[1], axis=1)
                both = [i for i in base_pins if base_pins[i] and other_pins[i]]
                result[name] = {
                    "articles": len(other), "events": count, "joinedPairs": len(pairs),
                    "pairsKept": len(pairs & base_pairs), "pairsLost": len(base_pairs - pairs),
                    "pairsAdded": len(pairs - base_pairs),
                    "similarityToFullText": {"median": round(float(np.median(cosine)), 3),
                                             "p10": round(float(np.percentile(cosine, 10)), 3)},
                    "pinned": sum(p is not None for p in other_pins.values()),
                    "samePin": sum(base_pins[i] == other_pins[i] for i in both),
                    "differentPin": sum(base_pins[i] != other_pins[i] for i in both),
                    "pinLost": sum(bool(base_pins[i]) and not other_pins[i] for i in base_pins),
                    "pinGained": sum(not base_pins[i] and bool(other_pins[i]) for i in base_pins)}
                for label, group in (("lost", base_pairs - pairs), ("added", pairs - base_pairs)):
                    changes += [{"variant": name, "pair": label, "titles": sorted(titles[i] for i in p)} for p in group]
                changes += [{"variant": name, "pin": [base_pins[i], other_pins[i]], "title": titles[i]}
                            for i in base_pins if base_pins[i] != other_pins[i]]
        index.close()
    (args.data / "impact.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (args.data / "changes-private.json").write_text(json.dumps(changes, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
