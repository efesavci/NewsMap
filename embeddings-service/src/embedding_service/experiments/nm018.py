"""NM-018: occurrence time and actor/target roles, compared with NM-017 by ablation.

  texts     Print the hash of every text that would be embedded for the NM-018 sets.
  embed     Embed the general, action and actor texts of the NM-018 dev and held-out sets with one
            model (the NM-017 sets reuse benchmarks/nm-017/vectors).
  evaluate  Score extraction (time and roles) on the NM-018 and NM-017 sets, then fit the NM-017
            pair classifier on the NM-017 tuning set with NM-017 or NM-018 time and roles and
            every single-switch ablation, score it once on the NM-017 and NM-018 held-out sets,
            and run the aspect-gated hybrid for false merges.

Nothing here changes the production worker. See benchmarks/nm-018/README.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
from dataclasses import dataclass, fields, replace
from datetime import date
from pathlib import Path

import numpy as np

from embedding_service.benchmarks.event_matching import fixture_articles, load_fixture
from embedding_service.events.event_matcher import parse_timestamp
from embedding_service.experiments import aspects as aspect_lib
from embedding_service.experiments import nm017
from embedding_service.experiments.eventtime import EPOCH, EventTime, TimeOptions, extract_time
from embedding_service.experiments.roles import RoleOptions, Roles, extract_roles, head_overlap, overlap, same_actor

ROOT = nm017.ROOT
NM018_DIR = ROOT / "benchmarks" / "nm-018"
VECTORS_DIR = NM018_DIR / "vectors"
NEW_FIXTURES = {"nm018-dev": NM018_DIR / "dev.json", "nm018-holdout": NM018_DIR / "holdout.json"}
MODELS = nm017.MODELS
logger = logging.getLogger("nm018")


# --- fixtures and extraction ----------------------------------------------------------------------

def load_new(name: str) -> nm017.Fixture:
    raw = load_fixture(NEW_FIXTURES[name])
    articles = fixture_articles(raw)
    events = {e["key"]: e for e in raw["events"]}
    annotation = {a["id"]: a["annotation"] for e in raw["events"] for a in e["articles"]}
    for article in articles:
        article["annotation"] = annotation[article["id"]]
    extracted = [aspect_lib.extract(a) for a in articles]
    gold = [aspect_lib.from_gold(a, events[a["gold"]]["gold"]) for a in articles]
    family = [events[a["gold"]].get("family", a["gold"]) for a in articles]
    return nm017.Fixture(name, raw, articles, extracted, gold, family)


def load_all(names=None) -> dict[str, nm017.Fixture]:
    out = {}
    for name in names or ("nm017-tuning", "nm017-holdout", "nm-011", "nm-013", "nm018-dev", "nm018-holdout"):
        out[name] = load_new(name) if name in NEW_FIXTURES else nm017.load(name)
    return out


@dataclass(frozen=True)
class Variant:
    """One extractor configuration: NM-017's rules, NM-018's, or NM-018 with one switch off."""
    name: str
    time: TimeOptions | None      # None: NM-017 time
    roles: RoleOptions | None     # None: NM-017 roles


NM017_VARIANT = Variant("NM-017", None, None)
NM018_VARIANT = Variant("NM-018", TimeOptions(), RoleOptions())


def ablation_variants() -> list[Variant]:
    out = [NM017_VARIANT, NM018_VARIANT]
    for f in fields(TimeOptions):
        out.append(Variant(f"NM-018, time without {f.name.replace('_', ' ')}",
                           replace(TimeOptions(), **{f.name: not getattr(TimeOptions(), f.name)}), RoleOptions()))
    for f in fields(RoleOptions):
        out.append(Variant(f"NM-018, roles without {f.name.replace('_', ' ')}", TimeOptions(),
                           replace(RoleOptions(), **{f.name: False})))
    return out


def time_of(article: dict, options: TimeOptions | None, aspects: aspect_lib.Aspects) -> EventTime:
    published = parse_timestamp(article["publishedAt"])
    if options is None:
        pub_day = (published.date() - EPOCH).days
        return EventTime(aspects.day, "publication" if aspects.day == pub_day else "nm017",
                         {("day", d) for d in aspects.reference_days}, pub_day)
    return extract_time(article["title"], article.get("excerpt", ""), published, options)


def roles_of(article: dict, options: RoleOptions | None, aspects: aspect_lib.Aspects) -> Roles:
    if options is None:
        return Roles(set(aspects.agents), set(aspects.targets))
    return extract_roles(article["title"], article.get("excerpt", ""), options)


@dataclass
class Extraction:
    times: list[EventTime]
    roles: list[Roles]


def extract(fixture: nm017.Fixture, variant: Variant) -> Extraction:
    return Extraction([time_of(a, variant.time, x) for a, x in zip(fixture.articles, fixture.aspects)],
                      [roles_of(a, variant.roles, x) for a, x in zip(fixture.articles, fixture.aspects)])


# --- extraction scores ----------------------------------------------------------------------------

def _prf(tp: int, predicted: int, gold: int) -> dict:
    p, r = tp / max(1, predicted), tp / max(1, gold)
    return {"tp": tp, "predicted": predicted, "gold": gold, "precision": round(p, 3), "recall": round(r, 3),
            "f1": round(0.0 if tp == 0 else 2 * p * r / (p + r), 3)}


def match_mentions(predicted: set[str], gold: list[list[str]]) -> int:
    """True positives: each gold entry (a list of acceptable surface forms) matches at most once."""
    used, tp = set(), 0
    for p in sorted(predicted):
        for k, entry in enumerate(gold):
            if k not in used and any(same_actor(p, g) for g in entry):
                used.add(k)
                tp += 1
                break
    return tp


def _ref_value(ref: str) -> tuple[str, int]:
    parts = ref.split("-")
    if len(parts) == 1:
        return "year", int(parts[0])
    if len(parts) == 2:
        return "month", int(parts[0]) * 100 + int(parts[1])
    return "day", (date.fromisoformat(ref) - EPOCH).days


def _ref_matches(predicted: tuple[str, int], gold: tuple[str, int]) -> bool:
    """A reference matches at the gold granularity; a day within one day counts (week phrases)."""
    pg, pv = predicted
    gg, gv = gold
    if gg == "day":
        return pg == "day" and abs(pv - gv) <= 1
    as_day = EPOCH.toordinal() + pv if pg == "day" else None
    if gg == "month":
        if pg == "month":
            return pv == gv
        return pg == "day" and (date.fromordinal(as_day).year * 100 + date.fromordinal(as_day).month) == gv
    if pg == "year":
        return pv == gv
    if pg == "month":
        return pv // 100 == gv
    return date.fromordinal(as_day).year == gv


def time_scores(fixture: nm017.Fixture, extraction: Extraction) -> dict:
    gold_days = [x.day for x in fixture.gold_aspects]
    pub_days = [t.published_day for t in extraction.times]
    got = [t.day for t in extraction.times]
    n = len(got)
    moved_gold = [g != p for g, p in zip(gold_days, pub_days)]
    moved_pred = [d != p for d, p in zip(got, pub_days)]
    tp = sum(m and d == g for m, d, g in zip(moved_pred, got, gold_days))
    out = {"articles": n, "dayAccuracy": round(sum(d == g for d, g in zip(got, gold_days)) / n, 3),
           "moved": _prf(tp, sum(moved_pred), sum(moved_gold)),
           "movedCorrectWhereNeeded": int(sum(mg and d == g for mg, d, g in zip(moved_gold, got, gold_days)))}
    if all("annotation" in a for a in fixture.articles):
        rtp = rpred = rgold = 0
        for article, t in zip(fixture.articles, extraction.times):
            gold = [_ref_value(r) for r in article["annotation"]["references"]]
            predicted = sorted(t.references)
            used = set()
            for p in predicted:
                for k, g in enumerate(gold):
                    if k not in used and _ref_matches(p, g):
                        used.add(k)
                        rtp += 1
                        break
            rpred += len(predicted)
            rgold += len(gold)
        out["references"] = _prf(rtp, rpred, rgold)
    return out


def role_scores(fixture: nm017.Fixture, extraction: Extraction) -> dict:
    """Per-article micro P/R/F1 against the NM-018 annotation. For the NM-017 sets, which only
    annotate events, the share of articles where some gold agent or target was found."""
    if all("annotation" in a for a in fixture.articles):
        out = {}
        for role in ("agents", "targets"):
            tp = pred = gold = 0
            for article, r in zip(fixture.articles, extraction.roles):
                predicted = r.agents if role == "agents" else r.targets
                entries = article["annotation"][role]
                tp += match_mentions(predicted, entries)
                pred += len(predicted)
                gold += len(entries)
            out[role] = _prf(tp, pred, gold)
        return out
    gold = fixture.gold_aspects
    out = {}
    for role in ("agents", "targets"):
        hits = total = 0
        for g, r in zip(gold, extraction.roles):
            names = getattr(g, role)
            if not names:
                continue
            total += 1
            hits += overlap(names, r.agents if role == "agents" else r.targets)
        out[role] = {"found": round(hits / max(1, total), 3), "articles": total}
    return out


def lexicon_audit(fixture: nm017.Fixture) -> dict:
    """How many gold actor head words the hand-written lists in eventtime.py and roles.py name."""
    from embedding_service.experiments import roles as roles_lib
    hand = (roles_lib.REPORTING | roles_lib.ACCUSING | roles_lib.CLAIMING | roles_lib.REVERSING
            | roles_lib.UNACCUSATIVE_PEOPLE | roles_lib.QUANTITY_HEADS)
    heads = [entry[0].lower().split()[-1] for a in fixture.articles for role in ("agents", "targets")
             for entry in a["annotation"][role]]
    return {"goldActorHeads": len(heads), "inHandLists": sum(h in hand for h in heads),
            "handListWords": len(hand)}


# --- pair features ---------------------------------------------------------------------------------

NEW_FEATURES: list[tuple[str, str]] = [
    ("same_day18", "time18"), ("within_day18", "time18"), ("log_day_gap18", "time18"), ("stated_both", "time18"),
    ("cross_reference18", "time18"), ("shared_reference", "time18"), ("log_hours_apart18", "time18"),
    ("agent_match18", "actors18"), ("target_match18", "actors18"), ("role_swap18", "actors18"),
    ("role_consistent18", "actors18"),
]
NM017_NAMES = [name for name, _, _ in nm017.FEATURES]
ALL_NAMES = NM017_NAMES + [name for name, _ in NEW_FEATURES]


def _sign(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return 1.0 if head_overlap(a, b) else -1.0


def new_features(times: list[EventTime], roles: list[Roles], published: list[float], pairs: np.ndarray) -> np.ndarray:
    rows = []
    for i, j in pairs:
        a, b, ra, rb = times[i], times[j], roles[i], roles[j]
        gap = abs(a.day - b.day)
        cross = any(abs(a.day - d) <= 1 for d in b.reference_days) or any(abs(b.day - d) <= 1 for d in a.reference_days)
        shared = bool(a.references & b.references)
        swap = head_overlap(ra.agents, rb.targets) or head_overlap(ra.targets, rb.agents)
        same_roles = head_overlap(ra.agents, rb.agents) or head_overlap(ra.targets, rb.targets)
        rows.append([float(gap == 0), float(gap <= 1), float(np.log1p(min(gap, 30))), float(a.stated and b.stated),
                     float(cross), float(shared), float(np.log1p(abs(published[i] - published[j]) / 3600)),
                     _sign(ra.agents, rb.agents), _sign(ra.targets, rb.targets), float(swap),
                     float(same_roles and not swap)])
    return np.array(rows, dtype=np.float64).reshape(len(pairs), len(NEW_FEATURES))


@dataclass(frozen=True)
class PairConfig:
    name: str
    columns: tuple[str, ...]
    variant: str = "NM-018"       # which extraction fills the time18 and actors18 columns


def _group(name: str) -> list[str]:
    if name in {"time18", "actors18"}:
        return [n for n, g in NEW_FEATURES if g == name]
    return [n for n, g, _ in nm017.FEATURES if g == name]


def _cols(*groups: str, drop: tuple[str, ...] = ()) -> tuple[str, ...]:
    return tuple(c for g in groups for c in _group(g) if c not in drop)


def pair_configs(variants: list[Variant]) -> list[PairConfig]:
    base = ("action", "location", "quantities")
    out = [
        PairConfig("general only", _cols("general")),
        PairConfig("general + NM-017 time", _cols("general", "time")),
        PairConfig("general + NM-018 time", _cols("general", "time18")),
        PairConfig("general + NM-017 actors", _cols("general", "actors")),
        PairConfig("general + NM-017 actors, no actor cosine", _cols("general", "actors", drop=("cos_actors",))),
        PairConfig("general + NM-018 actors", _cols("general", "actors18")),
        PairConfig("general + NM-018 time and actors", _cols("general", "time18", "actors18")),
        PairConfig("NM-017 all aspects", _cols("general", *base, "actors", "time")),
        PairConfig("NM-017 all aspects, NM-018 time", _cols("general", *base, "actors", "time18")),
        PairConfig("NM-017 all aspects, NM-018 actors", _cols("general", *base, "actors18", "time")),
        PairConfig("NM-018 all aspects", _cols("general", *base, "actors18", "time18")),
        PairConfig("NM-018 all aspects, both time sets", _cols("general", *base, "actors18", "time18", "time")),
        PairConfig("NM-018 aspects without the model",
                   tuple(c for c in _cols("general", *base, "actors18", "time18") if not c.startswith("cos_"))),
    ]
    every = _cols("general", *base, "actors18", "time18")
    for v in variants:
        if v.name.startswith("NM-018, "):
            out.append(PairConfig(f"NM-018 all aspects ({v.name[8:]})", every, v.name))
    return out


# --- evaluate ---------------------------------------------------------------------------------------

def vectors(fixture: nm017.Fixture, model: str, nm018_vectors: Path) -> dict[str, np.ndarray]:
    directory = nm018_vectors if fixture.name in NEW_FIXTURES else nm017.VECTORS_DIR
    return nm017.vectors_for(fixture, model, directory)


def evaluate_model(model: str, fixtures, extractions, variants, nm018_vectors: Path) -> dict:
    names = list(fixtures)
    vec = {n: vectors(fixtures[n], model, nm018_vectors) for n in names}
    data = {n: nm017.pairs_and_labels(fixtures[n]) for n in names}
    base = {n: nm017.features(fixtures[n], vec[n], data[n][0]) for n in names}
    full = {}
    for v in variants:
        for n in names:
            ex = extractions[v.name][n]
            published = [x.published for x in fixtures[n].aspects]
            full[(v.name, n)] = np.hstack([base[n], new_features(ex.times, ex.roles, published, data[n][0])])
    pairs_t, y_t, _ = data["nm017-tuning"]
    fold = nm017.group_folds(fixtures["nm017-tuning"], pairs_t)
    out: dict = {"model": model, "configs": {}}
    preds = {}
    for config in pair_configs(variants):
        cols = [ALL_NAMES.index(c) for c in config.columns]
        x_t = full[(config.variant, "nm017-tuning")][:, cols]
        clf, c, cv = nm017.fit(x_t, y_t, fold)
        entry = {"columns": list(config.columns), "variant": config.variant, "C": c, "tuningCvMacroF1": round(cv, 4)}
        for n in ("nm017-holdout", "nm018-holdout", "nm018-dev"):
            pred = nm017.predict(clf, full[(config.variant, n)][:, cols]).argmax(1)
            preds[(config.name, n)] = pred
            entry[n] = nm017.pair_report(data[n][1], pred, data[n][2])
        for n in ("nm-011",):
            entry[n] = nm017.pair_report(data[n][1], nm017.predict(clf, full[(config.variant, n)][:, cols]).argmax(1),
                                         data[n][2], three_way=False)
        out["configs"][config.name] = entry
    for config in pair_configs(variants):
        for n in ("nm017-holdout", "nm018-holdout"):
            pairs, y, _ = data[n]
            out["configs"][config.name].setdefault("bootstrapVsNM017", {})[n] = nm017.bootstrap(
                fixtures[n], pairs, y, preds[(config.name, n)], preds[("NM-017 all aspects", n)])
    if model in nm017.NEURAL:
        out["clustering"] = clustering(model, fixtures, vec, data, full, fold)
    return out


def clustering(model, fixtures, vec, data, full, fold) -> dict:
    """Aspect-gated NM-013 hybrid with the NM-017 or the NM-018 full pair classifier. Gate and
    merge floor are tuned on the NM-017 tuning set (out-of-fold probabilities) and NM-013."""
    report = {}
    base_params = nm017.nm013_hybrid_params(model)
    configs = {c.name: c for c in pair_configs([NM017_VARIANT, NM018_VARIANT])}
    tuning_sets, eval_sets = ("nm017-tuning", "nm-013"), ("nm017-holdout", "nm-011", "nm018-holdout")
    report["hybrid (NM-013 params)"] = {n: nm017.cluster(fixtures[n], vec[n]["general"], base_params, None, 0.0)
                                        for n in tuning_sets + eval_sets}
    for key in ("NM-017 all aspects", "NM-018 all aspects"):
        config = configs[key]
        cols = [ALL_NAMES.index(c) for c in config.columns]
        pairs_t, y_t, _ = data["nm017-tuning"]
        x_t = full[(config.variant, "nm017-tuning")][:, cols]
        clf, c, _ = nm017.fit(x_t, y_t, fold)
        p_same = {"nm017-tuning": nm017.same_matrix(len(fixtures["nm017-tuning"].articles), pairs_t,
                                                    nm017.out_of_fold(x_t, y_t, fold, c))}
        for n in ("nm-013",) + eval_sets:
            p_same[n] = nm017.same_matrix(len(fixtures[n].articles), data[n][0],
                                          nm017.predict(clf, full[(config.variant, n)][:, cols]))
        best = None
        for params, gate in nm017.gate_grid(vec["nm017-tuning"]["general"], base_params):
            if gate <= 0:
                continue
            scores = {n: nm017.cluster(fixtures[n], vec[n]["general"], params, p_same[n], gate) for n in tuning_sets}
            objective = (np.mean([s["f1"] for s in scores.values()]), -sum(s["falseMergePairs"] for s in scores.values()))
            if best is None or objective > best[0]:
                best = (objective, params, gate)
        _, params, gate = best
        report[f"gated, {key}"] = {n: nm017.cluster(fixtures[n], vec[n]["general"], params, p_same[n], gate)
                                   for n in tuning_sets + eval_sets} | {"params": params.label(), "gate": gate}
    return report


def evaluate(args) -> None:
    started = time.perf_counter()
    fixtures = load_all()
    if args.dev_only:
        # Development runs never read the held-out sets: their slots are filled with the dev sets.
        fixtures["nm018-holdout"], fixtures["nm017-holdout"] = fixtures["nm018-dev"], fixtures["nm017-tuning"]
    variants = ablation_variants()
    extractions = {}
    timing = {}
    for v in variants:
        t0 = time.perf_counter()
        extractions[v.name] = {n: extract(f, v) for n, f in fixtures.items()}
        timing[v.name] = round((time.perf_counter() - t0) * 1000 / sum(len(f.articles) for f in fixtures.values()), 2)
    results: dict = {"fixtures": {}, "extraction": {}, "models": {},
                     "timing": {"extractMsPerArticle": timing}, "audit": lexicon_audit(fixtures["nm018-holdout"])}
    for name, f in fixtures.items():
        _, y, hard = nm017.pairs_and_labels(f)
        results["fixtures"][name] = {"articles": len(f.articles), "pairs": len(y), "same": int(np.sum(y == 2)),
                                     "related": int(np.sum(y == 1)), "unrelated": int(np.sum(y == 0)),
                                     "hard": int(hard.sum())}
    for v in variants:
        results["extraction"][v.name] = {
            n: {"time": time_scores(fixtures[n], extractions[v.name][n]),
                "roles": role_scores(fixtures[n], extractions[v.name][n])}
            for n in ("nm018-holdout", "nm018-dev", "nm017-tuning", "nm017-holdout")}
    for model in args.models:
        if model != "hashing" and not (args.vectors_dir / f"nm018-holdout-{model}.npz").exists():
            logger.warning("No NM-018 vectors for %s in %s, skipping", model, args.vectors_dir)
            continue
        logger.info("Evaluating %s", model)
        results["models"][model] = evaluate_model(model, fixtures, extractions, variants, args.vectors_dir)
    results["timing"]["evaluateSeconds"] = round(time.perf_counter() - started, 1)
    args.output_json.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    args.output_md.write_text(to_markdown(results), encoding="utf-8")
    print(to_markdown(results))


# --- report -------------------------------------------------------------------------------------------

def _f(x: float) -> str:
    return f"{x:.2f}"


def to_markdown(results: dict) -> str:
    ex = results["extraction"]
    lines = ["# NM-018 results", "",
             "Generated by `python -m embedding_service.experiments.nm018 evaluate`. Extraction rules were developed on "
             "`dev.json` and the NM-017 tuning set; the pair classifier is fitted on the NM-017 tuning set only. "
             "`holdout.json` (NM-018) was frozen before any extractor code and is scored once.", ""]
    h = results["fixtures"]["nm018-holdout"]
    lines += [f"NM-018 held-out: {h['articles']} articles, {h['pairs']} pairs ({h['same']} same, {h['related']} related, "
              f"{h['unrelated']} unrelated, of which {h['hard']} hard look-alikes).", ""]
    lines += ["## Extraction on the NM-018 held-out set", "",
              "| Extractor | Day accuracy | Moved day P | R | F1 | References P | R | F1 | Agents P | R | F1 | Targets P | R | F1 |",
              "| --- |" + " --- |" * 13]
    for name, sets in ex.items():
        t, r = sets["nm018-holdout"]["time"], sets["nm018-holdout"]["roles"]
        m, rf, a, g = t["moved"], t["references"], r["agents"], r["targets"]
        lines.append(f"| {name} | {_f(t['dayAccuracy'])} | {_f(m['precision'])} | {_f(m['recall'])} | {_f(m['f1'])} | "
                     f"{_f(rf['precision'])} | {_f(rf['recall'])} | {_f(rf['f1'])} | {_f(a['precision'])} | {_f(a['recall'])} | "
                     f"{_f(a['f1'])} | {_f(g['precision'])} | {_f(g['recall'])} | {_f(g['f1'])} |")
    lines += ["", "## Extraction on the development sets (not independent)", "",
              "| Extractor | NM-018 dev day acc. | dev agents F1 | dev targets F1 | NM-017 tuning day acc. | agent found | target found | NM-017 held-out day acc. | agent found | target found |",
              "| --- |" + " --- |" * 9]
    for name in ("NM-017", "NM-018"):
        d, t17, h17 = ex[name]["nm018-dev"], ex[name]["nm017-tuning"], ex[name]["nm017-holdout"]
        lines.append(f"| {name} | {_f(d['time']['dayAccuracy'])} | {_f(d['roles']['agents']['f1'])} | {_f(d['roles']['targets']['f1'])} | "
                     f"{_f(t17['time']['dayAccuracy'])} | {_f(t17['roles']['agents']['found'])} | {_f(t17['roles']['targets']['found'])} | "
                     f"{_f(h17['time']['dayAccuracy'])} | {_f(h17['roles']['agents']['found'])} | {_f(h17['roles']['targets']['found'])} |")
    audit = results["audit"]
    lines += ["", f"Lexicon audit: {audit['inHandLists']} of {audit['goldActorHeads']} gold actor head words on the "
              f"NM-018 held-out set appear in the {audit['handListWords']} hand-listed words of roles.py.", ""]
    models = [m for m in MODELS if m in results["models"]]
    for held in ("nm018-holdout", "nm017-holdout"):
        title = "NM-018 held-out (independent)" if held == "nm018-holdout" else "NM-017 held-out (comparison with NM-017)"
        lines += [f"## Pairs, {title}", "",
                  "| Model | Representation | Macro F1 | Same P | R | F1 | Related P | R | F1 | Hard look-alikes called same | Δ macro F1 vs NM-017 all aspects [90% CI] |",
                  "| --- | --- |" + " --- |" * 9]
        for m in models:
            for name, entry in results["models"][m]["configs"].items():
                r = entry[held]
                b = entry["bootstrapVsNM017"][held]
                lines.append(f"| {m} | {name} | {_f(r['macroF1'])} | {_f(r['same']['precision'])} | {_f(r['same']['recall'])} | "
                             f"{_f(r['same']['f1'])} | {_f(r['related']['precision'])} | {_f(r['related']['recall'])} | "
                             f"{_f(r['related']['f1'])} | {r['hardFalseSame']} of {r['hardUnrelated']} | "
                             f"{b['meanDiff']:+.2f} [{b['ci90'][0]:+.2f}, {b['ci90'][1]:+.2f}] |")
        lines.append("")
    lines += ["## False merges, aspect-gated NM-013 hybrid", "",
              "| Model | Method | NM-018 held-out F1 | false merge pairs | merged events | NM-017 held-out F1 | false merge pairs | NM-011 F1 | false merge pairs |",
              "| --- | --- |" + " --- |" * 7]
    for m in models:
        c = results["models"][m].get("clustering") or {}
        for key, entry in c.items():
            a, b, e = entry["nm018-holdout"], entry["nm017-holdout"], entry["nm-011"]
            lines.append(f"| {m} | {key} | {_f(a['f1'])} | {a['falseMergePairs']} | {', '.join(a['mergedEvents']) or 'none'} | "
                         f"{_f(b['f1'])} | {b['falseMergePairs']} | {_f(e['f1'])} | {e['falseMergePairs']} |")
    lines += ["", "Extraction time per article and variant is in `results.json` (`timing`).", ""]
    return "\n".join(lines)


# --- embed ------------------------------------------------------------------------------------------

def texts(fixture: nm017.Fixture) -> dict[str, list[str]]:
    return nm017.texts(fixture)


def texts_hash() -> str:
    import spacy
    payload = {"spacy": spacy.__version__,
               "embedders": (ROOT / "src/embedding_service/experiments/embedders.py").read_text(encoding="utf-8"),
               "texts": {name: texts(load_new(name)) for name in NEW_FIXTURES}}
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
            for kind, batch in texts(fixture).items():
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
    p.add_argument("--output-json", type=Path, default=NM018_DIR / "results.json")
    p.add_argument("--output-md", type=Path, default=NM018_DIR / "RESULTS.md")
    p.add_argument("--dev-only", action="store_true", help="score the dev sets in place of both held-out sets")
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
