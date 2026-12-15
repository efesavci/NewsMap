"""NM-017: multi-aspect event representations. Same, related or unrelated event.

Builds on the NM-013 hybrid matcher. Every article is split into aspects (experiments/aspects.py):
general meaning, action, actors and roles, location, occurrence time, quantities and entities.
Each pair of articles gets one feature group per aspect, and a small classifier learns to tell
the same event from a related event (a follow-up, response or return leg) and from an unrelated
look-alike. Ablations measure what each group adds over the plain embedding.

  texts     Print the hash of every text that would be embedded (CI uses it as a cache key).
  embed     Embed the general, action and actor texts (and, for Qwen3, the whole text under
            aspect instructions) for every fixture with one model.
  evaluate  Fit on the NM-017 tuning set, score once on the frozen NM-017 held-out set, check
            NM-011 and NM-013 for regressions, run the aspect-gated hybrid, write the report.
  private   Aspect-gated hybrid on a private crawl; aggregates only, nothing leaves the machine.

See benchmarks/nm-017/README.md. Nothing here changes the production worker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from embedding_service.benchmarks.event_matching import DEFAULT_FIXTURE as NM011_FIXTURE
from embedding_service.benchmarks.event_matching import (
    HashingEmbedder, article_text, fixture_articles, load_fixture, score,
)
from embedding_service.experiments import aspects as aspect_lib
from embedding_service.experiments.hybrid import HybridClusterer, HybridParams
from embedding_service.experiments.resources import cuda_peak, cuda_reset, measured

ROOT = Path(__file__).resolve().parents[3]
NM017_DIR = ROOT / "benchmarks" / "nm-017"
NM013_DIR = ROOT / "benchmarks" / "nm-013"
VECTORS_DIR = NM017_DIR / "vectors"
PRIVATE_OUT = ROOT / "outputs" / "nm017-private"
FIXTURES = {"nm017-tuning": NM017_DIR / "tuning.json", "nm017-holdout": NM017_DIR / "holdout.json",
            "nm-011": NM011_FIXTURE, "nm-013": NM013_DIR / "tuning.json"}
NEURAL = ("jina-v3", "qwen3-0.6b", "bge-m3")
MODELS = (*NEURAL, "hashing")
LABELS = ("unrelated", "related", "same")
PAIR_WINDOW_DAYS = 14   # the matcher's active window
SEED = 17

# Qwen3-Embedding takes an instruction, so one model can produce a separate view per aspect.
INSTRUCTIONS = {
    "inst-action": "Instruct: Identify the type of incident or action this news report describes, ignoring who was involved and where\nQuery: ",
    "inst-actors": "Instruct: Identify who acted and who or what was affected in this news report\nQuery: ",
    "inst-place": "Instruct: Identify the exact place where the reported event happened\nQuery: ",
}
logger = logging.getLogger("nm017")


# --- data -------------------------------------------------------------------------------------

@dataclass
class Fixture:
    name: str
    raw: dict
    articles: list[dict]
    aspects: list[aspect_lib.Aspects]
    gold_aspects: list[aspect_lib.Aspects] | None
    family: list[str]


def load(name: str) -> Fixture:
    raw = load_fixture(FIXTURES[name])
    articles = fixture_articles(raw)
    events = {e["key"]: e for e in raw["events"]}
    extracted = [aspect_lib.extract(a) for a in articles]
    gold = None
    if all("gold" in e for e in raw["events"]):
        gold = [aspect_lib.from_gold(a, events[a["gold"]]["gold"]) for a in articles]
    family = [events[a["gold"]].get("family", a["gold"]) for a in articles]
    return Fixture(name, raw, articles, extracted, gold, family)


def texts(fixture: Fixture) -> dict[str, list[str]]:
    return {"general": [article_text(a) for a in fixture.articles],
            "action": [x.action_text for x in fixture.aspects],
            "actors": [x.actor_text for x in fixture.aspects]}


def texts_hash() -> str:
    import spacy
    payload = {"spacy": spacy.__version__, "instructions": INSTRUCTIONS,
               "requirements": (ROOT / "requirements-nm017.txt").read_text(encoding="utf-8"),
               "embedders": (ROOT / "src/embedding_service/experiments/embedders.py").read_text(encoding="utf-8"),
               "texts": {name: texts(load(name)) for name in FIXTURES}}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


@contextmanager
def qwen_instruction(text: str):
    from embedding_service.experiments import embedders
    saved = embedders.QWEN_INSTRUCTION
    embedders.QWEN_INSTRUCTION = text
    try:
        yield
    finally:
        embedders.QWEN_INSTRUCTION = saved


def embed(args) -> None:
    from embedding_service.experiments.embedders import MODELS as SPECS
    from embedding_service.experiments.embedders import encode_all, load_encoder, resolve_device
    from embedding_service.experiments.nm013 import versions

    device = resolve_device(args.device)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    run = {"model": args.model, "hfName": SPECS[args.model].hf_name, "device": device, "versions": versions(),
           "fp16": args.fp16 and device != "cpu", "kinds": {}}
    cuda_reset()
    with measured(run, "load"):
        encoder = load_encoder(args.model, device, args.fp16, args.max_length)
    run["modelCommit"] = getattr(encoder, "commit", None)
    count = 0
    with measured(run, "embed"):
        for name in FIXTURES:
            fixture = load(name)
            jobs = dict(texts(fixture))
            if args.model == "qwen3-0.6b":
                jobs.update({kind: jobs["general"] for kind in INSTRUCTIONS})
            saved = {}
            for kind, batch in jobs.items():
                started = time.perf_counter()
                if kind in INSTRUCTIONS:
                    with qwen_instruction(INSTRUCTIONS[kind]):
                        vectors, _ = encode_all(encoder, batch, args.batch_size, device)
                else:
                    vectors, _ = encode_all(encoder, batch, args.batch_size, device)
                run["kinds"].setdefault(kind, 0.0)
                run["kinds"][kind] += round(time.perf_counter() - started, 2)
                count += len(batch)
                saved.update({f"{kind}|{a['id']}": v for a, v in zip(fixture.articles, vectors, strict=True)})
            np.savez_compressed(args.out_dir / f"{name}-{args.model}.npz", **saved)
    run.update(cuda_peak())
    run["texts"] = count
    run["textsPerSecond"] = round(count / run["embedSeconds"], 1)
    (args.out_dir / f"{args.model}.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")


def vectors_for(fixture: Fixture, model: str, vectors_dir: Path = VECTORS_DIR) -> dict[str, np.ndarray]:
    if model == "hashing":
        hasher = HashingEmbedder()
        return {kind: np.vstack([hasher.embed_article({"title": t}) for t in batch])
                for kind, batch in texts(fixture).items()}
    saved = np.load(vectors_dir / f"{fixture.name}-{model}.npz")
    kinds = sorted({key.split("|", 1)[0] for key in saved.files})
    out = {}
    for kind in kinds:
        matrix = np.vstack([saved[f"{kind}|{a['id']}"] for a in fixture.articles]).astype(np.float32)
        out[kind] = matrix / np.linalg.norm(matrix, axis=1, keepdims=True)
    return out


# --- pair labels and features -------------------------------------------------------------------

def pairs_and_labels(fixture: Fixture) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """All article pairs within the matcher window. Labels: 0 unrelated, 1 related, 2 same.
    NM-011 and NM-013 have no related labels, so there every other pair counts as unrelated."""
    related = {frozenset((r["a"], r["b"])) for r in fixture.raw.get("related", [])}
    days = np.array([x.published for x in fixture.aspects]) / 86400
    pairs, labels, hard = [], [], []
    gold_countries = [x.countries for x in (fixture.gold_aspects or fixture.aspects)]
    for i in range(len(fixture.articles)):
        for j in range(i + 1, len(fixture.articles)):
            if abs(days[i] - days[j]) > PAIR_WINDOW_DAYS:
                continue
            a, b = fixture.articles[i]["gold"], fixture.articles[j]["gold"]
            label = 2 if a == b else 1 if frozenset((a, b)) in related else 0
            pairs.append((i, j))
            labels.append(label)
            same_family = fixture.family[i] == fixture.family[j] and fixture.family[i] != "singleton"
            hard.append(label == 0 and (same_family or bool(gold_countries[i] & gold_countries[j])))
    return np.array(pairs), np.array(labels), np.array(hard)


def _sign(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return 1.0 if a & b else -1.0


def _overlap(a: set, b: set) -> float:
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


# name, aspect group, uses model vectors
FEATURES: list[tuple[str, str, bool]] = [
    ("cos_general", "general", True),
    ("action_match", "action", False), ("cos_action", "action", True),
    ("agent_match", "actors", False), ("target_match", "actors", False), ("role_swap", "actors", False),
    ("cos_actors", "actors", True),
    ("country_match", "location", False), ("place_match", "location", False),
    ("same_day", "time", False), ("within_day", "time", False), ("log_day_gap", "time", False),
    ("cross_reference", "time", False), ("log_hours_apart", "time", False),
    ("quantity_shared", "quantities", False), ("quantity_conflict", "quantities", False),
    ("entity_overlap", "quantities", False), ("word_overlap", "quantities", False),
    ("cos_inst_action", "instructed", True), ("cos_inst_actors", "instructed", True),
    ("cos_inst_place", "instructed", True),
]
GROUPS = ("general", "action", "actors", "location", "time", "quantities", "instructed")
ASPECT_GROUPS = ("action", "actors", "location", "time", "quantities")


def features(fixture: Fixture, vectors: dict[str, np.ndarray], pairs: np.ndarray, oracle: bool = False) -> np.ndarray:
    xs = fixture.gold_aspects if oracle and fixture.gold_aspects else fixture.aspects
    cos = {kind: matrix @ matrix.T for kind, matrix in vectors.items()}
    rows = []
    for i, j in pairs:
        a, b = xs[i], xs[j]
        gap = abs(a.day - b.day)
        units = set(a.quantities) & set(b.quantities)
        shared = any(a.quantities[u] & b.quantities[u] for u in units)
        row = {
            "cos_general": cos["general"][i, j],
            "action_match": _sign(a.actions, b.actions),
            "cos_action": cos["action"][i, j],
            "agent_match": _sign(a.agents, b.agents),
            "target_match": _sign(a.targets, b.targets),
            "role_swap": float(bool((a.agents & b.targets) or (a.targets & b.agents))),
            "cos_actors": cos["actors"][i, j],
            "country_match": _sign(a.countries, b.countries),
            "place_match": _sign(a.places, b.places),
            "same_day": float(gap == 0),
            "within_day": float(gap <= 1),
            "log_day_gap": float(np.log1p(min(gap, 30))),
            "cross_reference": float(bool(b.day in a.reference_days or a.day in b.reference_days
                                          or a.reference_days & b.reference_days)),
            "log_hours_apart": float(np.log1p(abs(a.published - b.published) / 3600)),
            "quantity_shared": float(shared),
            "quantity_conflict": float(bool(units) and not shared),
            "entity_overlap": _overlap(a.entities, b.entities),
            "word_overlap": _overlap(a.words, b.words),
        }
        for kind in INSTRUCTIONS:
            row["cos_" + kind.replace("-", "_")] = cos[kind][i, j] if kind in cos else 0.0
        rows.append([row[name] for name, _, _ in FEATURES])
    return np.array(rows, dtype=np.float64)


@dataclass(frozen=True)
class Config:
    name: str
    groups: tuple[str, ...]
    lexical_only: bool = False    # drop every model cosine
    oracle: bool = False          # gold action, actors, countries and date instead of extracted ones

    def columns(self) -> list[int]:
        return [k for k, (_, group, neural) in enumerate(FEATURES)
                if group in self.groups and not (self.lexical_only and neural)]


def configs(model: str) -> list[Config]:
    every = tuple(g for g in GROUPS if g != "instructed" or model == "qwen3-0.6b")
    out = [Config("general only", ("general",))]
    out += [Config(f"general + {g}", ("general", g)) for g in ASPECT_GROUPS]
    if model == "qwen3-0.6b":
        out.append(Config("general + instructed", ("general", "instructed")))
    out.append(Config("all aspects", every))
    out += [Config(f"all minus {g}", tuple(x for x in every if x != g)) for g in every]
    out.append(Config("aspects without the model", every, lexical_only=True))
    out.append(Config("all aspects, gold extraction", every, oracle=True))
    return out


# --- classifiers -------------------------------------------------------------------------------

def make_classifier(c: float):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(StandardScaler(), LogisticRegression(C=c, class_weight="balanced", max_iter=2000))


def macro_f1(y: np.ndarray, p: np.ndarray, classes=(0, 1, 2)) -> float:
    scores = []
    for k in classes:
        tp = np.sum((p == k) & (y == k))
        prec = tp / max(1, np.sum(p == k))
        rec = tp / max(1, np.sum(y == k))
        scores.append(0.0 if tp == 0 else 2 * prec * rec / (prec + rec))
    return float(np.mean(scores))


def group_folds(fixture: Fixture, pairs: np.ndarray, folds: int = 5) -> np.ndarray:
    """Fold per pair: whole event families stay together, so related and look-alike events
    never train and test the same story."""
    families = sorted(set(fixture.family))
    rng = np.random.default_rng(SEED)
    order = rng.permutation(len(families))
    fold_of = {families[k]: rank % folds for rank, k in enumerate(order)}
    return np.array([fold_of[fixture.family[i]] for i, _ in pairs])


def out_of_fold(x: np.ndarray, y: np.ndarray, fold: np.ndarray, c: float) -> np.ndarray:
    proba = np.zeros((len(y), 3))
    for k in np.unique(fold):
        train = fold != k
        model = make_classifier(c).fit(x[train], y[train])
        proba[np.ix_(~train, model.classes_)] = model.predict_proba(x[~train])
    return proba


def fit(x: np.ndarray, y: np.ndarray, fold: np.ndarray) -> tuple[object, float, float]:
    """Chooses C by family-grouped cross-validation on the tuning set, then refits on all of it."""
    best = (-1.0, 1.0)
    for c in (0.03, 0.1, 0.3, 1.0, 3.0):
        f1 = macro_f1(y, out_of_fold(x, y, fold, c).argmax(1))
        if f1 > best[0] + 1e-9:
            best = (f1, c)
    return make_classifier(best[1]).fit(x, y), best[1], best[0]


def predict(model, x: np.ndarray) -> np.ndarray:
    proba = np.zeros((len(x), 3))
    proba[:, model.classes_] = model.predict_proba(x)
    return proba


def threshold_baseline(cos_tune: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Two cosine cut-offs, same above t_same, related between t_related and t_same."""
    grid = np.unique(np.round(np.quantile(cos_tune, np.linspace(0.80, 0.999, 60)), 4))
    best = (-1.0, 1.01, 1.01)
    for t_rel in grid:
        for t_same in grid[grid >= t_rel]:
            f1 = macro_f1(y, threshold_predict(cos_tune, t_rel, t_same))
            if f1 > best[0] + 1e-9:
                best = (f1, float(t_rel), float(t_same))
    return best[1], best[2]


def threshold_predict(cos: np.ndarray, t_rel: float, t_same: float) -> np.ndarray:
    return np.where(cos >= t_same, 2, np.where(cos >= t_rel, 1, 0))


# --- metrics -------------------------------------------------------------------------------------

def pair_report(y: np.ndarray, p: np.ndarray, hard: np.ndarray, three_way: bool = True) -> dict:
    out = {"pairs": int(len(y))}
    for k, label in enumerate(LABELS):
        if not three_way and label == "related":
            continue
        tp = int(np.sum((p == k) & (y == k)))
        prec = tp / max(1, int(np.sum(p == k)))
        rec = tp / max(1, int(np.sum(y == k)))
        out[label] = {"gold": int(np.sum(y == k)), "predicted": int(np.sum(p == k)), "precision": round(prec, 4),
                      "recall": round(rec, 4), "f1": round(0.0 if tp == 0 else 2 * prec * rec / (prec + rec), 4)}
    if three_way:
        out["macroF1"] = round(macro_f1(y, p), 4)
        out["confusion"] = [[int(np.sum((y == g) & (p == q))) for q in range(3)] for g in range(3)]
    else:
        same_true, same_pred = (y == 2), (p == 2)
        tp = np.sum(same_true & same_pred)
        prec, rec = tp / max(1, same_pred.sum()), tp / max(1, same_true.sum())
        out["sameF1"] = round(0.0 if tp == 0 else float(2 * prec * rec / (prec + rec)), 4)
    out["hardUnrelated"] = int(hard.sum())
    out["hardFalseSame"] = int(np.sum(hard & (p == 2)))
    out["hardFalseRelated"] = int(np.sum(hard & (p == 1)))
    return out


def bootstrap(fixture: Fixture, pairs: np.ndarray, y: np.ndarray, p_new: np.ndarray, p_base: np.ndarray,
              rounds: int = 1000) -> dict:
    """Family-block bootstrap of the macro-F1 difference: resamples blocks of pairs that share the
    same two event families, so look-alike families move together."""
    blocks = defaultdict(list)
    for k, (i, j) in enumerate(pairs):
        blocks[tuple(sorted((fixture.family[i], fixture.family[j])))].append(k)
    keys = list(blocks)
    index = [np.array(blocks[key]) for key in keys]
    rng = np.random.default_rng(SEED)
    diffs = []
    for _ in range(rounds):
        sample = np.concatenate([index[k] for k in rng.integers(0, len(keys), len(keys))])
        diffs.append(macro_f1(y[sample], p_new[sample]) - macro_f1(y[sample], p_base[sample]))
    diffs = np.array(diffs)
    return {"meanDiff": round(float(diffs.mean()), 4), "ci90": [round(float(np.quantile(diffs, 0.05)), 4),
            round(float(np.quantile(diffs, 0.95)), 4)], "shareAboveZero": round(float(np.mean(diffs > 0)), 3)}


def extractor_accuracy(fixture: Fixture) -> dict:
    """How often the rule-based extraction matches the event annotation, per article."""
    n = len(fixture.articles)
    gold, got = fixture.gold_aspects, fixture.aspects
    return {
        "articles": n,
        "occurrenceDay": round(sum(g.day == x.day for g, x in zip(gold, got)) / n, 3),
        "countriesExact": round(sum(g.countries == x.countries for g, x in zip(gold, got)) / n, 3),
        "countriesFound": round(sum(bool(g.countries & x.countries) for g, x in zip(gold, got)) / n, 3),
        "agentFound": round(sum(bool(g.agents & x.agents) for g, x in zip(gold, got) if g.agents)
                            / max(1, sum(bool(g.agents) for g in gold)), 3),
        "targetFound": round(sum(bool(g.targets & x.targets) for g, x in zip(gold, got) if g.targets)
                             / max(1, sum(bool(g.targets) for g in gold)), 3),
        "actionFamilyFound": round(sum(bool(x.actions) for x in got) / n, 3),
    }


# --- aspect-gated hybrid -------------------------------------------------------------------------

class AspectGatedHybrid(HybridClusterer):
    """NM-013 hybrid plus one more check: the merged events' articles must look like the same
    event to the pair classifier (mean P(same) over cross pairs at least `gate`). Applies to
    guarded attaches and to proposed merges, so it can only block, never add, a merge at a given
    merge floor; recall can come back only by lowering the floor during tuning."""

    def __init__(self, articles, vectors, params: HybridParams, p_same: np.ndarray, gate: float) -> None:
        super().__init__(articles, vectors, params)
        self.p_same, self.gate = p_same, gate

    def check(self, a, b, cosine):
        failed = super().check(a, b, cosine)
        if failed or self.gate <= 0:
            return failed
        if float(self.p_same[np.ix_(a.members, b.members)].mean()) < self.gate:
            return "aspect"
        return None


def same_matrix(n: int, pairs: np.ndarray, proba: np.ndarray) -> np.ndarray:
    """P(same) for every article pair; pairs outside the window count as 0."""
    matrix = np.zeros((n, n))
    matrix[pairs[:, 0], pairs[:, 1]] = proba[:, 2]
    matrix[pairs[:, 1], pairs[:, 0]] = proba[:, 2]
    np.fill_diagonal(matrix, 1.0)
    return matrix


def cluster(fixture: Fixture, general: np.ndarray, params: HybridParams, p_same: np.ndarray | None, gate: float):
    if p_same is None or gate <= 0:
        clusterer = HybridClusterer(fixture.articles, general, params)
    else:
        clusterer = AspectGatedHybrid(fixture.articles, general, params, p_same, gate)
    assignment = clusterer.run()
    report = score(fixture.raw, assignment)
    blocked = Counter(e["check"] for e in clusterer.log if e["kind"].endswith("blocked"))
    return {"precision": report["precision"], "recall": report["recall"], "f1": report["f1"],
            "predictedEvents": report["predictedEvents"], "falseMergePairs": report["pairs"]["falseMerge"],
            "falseSplitPairs": report["pairs"]["falseSplit"],
            "mergedEvents": sorted("+".join(m["goldEvents"]) for m in report["falseMerges"]),
            "blocked": dict(blocked)}


def gate_grid(general: np.ndarray, base: HybridParams) -> list[tuple[HybridParams, float]]:
    off = (general @ general.T)[~np.eye(len(general), dtype=bool)]
    floors = sorted({round(float(q), 3) for q in np.quantile(off, [0.95, 0.97, 0.98, 0.99, 0.995])} | {base.merge_floor})
    grid = []
    for floor in floors:
        for strong in (round(floor + 0.04, 3), 1.01):
            for gate in (0.0, 0.2, 0.35, 0.5, 0.65):
                grid.append((HybridParams(floor, strong, "pairs", base.max_span_hours, base.context, True,
                                          base.attach_threshold, base.window_hours), gate))
    return grid


# --- evaluate ------------------------------------------------------------------------------------

def nm013_hybrid_params(model: str) -> HybridParams:
    results = json.loads((NM013_DIR / "results.json").read_text(encoding="utf-8"))
    row = next(r for r in results["rows"] if r["model"] == model and r["method"].startswith("hybrid"))
    return HybridParams(**row["paramsRaw"])


def evaluate_model(model: str, fixtures: dict[str, Fixture], vectors_dir: Path) -> dict:
    tune, hold = fixtures["nm017-tuning"], fixtures["nm017-holdout"]
    vec = {name: vectors_for(f, model, vectors_dir) for name, f in fixtures.items()}
    data = {name: pairs_and_labels(f) for name, f in fixtures.items()}
    pairs_t, y_t, _ = data["nm017-tuning"]
    fold = group_folds(tune, pairs_t)
    feats = {name: features(f, vec[name], data[name][0]) for name, f in fixtures.items()}
    oracle = {name: features(fixtures[name], vec[name], data[name][0], oracle=True)
              for name in ("nm017-tuning", "nm017-holdout")}
    out: dict = {"model": model, "configs": {}, "clustering": {}}

    cos_t = feats["nm017-tuning"][:, 0]
    t_rel, t_same = threshold_baseline(cos_t, y_t)
    base_pred = {name: threshold_predict(feats[name][:, 0], t_rel, t_same) for name in fixtures}
    out["threshold"] = {"tRelated": round(t_rel, 4), "tSame": round(t_same, 4),
                        "tuning": pair_report(y_t, base_pred["nm017-tuning"], data["nm017-tuning"][2]),
                        "holdout": pair_report(data["nm017-holdout"][1], base_pred["nm017-holdout"], data["nm017-holdout"][2])}
    for name in ("nm-011", "nm-013"):
        out["threshold"][name] = pair_report(data[name][1], base_pred[name], data[name][2], three_way=False)

    holdout_preds = {}
    for config in configs(model):
        cols = config.columns()
        src = oracle if config.oracle else feats
        started = time.perf_counter()
        clf, c, cv = fit(src["nm017-tuning"][:, cols], y_t, fold)
        entry = {"groups": list(config.groups), "lexicalOnly": config.lexical_only, "oracle": config.oracle,
                 "C": c, "tuningCvMacroF1": round(cv, 4), "fitSeconds": round(time.perf_counter() - started, 2)}
        pred = predict(clf, src["nm017-holdout"][:, cols]).argmax(1)
        holdout_preds[config.name] = pred
        entry["holdout"] = pair_report(data["nm017-holdout"][1], pred, data["nm017-holdout"][2])
        if not config.oracle:
            for name in ("nm-011", "nm-013"):
                entry[name] = pair_report(data[name][1], predict(clf, feats[name][:, cols]).argmax(1), data[name][2],
                                          three_way=False)
        if config.name == "all aspects":
            weights = clf[-1].coef_
            entry["weights"] = {FEATURES[k][0]: [round(float(w), 3) for w in weights[:, n]]
                                for n, k in enumerate(cols)}
        out["configs"][config.name] = entry
    pairs_h, y_h, _ = data["nm017-holdout"]
    for name in ("all aspects", "aspects without the model", "general + actors", "general + time"):
        if name in holdout_preds:
            out["configs"][name]["bootstrapVsThreshold"] = bootstrap(hold, pairs_h, y_h, holdout_preds[name],
                                                                     base_pred["nm017-holdout"])
            out["configs"][name]["bootstrapVsGeneralLR"] = bootstrap(hold, pairs_h, y_h, holdout_preds[name],
                                                                     holdout_preds["general only"])

    if model in NEURAL:
        out["clustering"] = clustering(model, fixtures, vec, data, feats, fold)
    return out


def clustering(model, fixtures, vec, data, feats, fold) -> dict:
    """NM-013 hybrid as merged, the hybrid retuned on both tuning sets, and the aspect-gated
    hybrid tuned on both tuning sets. The pair classifier for the gate uses every aspect; on the
    NM-017 tuning set its probabilities are out-of-fold, so the gate is tuned on honest scores."""
    every = next(c for c in configs(model) if c.name == "all aspects").columns()
    pairs_t, y_t, _ = data["nm017-tuning"]
    clf, c, _ = fit(feats["nm017-tuning"][:, every], y_t, fold)
    p_same = {"nm017-tuning": same_matrix(len(fixtures["nm017-tuning"].articles), pairs_t,
                                          out_of_fold(feats["nm017-tuning"][:, every], y_t, fold, c))}
    for name in ("nm017-holdout", "nm-011", "nm-013"):
        p_same[name] = same_matrix(len(fixtures[name].articles), data[name][0], predict(clf, feats[name][:, every]))
    base = nm013_hybrid_params(model)
    tuning_sets = ("nm017-tuning", "nm-013")
    eval_sets = ("nm017-holdout", "nm-011")
    report = {"nm013Params": base.label()}

    def run_all(params, gate, names):
        return {name: cluster(fixtures[name], vec[name]["general"], params, p_same[name], gate) for name in names}

    report["hybrid (NM-013 params)"] = run_all(base, 0.0, tuning_sets + eval_sets)
    started = time.perf_counter()
    best = {}
    for params, gate in gate_grid(vec["nm017-tuning"]["general"], base):
        key = "aspect-gated hybrid" if gate > 0 else "hybrid (retuned)"
        scores = run_all(params, gate, tuning_sets)
        objective = (np.mean([s["f1"] for s in scores.values()]), -sum(s["falseMergePairs"] for s in scores.values()))
        if key not in best or objective > best[key][0]:
            best[key] = (objective, params, gate)
    report["sweepSeconds"] = round(time.perf_counter() - started, 1)
    for key, (_, params, gate) in best.items():
        report[key] = run_all(params, gate, tuning_sets + eval_sets) | {"params": params.label(), "gate": gate}
    return report


def to_markdown(results: dict) -> str:
    models = [m for m in MODELS if m in results["models"]]
    lines = ["# NM-017 results", "",
             "Generated by `python -m embedding_service.experiments.nm017 evaluate`. Fitted and tuned on "
             "`tuning.json` only; `holdout.json` scored once. Pair metrics cover every article pair within 14 days.", ""]
    hold = results["fixtures"]["nm017-holdout"]
    lines += [f"Held-out pairs: {hold['pairs']} ({hold['same']} same, {hold['related']} related, "
              f"{hold['unrelated']} unrelated, of which {hold['hard']} hard look-alikes).", ""]
    lines += ["## Held-out set, three classes", "",
              "| Model | Representation | Macro F1 | Same P | Same R | Related P | Related R | Hard look-alikes called same | called related |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for m in models:
        r = results["models"][m]
        rows = [("cosine thresholds (baseline)", r["threshold"]["holdout"])]
        rows += [(name, r["configs"][name]["holdout"]) for name in
                 ("general only", "all aspects", "aspects without the model", "all aspects, gold extraction")]
        for name, h in rows:
            lines.append(f"| {m} | {name} | {h['macroF1']:.2f} | {h['same']['precision']:.2f} | {h['same']['recall']:.2f} | "
                         f"{h['related']['precision']:.2f} | {h['related']['recall']:.2f} | "
                         f"{h['hardFalseSame']} of {h['hardUnrelated']} | {h['hardFalseRelated']} |")
    lines += ["", "## Ablation: held-out macro F1", "",
              "Add one aspect to the general embedding, or remove one from the full set.", "",
              "| Representation | " + " | ".join(models) + " |", "| --- |" + " --- |" * len(models)]
    names = []
    for m in models:
        names += [n for n in results["models"][m]["configs"] if n not in names]
    for name in names:
        cells = []
        for m in models:
            entry = results["models"][m]["configs"].get(name)
            cells.append(f"{entry['holdout']['macroF1']:.2f}" if entry else "")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "## Bootstrap, held-out macro F1 difference (90% interval, family blocks)", "",
              "| Model | Representation | vs cosine thresholds | vs general-only classifier |", "| --- | --- | --- | --- |"]
    for m in models:
        for name, entry in results["models"][m]["configs"].items():
            if "bootstrapVsThreshold" in entry:
                a, b = entry["bootstrapVsThreshold"], entry["bootstrapVsGeneralLR"]
                lines.append(f"| {m} | {name} | {a['meanDiff']:+.2f} [{a['ci90'][0]:+.2f}, {a['ci90'][1]:+.2f}] | "
                             f"{b['meanDiff']:+.2f} [{b['ci90'][0]:+.2f}, {b['ci90'][1]:+.2f}] |")
    lines += ["", "## Regression check: same-event pairs on NM-011 (frozen) and NM-013 tuning", "",
              "These sets have no related labels, so only same versus not same is scored.", "",
              "| Model | Representation | NM-011 same P | R | F1 | NM-013 same P | R | F1 |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for m in models:
        r = results["models"][m]
        for name, entry in [("cosine thresholds", r["threshold"]), ("general only", r["configs"]["general only"]),
                            ("all aspects", r["configs"]["all aspects"])]:
            a, b = entry["nm-011"], entry["nm-013"]
            lines.append(f"| {m} | {name} | {a['same']['precision']:.2f} | {a['same']['recall']:.2f} | {a['sameF1']:.2f} | "
                         f"{b['same']['precision']:.2f} | {b['same']['recall']:.2f} | {b['sameF1']:.2f} |")
    lines += ["", "## Clustering with persistent IDs (NM-013 hybrid)", "",
              "| Model | Method | NM-017 held-out F1 | merged pairs | split pairs | NM-011 F1 | merged | split | Tuning F1 (NM-017, NM-013) |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for m in models:
        c = results["models"][m].get("clustering") or {}
        for key in ("hybrid (NM-013 params)", "hybrid (retuned)", "aspect-gated hybrid"):
            if key not in c:
                continue
            h, e = c[key]["nm017-holdout"], c[key]["nm-011"]
            lines.append(f"| {m} | {key} | {h['f1']:.2f} | {h['falseMergePairs']} | {h['falseSplitPairs']} | {e['f1']:.2f} | "
                         f"{e['falseMergePairs']} | {e['falseSplitPairs']} | {c[key]['nm017-tuning']['f1']:.2f}, {c[key]['nm-013']['f1']:.2f} |")
    lines += ["", "Merged gold events on the held-out set:", ""]
    for m in models:
        c = results["models"][m].get("clustering") or {}
        for key in ("hybrid (NM-013 params)", "aspect-gated hybrid"):
            if key in c:
                lines.append(f"- {m}, {key}: {', '.join(c[key]['nm017-holdout']['mergedEvents']) or 'none'}")
    acc = results["extractors"]
    lines += ["", "## Aspect extraction against the event annotations", "",
              "| Set | Occurrence day | Countries exact | Countries found | Agent found | Target found | Some action family |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for name, a in acc.items():
        lines.append(f"| {name} | {a['occurrenceDay']:.2f} | {a['countriesExact']:.2f} | {a['countriesFound']:.2f} | "
                     f"{a['agentFound']:.2f} | {a['targetFound']:.2f} | {a['actionFamilyFound']:.2f} |")
    lines += ["", "Extraction time per article is in `results.json` (`timing`); embedding cost per model is in "
              "`vectors/<model>.json`.", ""]
    return "\n".join(lines)


def evaluate(args) -> None:
    started = time.perf_counter()
    fixtures = {name: load(name) for name in FIXTURES}
    extract_ms = round((time.perf_counter() - started) * 1000 / sum(len(f.articles) for f in fixtures.values()), 1)
    results: dict = {"models": {}, "timing": {"extractMsPerArticle": extract_ms}, "fixtures": {},
                     "extractors": {n: extractor_accuracy(fixtures[n]) for n in ("nm017-tuning", "nm017-holdout")}}
    for name, f in fixtures.items():
        _, y, hard = pairs_and_labels(f)
        results["fixtures"][name] = {"articles": len(f.articles), "pairs": int(len(y)), "same": int(np.sum(y == 2)),
                                     "related": int(np.sum(y == 1)), "unrelated": int(np.sum(y == 0)), "hard": int(hard.sum())}
    for model in args.models:
        if model != "hashing" and not (args.vectors_dir / f"nm017-tuning-{model}.npz").exists():
            logger.warning("No vectors for %s in %s, skipping", model, args.vectors_dir)
            continue
        logger.info("Evaluating %s", model)
        results["models"][model] = evaluate_model(model, fixtures, args.vectors_dir)
    for model in NEURAL:
        meta = args.vectors_dir / f"{model}.json"
        if meta.exists() and model in results["models"]:
            results["models"][model]["embedding"] = json.loads(meta.read_text(encoding="utf-8"))
    results["timing"]["evaluateSeconds"] = round(time.perf_counter() - started, 1)
    args.output_json.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    args.output_md.write_text(to_markdown(results), encoding="utf-8")
    print(to_markdown(results))


# --- private -------------------------------------------------------------------------------------

def private(args) -> None:
    """Aspect-gated hybrid on a private crawl. The classifier is fitted on the NM-017 tuning set and
    the hybrid parameters come from the committed results.json. Aggregates only."""
    from embedding_service.experiments.embedders import encode_all, load_encoder, resolve_device
    from embedding_service.experiments.nm013 import load_private, span_stats

    results = json.loads(args.results.read_text(encoding="utf-8"))
    tuned = results["models"][args.model]["clustering"]
    articles = load_private(args.input)
    private_fx = Fixture("private", {"events": []}, articles, [aspect_lib.extract(a) for a in articles], None,
                         ["private"] * len(articles))
    report: dict = {"articles": len(articles), "model": args.model}
    device = resolve_device(args.device)
    encoder = load_encoder(args.model, device, args.fp16, args.max_length)
    vec: dict[str, np.ndarray] = {}
    with measured(report, "embed"):
        jobs = dict(texts(private_fx))
        if args.model == "qwen3-0.6b":
            jobs.update({kind: jobs["general"] for kind in INSTRUCTIONS})
        for kind, batch in jobs.items():
            if kind in INSTRUCTIONS:
                with qwen_instruction(INSTRUCTIONS[kind]):
                    vec[kind], _ = encode_all(encoder, batch, args.batch_size, device)
            else:
                vec[kind], _ = encode_all(encoder, batch, args.batch_size, device)
    report.update(cuda_peak())
    tune = load("nm017-tuning")
    pairs_t, y_t, _ = pairs_and_labels(tune)
    every = next(c for c in configs(args.model) if c.name == "all aspects").columns()
    clf, _, _ = fit(features(tune, vectors_for(tune, args.model, args.vectors_dir), pairs_t)[:, every], y_t,
                    group_folds(tune, pairs_t))
    days = np.array([x.published for x in private_fx.aspects]) / 86400
    pairs = np.array([(i, j) for i in range(len(articles)) for j in range(i + 1, len(articles))
                      if abs(days[i] - days[j]) <= PAIR_WINDOW_DAYS])
    proba = predict(clf, features(private_fx, vec, pairs)[:, every])
    report["pairsPredicted"] = {label: int(np.sum(proba.argmax(1) == k)) for k, label in enumerate(LABELS)}
    p_same = same_matrix(len(articles), pairs, proba)
    report["methods"] = {}
    for key in ("hybrid (NM-013 params)", "hybrid (retuned)", "aspect-gated hybrid"):
        if key == "hybrid (NM-013 params)":
            params, gate = nm013_hybrid_params(args.model), 0.0
        else:
            params, gate = _params_from_label(tuned[key]["params"]), tuned[key]["gate"]
        clusterer = (AspectGatedHybrid(articles, vec["general"], params, p_same, gate) if gate > 0
                     else HybridClusterer(articles, vec["general"], params))
        assignment = clusterer.run()
        groups = Counter(assignment.values())
        report["methods"][key] = span_stats(articles, assignment) | {
            "events": len(groups), "singletons": sum(v == 1 for v in groups.values()), "largestEvent": max(groups.values()),
            "merges": sum(e["kind"] == "merge" for e in clusterer.log),
            "blockedChecks": dict(Counter(e["check"] for e in clusterer.log if e["kind"].endswith("blocked")))}
    PRIVATE_OUT.mkdir(parents=True, exist_ok=True)
    out = PRIVATE_OUT / f"{args.model}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nSaved to {out} (gitignored). Share only these aggregate numbers.")


def _params_from_label(label: str) -> HybridParams:
    import re
    m = re.match(r"pairs proposals at ([\d.]+), strong (off|[\d.]+), span ([\d.]+) h, context ([\d.]+), guard attach (on|off)", label)
    return HybridParams(float(m[1]), 1.01 if m[2] == "off" else float(m[2]), "pairs", float(m[3]), float(m[4]), m[5] == "on")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("texts")
    for name in ("embed", "private"):
        p = sub.add_parser(name)
        p.add_argument("--model", choices=NEURAL, required=True)
        p.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda", "mps"])
        p.add_argument("--batch-size", type=int, default=16)
        p.add_argument("--max-length", type=int, default=512)
        p.add_argument("--no-fp16", dest="fp16", action="store_false")
        p.add_argument("--out-dir" if name == "embed" else "--vectors-dir", type=Path, default=VECTORS_DIR)
    private_parser = sub.choices["private"]
    private_parser.add_argument("--input", type=Path, required=True)
    private_parser.add_argument("--results", type=Path, default=NM017_DIR / "results.json")
    p = sub.add_parser("evaluate")
    p.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    p.add_argument("--vectors-dir", type=Path, default=VECTORS_DIR)
    p.add_argument("--output-json", type=Path, default=NM017_DIR / "results.json")
    p.add_argument("--output-md", type=Path, default=NM017_DIR / "RESULTS.md")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("embedding_service.pipelines.event_pipeline").setLevel(logging.WARNING)
    if args.command == "texts":
        print(texts_hash())
    elif args.command == "embed":
        embed(args)
    elif args.command == "evaluate":
        evaluate(args)
    else:
        private(args)


if __name__ == "__main__":
    main()
