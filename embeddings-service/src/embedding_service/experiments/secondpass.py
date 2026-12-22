"""NM-020 experimental second pass over candidates the production matcher rejects.

The first pass is the production EventMatcher, unchanged. When it rejects every event for an
article, the second pass looks again at active events whose nearest article (or centroid) has
Jina cosine at or above the production floor of 0.78, and asks four questions of the article
and that event:

  rerank         do small cross-encoders, reading both texts together, call them the same story?
                 Headlines, leads and headline plus lead are scored apart, in both orders
  evidence       do actors, targets, action, occurrence time, country, places and quantities
                 agree? These are the NM-017 to NM-019 extractors, unchanged
  probability    a logistic regression over both, fitted on tuning sets only
  contradiction  explicit vetoes a high score cannot override: firmly stated days that differ,
                 countries that are both named and disjoint, a different magnitude

Nothing here is used by the production worker.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from embedding_service.events.event_matcher import (EventMatcher, jaccard, normalize, parse_timestamp, title_entities,
                                                     title_tokens)
from embedding_service.pipelines.event_pipeline import stable_event_id

FLOOR = 0.78            # the production candidate floor
WINDOW_HOURS = 336


@dataclass(frozen=True)
class CrossEncoder:
    key: str
    hf_name: str
    outputs: tuple[str, ...]        # names of the columns taken from the logits


CROSS_ENCODERS = {
    "msmarco": CrossEncoder("msmarco", "cross-encoder/ms-marco-MiniLM-L6-v2", ("relevance",)),
    "stsb": CrossEncoder("stsb", "cross-encoder/stsb-distilroberta-base", ("similarity",)),
    "nli": CrossEncoder("nli", "cross-encoder/nli-MiniLM2-L6-H768", ("contradiction", "entailment")),
}
PARTS = ("title", "lead", "full")


def part_text(article: dict, part: str) -> str:
    title, lead = article["title"], article.get("excerpt", "")
    if part == "title" or not lead:
        return title                 # an article without a lead falls back to its headline
    return lead if part == "lead" else f"{title}. {lead}"


def rerank_columns() -> list[str]:
    return [f"{m.key}_{part}_{out}" for m in CROSS_ENCODERS.values() for part in PARTS for out in m.outputs]


def matcher_signals(a: dict, b: dict, cosine: float) -> dict:
    """The production score for one article against an event that holds only the other."""
    lexical = jaccard(title_tokens(a["title"]), title_tokens(b["title"]))
    entities = jaccard(title_entities(a["title"]), title_entities(b["title"]))
    hours = abs((parse_timestamp(a["publishedAt"]) - parse_timestamp(b["publishedAt"])).total_seconds()) / 3600
    event = {"event_id": "b", "centroid": np.array([1.0, 0.0]), "title_tokens": title_tokens(b["title"]),
             "entities": title_entities(b["title"]), "last_published_at": b["publishedAt"]}
    vector = np.array([cosine, np.sqrt(max(0.0, 1 - cosine ** 2))])
    decision = EventMatcher().match(vector=vector, title=a["title"], published_at=parse_timestamp(a["publishedAt"]),
                                    candidates=[event])
    return {"lex_title": lexical, "ent_title": entities, "hours": hours, "score": decision.score,
            "first_pass": float(decision.accepted)}


# --- contradictions -------------------------------------------------------------------------------

VETOES = ("day", "country", "magnitude")


def contradictions(table: dict, magnitudes: list[tuple[set, set]]) -> dict[str, np.ndarray]:
    """One boolean column per explicit contradiction. Tolls are left out: they change between
    reports of one event. Cities are left out: outlets name the town or the region."""
    return {
        "day": table["t_firm_conflict"] > 0,
        "country": table["country_match"] < 0,
        "magnitude": np.array([bool(a and b and min(abs(x - y) for x in a for y in b) > 0.5) for a, b in magnitudes]),
    }


# --- replay ---------------------------------------------------------------------------------------

@dataclass
class _Event:
    event_id: str
    members: list[int]
    centroid: np.ndarray
    title_tokens: set[str]
    entities: set[str]
    last: str


class SecondPassReplay:
    """Replays articles in publication order like the production pipeline (attach to the best
    accepted event, else start one), with an optional second pass on rejection.

    `p_same` and `veto` are article-by-article matrices. `mode` picks the comparison with an event:
      nearest   the member closest in cosine decides
      best      the member with the highest probability decides
      mean      the mean probability over all members
      centroid  events qualify by centroid cosine, as in production, then the mean decides
    """

    def __init__(self, articles: list[dict], vectors: np.ndarray, p_same: np.ndarray | None = None,
                 threshold: float = 1.01, veto: np.ndarray | None = None, mode: str = "nearest",
                 floor: float = FLOOR) -> None:
        self.articles, self.p_same, self.threshold, self.mode, self.floor = articles, p_same, threshold, mode, floor
        self.unit = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
        self.veto = veto if veto is not None else np.zeros((len(articles), len(articles)), dtype=bool)
        self.matcher = EventMatcher()
        self.events: dict[str, _Event] = {}
        self.second: list[dict] = []           # second-pass attaches
        self.comparisons = 0                   # article pairs the cross-encoder would have to read

    def _active(self, index: int) -> list[_Event]:
        now = parse_timestamp(self.articles[index]["publishedAt"])
        return [e for e in self.events.values()
                if abs((now - parse_timestamp(e.last)).total_seconds()) <= WINDOW_HOURS * 3600]

    def _second_pass(self, index: int, active: list[_Event]) -> _Event | None:
        best, best_p = None, -1.0
        for event in active:
            cosines = self.unit[event.members] @ self.unit[index]
            qualifying = float(self.unit[index] @ event.centroid) if self.mode == "centroid" else float(cosines.max())
            if qualifying < self.floor:
                continue
            probabilities = self.p_same[index, event.members]
            if self.mode in {"nearest", "best"}:
                k = int(np.argmax(cosines if self.mode == "nearest" else probabilities))
                p, vetoed = float(probabilities[k]), bool(self.veto[index, event.members[k]])
                self.comparisons += 1 if self.mode == "nearest" else len(event.members)
            else:
                p, vetoed = float(probabilities.mean()), bool(self.veto[index, event.members].any())
                self.comparisons += len(event.members)
            if not vetoed and p >= self.threshold and p > best_p:
                best, best_p = event, p
        if best is not None:
            self.second.append({"article": self.articles[index]["id"], "event": best.event_id, "p": round(best_p, 4)})
        return best

    def run(self) -> dict[str, str]:
        order = sorted(range(len(self.articles)),
                       key=lambda i: (parse_timestamp(self.articles[i]["publishedAt"]), self.articles[i]["id"]))
        assignment = {}
        for i in order:
            article, vector = self.articles[i], self.unit[i]
            active = self._active(i)
            candidates = [{"event_id": e.event_id, "centroid": e.centroid, "title_tokens": e.title_tokens,
                           "entities": e.entities, "last_published_at": e.last} for e in active
                          if float(vector @ e.centroid) >= FLOOR - 1e-6]
            decision = self.matcher.match(vector=vector, title=article["title"],
                                          published_at=parse_timestamp(article["publishedAt"]), candidates=candidates)
            event = self.events[decision.event_id] if decision.accepted else None
            if event is None and self.p_same is not None:
                event = self._second_pass(i, active)
            if event is None:
                event = _Event(stable_event_id(article["id"]), [i], normalize(vector), title_tokens(article["title"]),
                               title_entities(article["title"]), article["publishedAt"])
                self.events[event.event_id] = event
            else:
                n = len(event.members)
                event.centroid = normalize((event.centroid * n + vector) / (n + 1))
                event.members.append(i)
                event.title_tokens = event.title_tokens | title_tokens(article["title"])
                event.entities = event.entities | title_entities(article["title"])
                event.last = max(event.last, article["publishedAt"], key=parse_timestamp)
            assignment[article["id"]] = event.event_id
        return assignment
