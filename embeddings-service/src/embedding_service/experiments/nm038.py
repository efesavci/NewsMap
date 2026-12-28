"""NM-038: the live matcher with and without the step check. See benchmarks/nm-038/PROTOCOL.md.

Public data
  tune       Scores the settings grid on seen sets and writes counts; --private adds a labelled NM-033 folder.
  freeze     Applies the protocol's choice rule to one or more tune outputs and writes frozen.json.
  embed      Production vectors for the targeted set. Needs huggingface.co and frozen.json.
  blind      Writes the second reader's shuffled sheet for the targeted set, without labels.
  evaluate   Scores the targeted set once and writes results.json and RESULTS.md.
Private data, nothing leaves the output folder except the printed totals
  sheet      Runs both arms on crawled articles and draws the labelling sheet.
  score      Scores the labelled sheet.

Offline experiment. Nothing here is used by the production worker.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import random
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np

from embedding_service.events.candidate_index import EventCandidateIndex
from embedding_service.events.event_matcher import EventMatcher, normalize, parse_timestamp, title_entities, title_tokens
from embedding_service.experiments import nm033, steps
from embedding_service.experiments.steps import SIGNALS, Settings
from embedding_service.pipelines.event_pipeline import stable_event_id

ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "benchmarks"
HERE = BENCH / "nm-038"
FROZEN, FRESH, VECTORS = HERE / "frozen.json", HERE / "targeted.json", HERE / "vectors" / "targeted-jina-v3.npz"
LIVE, CHECKED = "live matcher", "live matcher with step check"
LABELS = ("same", "next-step", "different", "unclear")
THRESHOLD, WINDOW = 0.82, 336
MAX_LOST = 0.05                                      # share of the live matcher's genuine pairs a setting may lose
SEEN = {
    "nm-020": ("nm-020/real.json", "nm-020/scores/real-jina-v3.npz"),
    "nm-021": ("nm-021/fresh.json", "nm-021/scores/fresh-jina-v3.npz"),
    "nm-026": ("nm-026/fresh.json", "nm-026/vectors/nm026-fresh-jina-v3.npz"),
    "nm-030": ("nm-030/fresh.json", "nm-030/vectors/nm030-fresh-jina-v3.npz"),
    "nm-011": ("nm-011/events.json", "nm-017/vectors/nm-011-jina-v3.npz"),
    "nm-013": ("nm-013/tuning.json", "nm-017/vectors/nm-013-jina-v3.npz"),
    "nm-017 tuning": ("nm-017/tuning.json", "nm-017/vectors/nm017-tuning-jina-v3.npz"),
    "nm-017 held out": ("nm-017/holdout.json", "nm-017/vectors/nm017-holdout-jina-v3.npz"),
    "nm-018 dev": ("nm-018/dev.json", "nm-018/vectors/nm018-dev-jina-v3.npz"),
    "nm-018 held out": ("nm-018/holdout.json", "nm-018/vectors/nm018-holdout-jina-v3.npz"),
    "nm-019 tuning": ("nm-019/tuning.json", "nm-019/vectors/nm019-tuning-jina-v3.npz"),
    "nm-019 held out": ("nm-019/holdout.json", "nm-019/vectors/nm019-holdout-jina-v3.npz"),
}
REAL = ("nm-020", "nm-021", "nm-026", "nm-030", "nm-033")          # the sets the choice rule pools


# --- matching --------------------------------------------------------------------------------------------

def replay(articles: list[dict], vectors: np.ndarray, settings: Settings | None = None,
           reasons: Counter | None = None) -> dict[str, str]:
    """The live pipeline's decisions in memory; with settings, accepted events must also pass the step check."""
    matcher = EventMatcher(threshold=THRESHOLD, active_window_hours=WINDOW)
    order = sorted(range(len(articles)), key=lambda i: (parse_timestamp(articles[i]["publishedAt"]), articles[i]["id"]))
    index, members, assignment = EventCandidateIndex([], vectors.shape[1]), defaultdict(list), {}
    for i in order:
        article, vector = articles[i], normalize(vectors[i])
        published = parse_timestamp(article["publishedAt"])
        found = index.shortlist(vector, published, WINDOW)
        report = steps.read_article(article) if settings else None
        while True:
            decision = matcher.match(vector=vector, title=article["title"], published_at=published, candidates=found)
            if not (decision.accepted and settings and steps.refuses(report, members[decision.event_id], settings)):
                break
            if reasons is not None:
                reasons.update({r for m in members[decision.event_id] if (r := steps.step_reason(report, m, settings))})
            found = [e for e in found if e["event_id"] != decision.event_id]
        if decision.accepted:
            event = dict(next(e for e in found if e["event_id"] == decision.event_id))
            n = event["article_count"]
            event |= {"centroid": normalize((event["centroid"] * n + vector) / (n + 1)), "article_count": n + 1,
                      "title_tokens": event["title_tokens"] | title_tokens(article["title"]),
                      "entities": event["entities"] | title_entities(article["title"]),
                      "last_published_at": max(event["last_published_at"], published.isoformat())}
        else:
            event = {"event_id": stable_event_id(article["id"]), "centroid": vector, "article_count": 1,
                     "title_tokens": title_tokens(article["title"]), "entities": title_entities(article["title"]),
                     "last_published_at": published.isoformat()}
        index.update(event)
        if settings:
            members[event["event_id"]].append(report)
        assignment[article["id"]] = event["event_id"]
    return assignment


# --- data -------------------------------------------------------------------------------------------------

def load_public(fixture: Path, vectors: Path) -> tuple[list[dict], np.ndarray]:
    raw = json.loads(fixture.read_text(encoding="utf-8"))
    articles = [a | {"gold": e["key"], "story": e.get("family", e["key"]), "case": e.get("case", "")}
                for e in raw["events"] for a in e["articles"]]
    with np.load(vectors) as saved:
        matrix = np.vstack([saved[f"general|{a['id']}"] for a in articles])
    return articles, matrix


def gold_labels(articles: list[dict]) -> dict[tuple[str, str], str]:
    return {tuple(sorted((a["id"], b["id"]))): "same" if a["gold"] == b["gold"] else "next-step" if a["story"] == b["story"] else "different"
            for a, b in combinations(articles, 2)}


def load_nm033(folder: Path, batches: list[Path], live_h5: list[Path]):
    articles = nm033.load_batches(batches)
    labels = nm033.read_labels(folder / "sheet.csv")
    weights = {(a, b): w for a, b, w in json.loads((folder / "weights.json").read_text(encoding="utf-8"))}
    return articles, nm033.live_vectors(live_h5, articles), labels, weights


# --- scores -------------------------------------------------------------------------------------------------

def counts(assignment: dict[str, str], labels: dict, weights: dict | None = None) -> dict:
    joined = nm033.joined(assignment)
    seen = Counter(labels[p] for p in joined if p in labels)
    same = sum((weights or {}).get(p, 1.0) for p, v in labels.items() if v == "same")
    return {"tp": seen["same"], "nextStep": seen["next-step"], "different": seen["different"], "unclear": seen["unclear"],
            "same": round(same, 2), "unlabelled": len(joined - labels.keys())}


def rates(c: dict) -> dict:
    wrong = c["nextStep"] + c["different"]
    precision = c["tp"] / (c["tp"] + wrong) if c["tp"] + wrong else 1.0
    recall = c["tp"] / c["same"] if c["same"] else 1.0
    return {"precision": round(precision, 3), "recall": round(recall, 3),
            "f1": round(2 * precision * recall / (precision + recall), 3) if precision + recall else 0.0, "falseMerges": wrong}


def mixed_events(assignment: dict[str, str], labels: dict) -> int:
    """Events holding at least one pair labelled as different occurrences."""
    return len({assignment[a] for a, b in nm033.joined(assignment) if labels.get((a, b)) in ("next-step", "different")})


def resolve(labels: dict, unclear: str | None) -> dict:
    return {p: (unclear if v == "unclear" else v) for p, v in labels.items() if v != "unclear" or unclear}


def interval(live: dict[str, str], checked: dict[str, str], labels: dict, weights: dict | None, group: dict[str, str],
             rounds: int = 2000, seed: int = 38) -> dict:
    """90% interval of checked minus live, resampling groups of reports. Pairs across groups follow their first report."""
    per = defaultdict(lambda: np.zeros(7))
    on, off = nm033.joined(live), nm033.joined(checked)
    for p, v in labels.items():
        row = per[group[p[0]]]
        good = v == "same"
        row += [good * (weights or {}).get(p, 1.0), good and p in on, (not good) and p in on, good and p in off, (not good) and p in off, 0, 0]
    table = np.array([per[k] for k in sorted(per)])
    rng = np.random.default_rng(seed)
    out = defaultdict(list)
    for _ in range(rounds):
        same, t1, f1, t2, f2, _, _ = table[rng.integers(0, len(table), len(table))].sum(axis=0)
        if not same:
            continue
        def r(t, f):
            p, q = t / (t + f) if t + f else 1.0, t / same
            return p, q, 2 * p * q / (p + q) if p + q else 0.0
        for name, a, b in zip(("precision", "recall", "f1"), r(t1, f1), r(t2, f2), strict=True):
            out[name].append(b - a)
        out["falseMerges"].append(f2 - f1)
    return {k: [round(float(x), 3) for x in np.quantile(v, (0.05, 0.95))] for k, v in out.items()}


def components(pairs) -> dict[str, str]:
    parent: dict[str, str] = {}
    def find(x):
        while parent.setdefault(x, x) != x:
            x = parent[x]
        return x
    for a, b in pairs:
        parent[find(a)] = find(b)
    return {x: find(x) for x in list(parent)}


def seconds_per_report(articles: list[dict], vectors: np.ndarray, settings: Settings | None, rounds: int = 5) -> float:
    took = []
    for _ in range(rounds):
        steps.read.cache_clear()
        from embedding_service.experiments.aspects import parse
        parse.cache_clear()
        started = time.perf_counter()
        replay(articles, vectors, settings)
        took.append(time.perf_counter() - started)
    return float(np.median(took)) / len(articles)


def report(articles, vectors, labels, weights, group, settings: Settings) -> dict:
    """Everything the protocol asks for on one set. Contains totals only."""
    why: Counter = Counter()
    arms = {LIVE: replay(articles, vectors), CHECKED: replay(articles, vectors, settings, why)}
    main = resolve(labels, None)
    variants = {f"only {s}": settings.only(s) for s in SIGNALS if getattr(settings, s) is not None}
    variants |= {f"without {s}": settings.without(s) for s in SIGNALS if getattr(settings, s) is not None}
    def line(assignment, use):
        c = counts(assignment, use, weights)
        return c | rates(c) | {"mixedEvents": mixed_events(assignment, use)}
    return {"reports": len(articles), "labels": dict(Counter(labels.values())), "refusedBecause": dict(why),
            "arms": {n: line(a, main) for n, a in arms.items()},
            "unclearAsSame": {n: line(a, resolve(labels, "same")) for n, a in arms.items()},
            "unclearAsNextStep": {n: line(a, resolve(labels, "next-step")) for n, a in arms.items()},
            "difference90": interval(arms[LIVE], arms[CHECKED], main, weights, group),
            "signals": {n: line(replay(articles, vectors, s), main) for n, s in variants.items()},
            "millisecondsPerReport": {LIVE: round(1000 * seconds_per_report(articles, vectors, None), 2),
                                      CHECKED: round(1000 * seconds_per_report(articles, vectors, settings), 2)}}


# --- tuning -----------------------------------------------------------------------------------------------

def grid() -> list[Settings]:
    options = {"phase": (None, 0, 12), "repeat": (None, 6, 18), "day": (None, 1, 2), "toll": (None, 0.6), "wave": (None, 24, 36, 48, 72),
               "lone": (False, True), "share": (0.5, 1.0)}
    rows = [Settings(**dict(zip(options, values, strict=True))) for values in itertools.product(*options.values())]
    return [s for s in rows if any(getattr(s, x) is not None for x in SIGNALS) and not (s.lone and s.phase is None)]


def tune(args) -> None:
    sets = {}
    for name in ([] if args.private_only else SEEN):
        articles, vectors = load_public(*(BENCH / p for p in SEEN[name]))
        sets[name] = (articles, vectors, gold_labels(articles), None)
    if args.private:
        sets["nm-033"] = load_nm033(args.private, args.batches, args.live_h5)
    rows = [None, *grid()]
    out = {"grid": ["live" if s is None else s.label() for s in rows],
           "sets": {name: [counts(replay(a, v, s), labels, w) for s in rows] for name, (a, v, labels, w) in sets.items()}}
    args.out.write_text(json.dumps(out) + "\n", encoding="utf-8")
    for name, table in out["sets"].items():
        print(name, "live", table[0] | rates(table[0]))


def pooled(tables: list[dict]) -> dict:
    return {k: round(sum(t[k] for t in tables), 2) for k in tables[0]}


def freeze(args) -> None:
    merged = [json.loads(p.read_text(encoding="utf-8")) for p in args.tuned]
    names = merged[0]["grid"]
    if any(m["grid"] != names for m in merged):
        raise ValueError("The tune outputs use different grids")
    sets = {k: v for m in merged for k, v in m["sets"].items()}
    if missing := [n for n in REAL if n not in sets]:
        raise ValueError(f"Missing tuning sets: {missing}")
    settings = [None, *grid()]
    table = [pooled([sets[n][i] for n in REAL]) for i in range(len(names))]
    keep = [i for i in range(1, len(names)) if table[i]["tp"] >= (1 - MAX_LOST) * table[0]["tp"]]
    signals = lambda i: sum(getattr(settings[i], s) is not None for s in SIGNALS)  # noqa: E731
    best = min(keep, key=lambda i: (-rates(table[i])["f1"], rates(table[i])["falseMerges"], signals(i), i))
    chosen = settings[best]
    FROZEN.write_text(json.dumps({
        "settings": {f: getattr(chosen, f) for f in Settings.__dataclass_fields__}, "stepsSha256": code_hash(), "gridSize": len(names) - 1,
        "eligible": len(keep), "tuning": {n: {LIVE: sets[n][0] | rates(sets[n][0]), CHECKED: sets[n][best] | rates(sets[n][best])} for n in sets},
        "pooledReal": {LIVE: table[0] | rates(table[0]), CHECKED: table[best] | rates(table[best])}}, indent=1) + "\n", encoding="utf-8")
    print(FROZEN.read_text(encoding="utf-8"))


def code_hash() -> str:
    return hashlib.sha256(Path(steps.__file__).read_bytes()).hexdigest()


def frozen() -> Settings:
    saved = json.loads(FROZEN.read_text(encoding="utf-8"))
    if saved["stepsSha256"] != code_hash():
        raise ValueError("steps.py changed after the freeze")
    return Settings(**saved["settings"])


# --- targeted set -----------------------------------------------------------------------------------------

def embed(args) -> None:
    from embedding_service.embedding.jina_embedder import JinaEmbedder
    frozen()
    articles = [a for e in json.loads(FRESH.read_text(encoding="utf-8"))["events"] for a in e["articles"]]
    texts = [f"{a['title']}\n\n{a['excerpt']}".strip() for a in articles]
    matrix = JinaEmbedder("jinaai/jina-embeddings-v3", max_length=512, device="cpu").embed(texts, batch_size=4)
    VECTORS.parent.mkdir(exist_ok=True)
    np.savez_compressed(VECTORS, **{f"general|{a['id']}": v for a, v in zip(articles, matrix, strict=True)})


def blind(args) -> None:
    raw = json.loads(FRESH.read_text(encoding="utf-8"))
    articles = [a | {"story": e["family"]} for e in raw["events"] for a in e["articles"]]
    ids = {a["id"]: f"r{k:03d}" for k, a in enumerate(random.Random(38).sample(articles, len(articles)))}
    pairs = {tuple(sorted((ids[a["id"]], ids[b["id"]]))): 1.0 for a, b in combinations(articles, 2) if a["story"] == b["story"]}
    nm033.write_sheet(args.out, [a | {"id": ids[a["id"]]} for a in articles], pairs, seed=38)
    print(len(pairs), "pairs")


def second_reader(path: Path) -> dict[tuple[str, str], str]:
    raw = json.loads(FRESH.read_text(encoding="utf-8"))
    articles = [a for e in raw["events"] for a in e["articles"]]
    back = {f"r{k:03d}": a["id"] for k, a in enumerate(random.Random(38).sample(articles, len(articles)))}
    return {tuple(sorted((back[a], back[b]))): v for (a, b), v in read_sheet(path).items()}


def kappa(one: dict, two: dict) -> dict:
    shared = sorted(p for p in two if two[p] != "unclear")
    n = len(shared)
    agree = sum(one[p] == two[p] for p in shared) / n
    left, right = Counter(one[p] for p in shared), Counter(two[p] for p in shared)
    chance = sum(left[k] * right[k] for k in left) / n ** 2
    return {"pairs": n, "unclear": len(two) - n, "agreement": round(agree, 3), "kappa": round((agree - chance) / (1 - chance), 3) if chance < 1 else 1.0,
            "disagreements": {f"{a} / {b}": c for (a, b), c in sorted(Counter((one[p], two[p]) for p in shared if one[p] != two[p]).items())}}


def evaluate(args) -> None:
    settings = frozen()
    articles, vectors = load_public(FRESH, VECTORS)
    labels = gold_labels(articles)
    story = {a["id"]: a["story"] for a in articles}
    out = {"targeted": report(articles, vectors, labels, None, story, settings), "cases": {}}
    live, checked = replay(articles, vectors), replay(articles, vectors, settings)
    case = {a["id"]: a["case"] for a in articles}
    for name in sorted(set(case.values())):
        use = {p: v for p, v in labels.items() if case[p[0]] == name and story[p[0]] == story[p[1]]}
        out["cases"][name] = {"stories": len({story[i] for i in case if case[i] == name}), "occurrences": len({a["gold"] for a in articles if a["case"] == name}),
                              LIVE: (c := counts(live, use)) | rates(c), CHECKED: (c := counts(checked, use)) | rates(c)}
    if args.second:
        two = second_reader(args.second)
        out["secondReader"] = kappa(labels, two)
        both = {p: v for p, v in labels.items() if p not in two or two[p] == v}
        out["bothReadersAgree"] = {n: (c := counts(a, both)) | rates(c) for n, a in ((LIVE, live), (CHECKED, checked))}
    if args.crawled:
        out["crawled"] = json.loads(args.crawled.read_text(encoding="utf-8"))
    (HERE / "results.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


# --- crawled set, private ----------------------------------------------------------------------------------

def read_sheet(path: Path) -> dict[tuple[str, str], str]:
    with path.open(newline="", encoding="utf-8") as handle:
        labels = {tuple(sorted((r["a"], r["b"]))): r["label"].strip() for r in csv.DictReader(handle)}
    if bad := Counter(v for v in labels.values() if v not in LABELS):
        raise ValueError(f"Label every pair as one of {', '.join(LABELS)}; found {dict(bad)}")
    return labels


def crawled(args) -> tuple[list[dict], np.ndarray]:
    skip = set(args.exclude.read_text(encoding="utf-8").split()) if args.exclude else set()
    articles = [a for a in nm033.load_batches(args.batches) if a["id"] not in skip]
    return articles, nm033.live_vectors(args.live_h5, articles)


def sheet(args) -> None:
    args.out.mkdir(parents=True, exist_ok=True)
    if (args.out / "sheet.csv").exists():
        raise ValueError("sheet.csv exists; move it away first")
    settings = frozen()
    articles, vectors = crawled(args)
    arms = [None, settings] + [f(s) for s in SIGNALS if getattr(settings, s) is not None for f in (settings.only, settings.without)]
    assignments = {str(k): replay(articles, vectors, s) for k, s in enumerate(arms)}
    unit = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    pairs = nm033.pool(articles, unit @ unit.T, assignments, seed=38)
    nm033.write_sheet(args.out / "sheet.csv", articles, pairs, seed=38)
    (args.out / "weights.json").write_text(json.dumps([[a, b, w] for (a, b), w in sorted(pairs.items())]), encoding="utf-8")
    print(json.dumps({"articles": len(articles), "bySource": dict(Counter(a["source"] for a in articles)), "pairsToLabel": len(pairs)}))


def score(args) -> None:
    articles, vectors = crawled(args)
    labels = read_sheet(args.out / "sheet.csv")
    weights = {(a, b): w for a, b, w in json.loads((args.out / "weights.json").read_text(encoding="utf-8"))}
    group = components(p for p, v in labels.items() if v != "different")
    group = {a["id"]: group.get(a["id"], a["id"]) for a in articles}
    out = report(articles, vectors, labels, weights, group, frozen())
    out["sheetSha256"] = hashlib.sha256((args.out / "sheet.csv").read_bytes()).hexdigest()
    (args.out / "totals.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    t = commands.add_parser("tune")
    t.add_argument("--private", type=Path, help="labelled NM-033 output folder")
    t.add_argument("--private-only", action="store_true")
    f = commands.add_parser("freeze")
    f.add_argument("tuned", type=Path, nargs="+")
    commands.add_parser("embed")
    b = commands.add_parser("blind")
    e = commands.add_parser("evaluate")
    e.add_argument("--second", type=Path, help="the second reader's filled sheet")
    e.add_argument("--crawled", type=Path, help="totals.json from score")
    s, c = commands.add_parser("sheet"), commands.add_parser("score")
    for p in (s, c):
        p.add_argument("--exclude", type=Path, help="article ids already seen, one per line")
    for p in (t, s, c):
        p.add_argument("--batches", type=Path, nargs="*", default=[])
        p.add_argument("--live-h5", type=Path, nargs="*", default=[])
    for p in (t, b, s, c):
        p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    {"tune": tune, "freeze": freeze, "embed": embed, "blind": blind, "evaluate": evaluate, "sheet": sheet, "score": score}[args.command](args)


if __name__ == "__main__":
    main()
