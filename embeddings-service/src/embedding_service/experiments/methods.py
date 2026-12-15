"""Event grouping methods compared in NM-013.

Each method maps fixture articles (in publication order) and their vectors to an
assignment {article_id: event_id}, using stable_event_id(earliest article) as the event
ID so that the NM-011 scorer can check stable IDs for every method.

persistent  The production pipeline (run_event_pipeline with SQLite store), unchanged.
hdbscan     Batch HDBSCAN on cosine distance with a time gate. Noise stays singleton.
contextual  Experimental incremental matcher. Uses title and excerpt, the closest event
            member as well as the centroid, model-specific thresholds and an event-type
            conflict check. Lives here only; production defaults are untouched.
"""
from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from embedding_service.events.event_matcher import STOPWORDS, parse_timestamp, title_entities
from embedding_service.pipelines.event_pipeline import run_event_pipeline, stable_event_id

WORD_RE = re.compile(r"[a-z0-9]+")


def _times(articles: list[dict]) -> np.ndarray:
    return np.array([parse_timestamp(a["publishedAt"]).timestamp() for a in articles])


# --- persistent (production) ------------------------------------------------------------

def run_persistent(articles: list[dict], vectors: np.ndarray, threshold: float = 0.82) -> dict[str, str]:
    from embedding_service.io.embeddings import save_embeddings_h5
    from embedding_service.models import Article

    with tempfile.TemporaryDirectory() as directory:
        h5_path = str(Path(directory) / "articles.h5")
        save_embeddings_h5(h5_path, [
            Article(body="", article_id=a["id"], title=a["title"], source=a["source"],
                    metadata={"publishTime": a["publishedAt"], "excerpt": a.get("excerpt", ""),
                              "url": f"https://{a['source']}/{a['id']}"})
            for a in articles
        ], vectors)
        run_event_pipeline(input_h5=h5_path, state_db=str(Path(directory) / "events.db"),
                           output_json=str(Path(directory) / "events.json"), threshold=threshold)
        projection = json.loads((Path(directory) / "events.json").read_text(encoding="utf-8"))
    return {item["articleId"]: event["id"] for event in projection["events"] for item in event["articles"]}


# --- HDBSCAN ----------------------------------------------------------------------------

def _labels_to_assignment(articles: list[dict], labels: np.ndarray) -> dict[str, str]:
    """Clusters get the stable ID of their earliest article; noise (-1) stays singleton."""
    first: dict[int, str] = {}
    assignment = {}
    for article, label in zip(articles, labels, strict=True):  # articles are in publication order
        if label < 0:
            assignment[article["id"]] = stable_event_id(article["id"])
            continue
        first.setdefault(int(label), article["id"])
        assignment[article["id"]] = stable_event_id(first[int(label)])
    return assignment


def run_hdbscan(articles: list[dict], vectors: np.ndarray, *, min_samples: int = 1,
                epsilon: float = 0.0, method: str = "eom", window_hours: float = 336) -> dict[str, str]:
    # The hdbscan package (already a service dependency). sklearn's HDBSCAN fails in
    # epsilon search with numpy 2.x on small trees.
    from hdbscan import HDBSCAN

    unit = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    distance = np.clip(1.0 - unit @ unit.T, 0.0, 2.0).astype(np.float64)
    times = _times(articles)
    distance[np.abs(times[:, None] - times[None, :]) > window_hours * 3600] = 2.0
    np.fill_diagonal(distance, 0.0)
    labels = HDBSCAN(min_cluster_size=2, min_samples=min_samples, metric="precomputed",
                     cluster_selection_epsilon=epsilon, cluster_selection_method=method,
                     allow_single_cluster=True).fit_predict(distance)
    return _labels_to_assignment(articles, labels)


# --- contextual incremental matcher -----------------------------------------------------

# Broad families of event types. If an article and an event each name a type and the
# types are disjoint (e.g. a recall versus quarterly results), the match needs stronger
# semantic evidence. Generic news vocabulary, not words taken from the benchmark.
EVENT_TYPES = {
    "results": {"profit", "loss", "earnings", "revenue", "quarterly", "results", "forecast", "dividend", "sales"},
    "recall": {"recall", "recalls", "recalled", "defect", "fault"},
    "strike": {"strike", "strikes", "walkout", "stoppage", "unions"},
    "resign": {"resigns", "resign", "resignation", "quits", "quit", "sacked", "ousted"},
    "appoint": {"appointed", "appoints", "hired", "signs", "joins", "transfer", "signing"},
    "injury": {"injured", "injury", "injuries", "hurt", "sidelined"},
    "fire": {"fire", "blaze", "wildfire", "bushfire", "inferno", "flames"},
    "flood": {"flood", "floods", "flooding", "rain", "rainfall", "downpour", "storm", "windstorm"},
    "quake": {"earthquake", "quake", "tremor", "magnitude"},
    "election": {"election", "vote", "votes", "poll", "recount", "ballot", "referendum"},
    "protest": {"protest", "protests", "rally", "protesters", "demonstration", "march"},
    "crash": {"crash", "crashes", "derails", "derailment", "collision", "collides", "capsizes", "overturns", "plunges", "skids", "overrun"},
    "collapse": {"collapse", "collapses", "caves", "cave-in"},
    "cyber": {"cyberattack", "ransomware", "hackers", "hack", "breach", "outage", "glitch"},
    "launch": {"launch", "launched", "lifts", "rocket", "satellite"},
    "deal": {"deal", "pact", "agreement", "signed", "orders", "investment", "factory"},
    "court": {"court", "trial", "sentenced", "convicted", "charged", "lawsuit", "inquiry", "probe", "investigation"},
}


def content_tokens(text: str) -> set[str]:
    words = WORD_RE.findall(text.lower())
    return {w[:-1] if len(w) > 4 and w.endswith("s") else w for w in words if len(w) > 2 and w not in STOPWORDS}


def event_types(text: str) -> set[str]:
    words = set(WORD_RE.findall(text.lower()))
    return {name for name, vocabulary in EVENT_TYPES.items() if words & vocabulary}


@dataclass(frozen=True)
class ContextualParams:
    floor: float           # minimum cosine to consider a match at all
    accept: float          # cosine accepted without lexical corroboration
    context: float = 0.15  # overlap coefficient of title+excerpt tokens counted as corroboration
    conflict_margin: float = 0.05  # extra cosine needed when event types conflict
    followup_hours: float = 36     # after this gap, cosine alone is not enough: needs corroboration
    window_hours: float = 336

    def label(self) -> str:
        conflict = "blocks" if self.conflict_margin >= 1 else f"+{self.conflict_margin:.2f}"
        return (f"floor {self.floor:.3f}, accept {self.accept:.3f}, context {self.context:.2f}, "
                f"type conflict {conflict}, follow-up after {self.followup_hours:g} h")


@dataclass
class _Event:
    event_id: str
    vectors: list[np.ndarray]
    centroid: np.ndarray
    tokens: set[str]
    entities: set[str]
    types: set[str]
    last: float
    members: list[str] = field(default_factory=list)


def run_contextual(articles: list[dict], vectors: np.ndarray, params: ContextualParams,
                   decisions: list | None = None) -> dict[str, str]:
    unit = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    events: list[_Event] = []
    assignment = {}
    for article, vector in zip(articles, unit, strict=True):
        text = f"{article['title']} {article.get('excerpt', '')}"
        tokens, types = content_tokens(text), event_types(article["title"])
        entities = title_entities(article["title"]) | title_entities(article.get("excerpt", ""))
        when = parse_timestamp(article["publishedAt"]).timestamp()
        best, best_score, best_signals = None, -1.0, None
        for event in events:
            if abs(when - event.last) > params.window_hours * 3600:
                continue
            semantic = max(float(vector @ event.centroid), max(float(vector @ v) for v in event.vectors))
            if semantic < params.floor:
                continue
            overlap = len(tokens & event.tokens) / max(1, min(len(tokens), len(event.tokens)))
            shared_entities = len(entities & event.entities)
            conflict = bool(types and event.types and not (types & event.types))
            needed = params.accept + (params.conflict_margin if conflict else 0.0)
            corroborated = overlap >= params.context or shared_entities >= 2
            late = abs(when - event.last) > params.followup_hours * 3600
            accepted = (semantic >= needed and (corroborated or not late)) or (corroborated and not conflict)
            score = semantic + 0.1 * overlap
            if accepted and score > best_score:
                best, best_score = event, score
                best_signals = {"semantic": round(semantic, 4), "overlap": round(overlap, 4),
                                "entities": shared_entities, "conflict": conflict}
        if decisions is not None:
            decisions.append({"article": article["id"], "event": best.event_id if best else None, "signals": best_signals})
        if best is None:
            best = _Event(stable_event_id(article["id"]), [], vector.copy(), set(), set(), set(), when)
            events.append(best)
        best.vectors.append(vector)
        centroid = np.mean(best.vectors, axis=0)
        best.centroid = centroid / np.linalg.norm(centroid)
        best.tokens |= tokens
        best.entities |= entities
        best.types |= types
        best.last = max(best.last, when)
        best.members.append(article["id"])
        assignment[article["id"]] = best.event_id
    return assignment


def contextual_grid(similarities: np.ndarray) -> list[ContextualParams]:
    """Model-relative grid: floors span the upper percentiles of off-diagonal cosine."""
    off = similarities[~np.eye(len(similarities), dtype=bool)]
    floors = sorted({round(float(q), 3) for q in np.quantile(off, np.linspace(0.90, 0.995, 16))})
    grid = []
    for floor in floors:
        for gap in (0.02, 0.04, 0.07, 0.10, 0.15):
            for context in (0.10, 0.20, 0.30):
                for margin in (0.0, 0.05, 1.0):  # 1.0 means a type conflict always blocks
                    for followup in (36, 336):  # 336 switches the follow-up rule off
                        grid.append(ContextualParams(floor, round(floor + gap, 3), context, margin, followup))
    return grid


def hdbscan_grid() -> list[dict]:
    return [{"min_samples": s, "epsilon": e, "method": m, "window_hours": w}
            for s in (1, 2) for e in (0.0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35)
            for m in ("eom", "leaf") for w in (72, 336)]


def persistent_grid() -> list[dict]:
    return [{"threshold": round(t, 2)} for t in np.arange(0.70, 0.905, 0.01)]
