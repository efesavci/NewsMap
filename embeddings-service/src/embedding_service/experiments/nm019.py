"""NM-019: recover the same-event recall NM-018 lost, without giving back its precision.

  texts     Print the hash of every text that would be embedded for the NM-019 sets.
  embed     Embed the NM-019 tuning and held-out sets with one model (general, action and actor
            texts, as NM-017). Other sets reuse the NM-017 and NM-018 vectors.
  evaluate  Fit pair classifiers on the NM-017 tuning set (optionally plus the NM-019 tuning set)
            with NM-018 time, NM-019 time evidence and role-aware matching, score them on the
            NM-011, NM-017, NM-018 and NM-019 sets, and run the aspect-gated hybrid, including a
            variant where time can only veto a merge.

Extraction is NM-018's (eventtime.py, roles.py), unchanged. Nothing here changes production.
See benchmarks/nm-019/README.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from embedding_service.benchmarks.event_matching import fixture_articles, load_fixture
from embedding_service.experiments import aspects as aspect_lib
from embedding_service.experiments import nm017, nm018
from embedding_service.experiments.timematch import (ROLE_FEATURES, TIME_FEATURES, MatchOptions, firm_conflict,
                                                     pair_rows)

ROOT = nm017.ROOT
NM019_DIR = ROOT / "benchmarks" / "nm-019"
VECTORS_DIR = NM019_DIR / "vectors"
NEW_FIXTURES = {"nm019-tuning": NM019_DIR / "tuning.json", "nm019-holdout": NM019_DIR / "holdout.json"}
MODELS = nm017.MODELS
EVAL_SETS = ("nm019-holdout", "nm018-holdout", "nm017-holdout", "nm-011")
THREE_WAY = {"nm019-holdout", "nm018-holdout", "nm017-holdout", "nm018-dev", "nm019-tuning", "nm017-tuning"}
logger = logging.getLogger("nm019")


# --- data ---------------------------------------------------------------------------------------------

def load_new(name: str) -> nm017.Fixture:
    raw = load_fixture(NEW_FIXTURES[name])
    articles = fixture_articles(raw)
    events = {e["key"]: e for e in raw["events"]}
    extracted = [aspect_lib.extract(a) for a in articles]
    gold = [aspect_lib.from_gold(a, events[a["gold"]]["gold"]) for a in articles]
    family = [events[a["gold"]].get("family", a["gold"]) for a in articles]
    return nm017.Fixture(name, raw, articles, extracted, gold, family)


def load_all(dev_only: bool = False) -> dict[str, nm017.Fixture]:
    out = nm018.load_all(("nm017-tuning", "nm017-holdout", "nm-011", "nm-013", "nm018-dev", "nm018-holdout"))
    out["nm019-tuning"] = load_new("nm019-tuning")
    # Development runs never read the NM-019 held-out set: its slot holds the NM-018 dev set.
    out["nm019-holdout"] = out["nm018-dev"] if dev_only else load_new("nm019-holdout")
    return out


def vectors(fixture: nm017.Fixture, model: str, vectors_dir: Path) -> dict[str, np.ndarray]:
    if fixture.name in NEW_FIXTURES:
        return nm017.vectors_for(fixture, model, vectors_dir)
    return nm018.vectors(fixture, model, nm018.VECTORS_DIR)


# --- features -----------------------------------------------------------------------------------------

MATCH_VARIANTS = {"candidate": MatchOptions(), "7-day window": MatchOptions(late_days=7),
                  "symmetric": MatchOptions(asymmetric=False), "no confidence": MatchOptions(confidence=False),
                  "no repair": MatchOptions(repair=False)}
NM19_NAMES = TIME_FEATURES + ROLE_FEATURES


def feature_table(fixture: nm017.Fixture, vec: dict, pairs: np.ndarray, extraction: nm018.Extraction) -> dict:
    """Column name -> values, for the NM-017, NM-018 and every NM-019 match variant."""
    base = nm017.features(fixture, vec, pairs)
    published = [x.published for x in fixture.aspects]
    new = nm018.new_features(extraction.times, extraction.roles, published, pairs)
    table = {name: base[:, k] for k, name in enumerate(nm018.NM017_NAMES)}
    table |= {name: new[:, k] for k, (name, _) in enumerate(nm018.NEW_FEATURES)}
    titles = [a["title"] for a in fixture.articles]
    entities = [x.entities for x in fixture.aspects]
    for variant, options in MATCH_VARIANTS.items():
        rows = pair_rows(extraction.times, extraction.roles, titles, entities, pairs, options)
        suffix = "" if variant == "candidate" else f"@{variant}"
        table |= {name + suffix: rows[:, k] for k, name in enumerate(NM19_NAMES)}
        table |= aligned(table, suffix)
    table |= aligned(table, "", window_only_days=True)
    return table


ALIGNED = ("same_day18", "within_day18", "log_day_gap18", "log_hours_apart18")


def aligned(table: dict, suffix: str, window_only_days: bool = False) -> dict:
    """NM-018 time columns with explained gaps removed: when the later article is a late report of
    the earlier one's day, or the earlier one previews the later one's day, the pair is fed to the
    NM-018 classifier as if both were dated alike and published within a day. Everything else, firm
    conflicts and pairs that are merely compatible, keeps NM-018's time evidence, so look-alikes
    are judged as before. `window_only_days` (an ablation) also removes the day gap for pairs that
    are only compatible because one day was defaulted to publication."""
    explained = (table["t_late_report" + suffix] > 0) | (table["t_preview" + suffix] > 0)
    window_only = (table["t_within" + suffix] > 0) & (table["t_firm_conflict" + suffix] == 0) & ~explained
    if not window_only_days:
        window_only &= False
    out = {}
    for name in ALIGNED:
        col = table[name].copy()
        if name == "log_hours_apart18":
            col[explained] = np.minimum(col[explained], np.log1p(24.0))
        else:
            col[explained | window_only] = {"same_day18": 1.0, "within_day18": 1.0, "log_day_gap18": 0.0}[name]
        out[name + "@aligned" + suffix + ("+window" if window_only_days else "")] = col
    return out


def group(name: str) -> list[str]:
    if name == "time19":
        return list(TIME_FEATURES)
    if name == "roles19":
        return list(ROLE_FEATURES)
    return nm018._group(name)


def cols(*groups: str, drop: tuple[str, ...] = (), suffix: str = "") -> tuple[str, ...]:
    out = []
    for g in groups:
        for c in group(g):
            if c in drop:
                continue
            out.append(c + suffix if g in {"time19", "roles19"} and suffix else c)
    return tuple(out)


@dataclass(frozen=True)
class PairConfig:
    name: str
    columns: tuple[str, ...]
    augmented: bool = False       # train on the NM-017 tuning set plus the NM-019 tuning set


BASE = ("general", "action", "location", "quantities")


CANDIDATE = "NM-019: NM-018 with explained gaps aligned"


def _aligned(columns: tuple[str, ...], suffix: str = "") -> tuple[str, ...]:
    return tuple(f"{c}@aligned{suffix}" if c in ALIGNED else c for c in columns)


def pair_configs() -> list[PairConfig]:
    nm018_all = cols(*BASE, "actors18", "time18")
    out = [
        PairConfig("NM-017 all aspects", cols(*BASE, "actors", "time")),
        PairConfig("NM-018 all aspects", nm018_all),
        PairConfig("NM-018 without publication gap", cols(*BASE, "actors18", "time18", drop=("log_hours_apart18",))),
        PairConfig(CANDIDATE, _aligned(nm018_all)),
        PairConfig("NM-019, 7-day window", _aligned(nm018_all, "@7-day window")),
        PairConfig("NM-019, also align window-compatible days", _aligned(nm018_all, "+window")),
        PairConfig("NM-019, symmetric windows", _aligned(nm018_all, "@symmetric")),
        PairConfig("NM-019, no confidence", _aligned(nm018_all, "@no confidence")),
        PairConfig("NM-019, no time repair", _aligned(nm018_all, "@no repair")),
        PairConfig("NM-019 with role-aware matching", _aligned(nm018_all) + tuple(ROLE_FEATURES)),
        PairConfig("NM-019 time features instead of NM-018's", cols(*BASE, "actors18", "time19")),
        PairConfig("NM-019 time features and role-aware matching instead", cols(*BASE, "time19", "roles19")),
    ]
    for name in ("NM-018 all aspects", CANDIDATE, "NM-019 with role-aware matching",
                 "NM-019 time features and role-aware matching instead"):
        config = next(c for c in out if c.name == name)
        out.append(PairConfig(name + " + NM-019 tuning", config.columns, True))
    out.append(PairConfig("no time, role-aware + NM-019 tuning", cols(*BASE, "roles19"), True))
    return out


# --- training -----------------------------------------------------------------------------------------

def training(config: PairConfig, fixtures, tables, data):
    """Stacked training matrix, labels, family folds and the slice of each training set."""
    names = ("nm017-tuning", "nm019-tuning") if config.augmented else ("nm017-tuning",)
    xs, ys, families, slices, start = [], [], [], {}, 0
    for n in names:
        x = np.column_stack([tables[n][c] for c in config.columns])
        pairs, y, _ = data[n]
        xs.append(x)
        ys.append(y)
        families += [f"{n}:{fixtures[n].family[i]}" for i, _ in pairs]
        slices[n] = slice(start, start + len(y))
        start += len(y)
    fam = sorted(set(families))
    order = np.random.default_rng(nm017.SEED).permutation(len(fam))
    fold_of = {fam[k]: rank % 5 for rank, k in enumerate(order)}
    return np.vstack(xs), np.concatenate(ys), np.array([fold_of[f] for f in families]), slices


def x_of(config: PairConfig, table: dict) -> np.ndarray:
    return np.column_stack([table[c] for c in config.columns])


# --- evaluate -----------------------------------------------------------------------------------------

def missed_by_tag(fixture: nm017.Fixture, pairs: np.ndarray, y: np.ndarray, pred: np.ndarray) -> dict:
    tags = {e["key"]: e.get("tags", []) for e in fixture.raw["events"]}
    out: dict = defaultdict(lambda: [0, 0])
    for k, (i, j) in enumerate(pairs):
        if y[k] != 2:
            continue
        for tag in tags[fixture.articles[i]["gold"]] or ["untagged"]:
            out[tag][1] += 1
            out[tag][0] += int(pred[k] != 2)
    return {t: {"missed": m, "same": s} for t, (m, s) in sorted(out.items())}


def evaluate_model(model: str, fixtures, extractions, vectors_dir: Path, skip_clustering: bool = False) -> dict:
    names = list(fixtures)
    vec = {n: vectors(fixtures[n], model, vectors_dir) for n in names}
    data = {n: nm017.pairs_and_labels(fixtures[n]) for n in names}
    tables = {n: feature_table(fixtures[n], vec[n], data[n][0], extractions[n]) for n in names}
    out: dict = {"model": model, "configs": {}}
    preds, models = {}, {}
    for config in pair_configs():
        x, y, fold, slices = training(config, fixtures, tables, data)
        clf, c, cv = nm017.fit(x, y, fold)
        models[config.name] = (clf, c, x, y, fold, slices)
        entry = {"columns": list(config.columns), "augmented": config.augmented, "C": c, "tuningCvMacroF1": round(cv, 4)}
        for n in EVAL_SETS + ("nm019-tuning",):
            proba = nm017.predict(clf, x_of(config, tables[n]))
            pred = proba.argmax(1)
            preds[(config.name, n)] = pred
            entry[n] = nm017.pair_report(data[n][1], pred, data[n][2], three_way=n in THREE_WAY)
            if n in ("nm019-holdout", "nm018-holdout"):
                entry[n]["missedSameByTag"] = missed_by_tag(fixtures[n], data[n][0], data[n][1], pred)
        if config.name in ("NM-018 all aspects", CANDIDATE, "NM-019 with role-aware matching"):
            entry["weights"] = {col: [round(float(w), 3) for w in clf[-1].coef_[:, k]]
                                for k, col in enumerate(config.columns)}
        out["configs"][config.name] = entry
    for config in pair_configs():
        for n in ("nm019-holdout", "nm018-holdout", "nm017-holdout"):
            pairs, y, _ = data[n]
            out["configs"][config.name].setdefault("bootstrapVsNM018", {})[n] = nm017.bootstrap(
                fixtures[n], pairs, y, preds[(config.name, n)], preds[("NM-018 all aspects", n)])
    if model in nm017.NEURAL and not skip_clustering:
        out["clustering"] = clustering(model, fixtures, vec, data, tables, models, extractions)
    return out


CLUSTER_CONFIGS = ("NM-017 all aspects", "NM-018 all aspects", CANDIDATE, "NM-019 with role-aware matching",
                   CANDIDATE + " + NM-019 tuning", "NM-019 time features and role-aware matching instead + NM-019 tuning")
VETO_CONFIG = "no time, role-aware + NM-019 tuning"


def clustering(model, fixtures, vec, data, tables, models, extractions) -> dict:
    """Aspect-gated NM-013 hybrid. Gate and merge floor are tuned on the training sets (out-of-fold
    probabilities) and NM-013, never on a scored set. The veto row uses a classifier without time
    and then sets P(same) to zero only for pairs with a firm, unexplained day conflict, so time can
    block a merge but never split one."""
    base_params = nm017.nm013_hybrid_params(model)
    report = {"hybrid (NM-013 params)": {n: nm017.cluster(fixtures[n], vec[n]["general"], base_params, None, 0.0)
                                         for n in EVAL_SETS}}
    configs = {c.name: c for c in pair_configs()}
    for key in CLUSTER_CONFIGS + (VETO_CONFIG,):
        config = configs[key]
        clf, c, x, y, fold, slices = models[key]
        oof = nm017.out_of_fold(x, y, fold, c)
        veto = key == VETO_CONFIG
        p_same = {}
        for n in list(slices) + ["nm-013", *EVAL_SETS]:
            pairs = data[n][0]
            proba = oof[slices[n]] if n in slices else nm017.predict(clf, x_of(config, tables[n]))
            if veto:
                titles = [a["title"] for a in fixtures[n].articles]
                proba = proba.copy()
                proba[firm_conflict(extractions[n].times, titles, pairs), 2] = 0.0
            p_same[n] = nm017.same_matrix(len(fixtures[n].articles), pairs, proba)
        tuning_sets = tuple(slices) + ("nm-013",)
        best = None
        for params, gate in nm017.gate_grid(vec["nm017-tuning"]["general"], base_params):
            if gate <= 0:
                continue
            scores = {n: nm017.cluster(fixtures[n], vec[n]["general"], params, p_same[n], gate) for n in tuning_sets}
            objective = (np.mean([s["f1"] for s in scores.values()]), -sum(s["falseMergePairs"] for s in scores.values()))
            if best is None or objective > best[0]:
                best = (objective, params, gate)
        _, params, gate = best
        label = "time veto only, role-aware, NM-019 tuning" if veto else key
        report[f"gated, {label}"] = {n: nm017.cluster(fixtures[n], vec[n]["general"], params, p_same[n], gate)
                                     for n in EVAL_SETS} | {"params": params.label(), "gate": gate,
                                                            "tunedOn": list(tuning_sets)}
    return report


def time_accuracy(fixtures, extractions) -> dict:
    out = {}
    for n in ("nm019-tuning", "nm019-holdout", "nm018-holdout"):
        f, ex = fixtures[n], extractions[n]
        gold = [x.day for x in f.gold_aspects]
        sources = Counter(t.source for t in ex.times)
        out[n] = {"articles": len(gold), "dayAccuracy": round(sum(t.day == g for t, g in zip(ex.times, gold)) / len(gold), 3),
                  "sources": dict(sources)}
    return out


def evaluate(args) -> None:
    started = time.perf_counter()
    fixtures = load_all(args.dev_only)
    extractions = {n: nm018.extract(f, nm018.NM018_VARIANT) for n, f in fixtures.items()}
    results: dict = {"devOnly": args.dev_only, "fixtures": {}, "models": {}, "time": time_accuracy(fixtures, extractions)}
    for name, f in fixtures.items():
        _, y, hard = nm017.pairs_and_labels(f)
        results["fixtures"][name] = {"articles": len(f.articles), "pairs": len(y), "same": int(np.sum(y == 2)),
                                     "related": int(np.sum(y == 1)), "hard": int(hard.sum())}
    for model in args.models:
        if model != "hashing" and not (args.vectors_dir / f"nm019-tuning-{model}.npz").exists():
            logger.warning("No NM-019 vectors for %s in %s, skipping", model, args.vectors_dir)
            continue
        logger.info("Evaluating %s", model)
        results["models"][model] = evaluate_model(model, fixtures, extractions, args.vectors_dir, args.pairs_only)
    results["evaluateSeconds"] = round(time.perf_counter() - started, 1)
    args.output_json.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    args.output_md.write_text(to_markdown(results), encoding="utf-8")
    print(to_markdown(results))


# --- report ----------------------------------------------------------------------------------------------

def _f(x: float) -> str:
    return f"{x:.2f}"


SET_TITLES = {"nm019-holdout": "NM-019 held-out (independent, frozen before code)",
              "nm018-holdout": "NM-018 held-out (post-hoc: used to diagnose NM-019)",
              "nm017-holdout": "NM-017 held-out (comparison)"}


def to_markdown(results: dict) -> str:
    lines = ["# NM-019 results", "",
             "Generated by `python -m embedding_service.experiments.nm019 evaluate`. Pair classifiers are fitted on the "
             "NM-017 tuning set, or on it plus the NM-019 tuning set (rows marked `+ NM-019 tuning`). Extraction is "
             "NM-018's, unchanged.", ""]
    if results["devOnly"]:
        lines += ["**Development run**: the NM-019 held-out slot holds the NM-018 dev set.", ""]
    h = results["fixtures"]["nm019-holdout"]
    lines += [f"NM-019 held-out: {h['articles']} articles, {h['pairs']} pairs ({h['same']} same, {h['related']} related, "
              f"{h['hard']} hard look-alikes).", ""]
    lines += ["Occurrence day accuracy (NM-018 extraction): " + ", ".join(
        f"{n} {_f(t['dayAccuracy'])}" for n, t in results["time"].items()), ""]
    models = [m for m in MODELS if m in results["models"]]
    for held, title in SET_TITLES.items():
        lines += [f"## Pairs, {title}", "",
                  "| Model | Classifier | Macro F1 | Same P | R | F1 | Related P | R | F1 | Hard called same | Δ macro F1 vs NM-018 [90% CI] |",
                  "| --- | --- |" + " --- |" * 9]
        for m in models:
            for name, entry in results["models"][m]["configs"].items():
                r, b = entry[held], entry["bootstrapVsNM018"][held]
                lines.append(f"| {m} | {name} | {_f(r['macroF1'])} | {_f(r['same']['precision'])} | {_f(r['same']['recall'])} | "
                             f"{_f(r['same']['f1'])} | {_f(r['related']['precision'])} | {_f(r['related']['recall'])} | "
                             f"{_f(r['related']['f1'])} | {r['hardFalseSame']} of {r['hardUnrelated']} | "
                             f"{b['meanDiff']:+.2f} [{b['ci90'][0]:+.2f}, {b['ci90'][1]:+.2f}] |")
        lines.append("")
    lines += ["## Pairs, NM-011 (easy paraphrases, same versus not same)", "",
              "| Model | Classifier | Same P | R | F1 |", "| --- | --- | --- | --- | --- |"]
    for m in models:
        for name, entry in results["models"][m]["configs"].items():
            r = entry["nm-011"]["same"]
            lines.append(f"| {m} | {name} | {_f(r['precision'])} | {_f(r['recall'])} | {_f(r['f1'])} |")
    lines += ["", "## Missed same pairs by phenomenon, NM-019 held-out", ""]
    focus = ("NM-018 all aspects", CANDIDATE, "NM-019 with role-aware matching")
    for m in models:
        tags = results["models"][m]["configs"][focus[0]]["nm019-holdout"]["missedSameByTag"]
        lines += [f"{m}:", "", "| Tag | Same pairs | " + " | ".join(f"missed, {f}" for f in focus) + " |",
                  "| --- | --- |" + " --- |" * len(focus)]
        for tag in tags:
            missed = [str(results["models"][m]["configs"][f]["nm019-holdout"]["missedSameByTag"][tag]["missed"]) for f in focus]
            lines.append(f"| {tag} | {tags[tag]['same']} | " + " | ".join(missed) + " |")
        lines.append("")
    lines += ["## Clustering, aspect-gated NM-013 hybrid", "",
              "| Model | Method | NM-019 F1 | false merges | false splits | NM-018 F1 | false merges | false splits | NM-017 F1 | false merges | NM-011 F1 | false merges |",
              "| --- | --- |" + " --- |" * 10]
    for m in models:
        for key, e in (results["models"][m].get("clustering") or {}).items():
            a, b, c, d = e["nm019-holdout"], e["nm018-holdout"], e["nm017-holdout"], e["nm-011"]
            lines.append(f"| {m} | {key} | {_f(a['f1'])} | {a['falseMergePairs']} | {a['falseSplitPairs']} | {_f(b['f1'])} | "
                         f"{b['falseMergePairs']} | {b['falseSplitPairs']} | {_f(c['f1'])} | {c['falseMergePairs']} | "
                         f"{_f(d['f1'])} | {d['falseMergePairs']} |")
    lines.append("")
    return "\n".join(lines)


# --- embed -------------------------------------------------------------------------------------------------

def texts_hash() -> str:
    import spacy
    payload = {"spacy": spacy.__version__,
               "embedders": (ROOT / "src/embedding_service/experiments/embedders.py").read_text(encoding="utf-8"),
               "texts": {name: nm017.texts(load_new(name)) for name in NEW_FIXTURES}}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def embed(args) -> None:
    from embedding_service.experiments.embedders import MODELS as SPECS
    from embedding_service.experiments.embedders import encode_all, load_encoder, resolve_device
    from embedding_service.experiments.nm013 import versions
    from embedding_service.experiments.resources import measured

    device = resolve_device(args.device)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    run = {"model": args.model, "hfName": SPECS[args.model].hf_name, "device": device, "versions": versions()}
    with measured(run, "load"):
        encoder = load_encoder(args.model, device, False, 512)
    count = 0
    with measured(run, "embed"):
        for name in NEW_FIXTURES:
            fixture = load_new(name)
            saved = {}
            for kind, batch in nm017.texts(fixture).items():
                vectors_, _ = encode_all(encoder, batch, args.batch_size, device)
                count += len(batch)
                saved.update({f"{kind}|{a['id']}": v for a, v in zip(fixture.articles, vectors_, strict=True)})
            np.savez_compressed(args.out_dir / f"{name}-{args.model}.npz", **saved)
    run["texts"] = count
    (args.out_dir / f"{args.model}.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("texts")
    p = sub.add_parser("embed")
    p.add_argument("--model", choices=nm017.NEURAL, required=True)
    p.add_argument("--device", default="cpu", choices=["auto", "cpu", "cuda", "mps"])
    p.add_argument("--batch-size", type=int, default=8)
    p.add_argument("--out-dir", type=Path, default=VECTORS_DIR)
    p = sub.add_parser("evaluate")
    p.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    p.add_argument("--vectors-dir", type=Path, default=VECTORS_DIR)
    p.add_argument("--output-json", type=Path, default=NM019_DIR / "results.json")
    p.add_argument("--output-md", type=Path, default=NM019_DIR / "RESULTS.md")
    p.add_argument("--pairs-only", action="store_true", help="skip the clustering sweep")
    p.add_argument("--dev-only", action="store_true", help="score the NM-018 dev set in place of the NM-019 held-out set")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("embedding_service.pipelines.event_pipeline").setLevel(logging.WARNING)
    if args.command == "texts":
        print(texts_hash())
    elif args.command == "embed":
        embed(args)
    else:
        evaluate(args)


if __name__ == "__main__":
    main()
