"""Hybrid event clustering that keeps persistent event identities (NM-013 follow-up).

Replays articles in half-hour slots, as the worker runs.

1. Attach: each article goes through the production EventMatcher, unchanged, against
   in-memory events that mirror the SQLite store (centroid, title tokens, entities).
   With guard_attach, an attach that fails the consistency checks below starts a new
   event instead.
2. Propose: after each slot, candidate merges between active events come from either
   cosine pairs (closest members) or HDBSCAN over the active window's articles.
3. Check: a merge is accepted only if every check passes on the merged event:
   - time: the merged event spans at most max_span_hours (first to last article);
   - place: if both events name countries, the sets must overlap;
   - event type: if both events' first headlines name an event type, the types must overlap;
   - entity: below strong_cosine, the events must share a non-country entity or enough
     title and excerpt words.
4. Identity: the event whose first article is earliest keeps its ID. The absorbed ID is
   recorded as an alias, so links and follows can be redirected rather than broken.

Nothing here is used by the production worker.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from embedding_service.events.event_matcher import (
    EventMatcher, normalize, parse_timestamp, title_entities, title_tokens,
)
from embedding_service.experiments.methods import content_tokens, event_types
from embedding_service.experiments.places import countries
from embedding_service.pipelines.event_pipeline import stable_event_id

SLOT_SECONDS = 30 * 60


@dataclass(frozen=True)
class HybridParams:
    merge_floor: float                 # closest-member cosine that makes two events a merge candidate
    strong_cosine: float = 1.01        # at or above this, no shared entity or words are needed
    proposer: str = "pairs"            # "pairs", "hdbscan" or "none" (attach step only)
    max_span_hours: float = 72
    context: float = 0.2               # overlap coefficient of title+excerpt words that counts as corroboration
    guard_attach: bool = True          # apply the checks to the production matcher's attaches too
    attach_threshold: float = 0.82     # production matcher threshold, unchanged by default
    window_hours: float = 336

    def label(self) -> str:
        strong = "off" if self.strong_cosine > 1 else f"{self.strong_cosine:.3f}"
        return (f"{self.proposer} proposals at {self.merge_floor:.3f}, strong {strong}, span {self.max_span_hours:g} h, "
                f"context {self.context:.2f}, guard attach {'on' if self.guard_attach else 'off'}")


@dataclass
class _Event:
    event_id: str
    members: list[int]
    centroid: np.ndarray
    title_tokens: set[str]
    entities: set[str]            # production: entities from titles
    context_entities: set[str]    # titles and excerpts, minus country names
    words: set[str]
    countries: set[str]
    anchor_types: set[str]        # event types named in the first headline
    first: float
    last: float
    aliases: list[str] = field(default_factory=list)


class HybridClusterer:
    def __init__(self, articles: list[dict], vectors: np.ndarray, params: HybridParams) -> None:
        self.articles, self.params = articles, params
        self.unit = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
        self.times = np.array([parse_timestamp(a["publishedAt"]).timestamp() for a in articles])
        self.matcher = EventMatcher(threshold=params.attach_threshold, active_window_hours=int(params.window_hours))
        self.events: dict[str, _Event] = {}
        self.owner: dict[int, str] = {}
        self.log: list[dict] = []
        self.features = [self._features(a) for a in articles]

    @staticmethod
    def _features(article: dict) -> dict:
        text = f"{article['title']}\n{article.get('excerpt', '')}"
        places = countries(text)
        entities = (title_entities(article["title"]) | title_entities(article.get("excerpt", "")))
        place_words = {p.lower() for p in places}
        return {"words": content_tokens(text), "countries": places, "types": event_types(article["title"]),
                "entities": {e for e in entities if e not in place_words and len(e) > 2}}

    # --- checks ---------------------------------------------------------------------------

    def check(self, a: _Event, b: _Event, cosine: float) -> str | None:
        """Returns the name of the failed check, or None if the merge is consistent."""
        p = self.params
        if max(a.last, b.last) - min(a.first, b.first) > p.max_span_hours * 3600:
            return "time"
        if a.countries and b.countries and not (a.countries & b.countries):
            return "place"
        if a.anchor_types and b.anchor_types and not (a.anchor_types & b.anchor_types):
            return "event-type"
        if cosine < p.strong_cosine:
            overlap = len(a.words & b.words) / max(1, min(len(a.words), len(b.words)))
            if not (a.context_entities & b.context_entities) and overlap < p.context:
                return "entity"
        return None

    def _singleton(self, index: int) -> _Event:
        article, f = self.articles[index], self.features[index]
        return _Event(stable_event_id(article["id"]), [index], self.unit[index].copy(),
                      title_tokens(article["title"]), title_entities(article["title"]), set(f["entities"]),
                      set(f["words"]), set(f["countries"]), set(f["types"]), self.times[index], self.times[index])

    def _absorb(self, keep: _Event, other: _Event) -> None:
        # Centroid as the store computes it, one normalised vector at a time.
        for index in other.members:
            count = len(keep.members)
            keep.centroid = normalize((keep.centroid * count + self.unit[index]) / (count + 1))
            keep.members.append(index)
            self.owner[index] = keep.event_id
        for name in ("title_tokens", "entities", "context_entities", "words", "countries"):
            getattr(keep, name).update(getattr(other, name))
        keep.first, keep.last = min(keep.first, other.first), max(keep.last, other.last)
        keep.aliases += [other.event_id, *other.aliases]

    # --- replay ---------------------------------------------------------------------------

    def _attach(self, index: int) -> None:
        article = self.articles[index]
        when = self.times[index]
        vector = self.unit[index]
        candidates = [
            {"event_id": e.event_id, "centroid": e.centroid, "title_tokens": list(e.title_tokens),
             "entities": list(e.entities), "last_published_at": _iso(e.last)}
            for e in self.events.values()
            if abs(when - e.last) <= self.params.window_hours * 3600 and float(vector @ e.centroid) >= 0.78 - 1e-6
        ]
        decision = self.matcher.match(vector=vector, title=article["title"],
                                      published_at=parse_timestamp(article["publishedAt"]), candidates=candidates)
        new = self._singleton(index)
        self.owner[index] = new.event_id
        if decision.accepted and decision.event_id:
            target = self.events[decision.event_id]
            failed = self.check(target, new, decision.semantic_similarity) if self.params.guard_attach else None
            if failed is None:
                self._absorb(target, new)
                return
            self.log.append({"kind": "attach-blocked", "check": failed, "article": article["id"]})
        self.events[new.event_id] = new

    def _closest(self, a: _Event, b: _Event) -> float:
        return float(np.max(self.unit[a.members] @ self.unit[b.members].T))

    def _propose(self, now: float) -> None:
        p = self.params
        active = [e for e in self.events.values() if now - e.last <= p.window_hours * 3600]
        if p.proposer == "pairs":
            pairs = []
            for i, a in enumerate(active):
                for b in active[i + 1:]:
                    cosine = self._closest(a, b)
                    if cosine >= p.merge_floor:
                        pairs.append((cosine, a.event_id, b.event_id))
        elif p.proposer == "hdbscan":
            pairs = self._hdbscan_pairs(active)
        else:
            return
        for cosine, left, right in sorted(pairs, reverse=True):
            a, b = self.events.get(left), self.events.get(right)
            if a is None or b is None:  # already absorbed in this slot
                continue
            failed = self.check(a, b, cosine)
            if failed:
                self.log.append({"kind": "merge-blocked", "check": failed, "events": [left, right]})
                continue
            keep, other = sorted((a, b), key=lambda e: (e.first, e.event_id))
            self._absorb(keep, other)
            del self.events[other.event_id]
            self.log.append({"kind": "merge", "cosine": round(cosine, 4), "kept": keep.event_id, "absorbed": other.event_id})

    def _hdbscan_pairs(self, active: list[_Event]) -> list[tuple[float, str, str]]:
        from hdbscan import HDBSCAN

        indices = [i for e in active for i in e.members]
        if len(indices) < 3:
            return []
        unit = self.unit[indices]
        distance = np.clip(1.0 - unit @ unit.T, 0.0, 2.0).astype(np.float64)
        np.fill_diagonal(distance, 0.0)
        labels = HDBSCAN(min_cluster_size=2, min_samples=1, metric="precomputed",
                         cluster_selection_method="leaf", allow_single_cluster=True).fit_predict(distance)
        pairs = set()
        for label in set(labels) - {-1}:
            owners = sorted({self.owner[indices[k]] for k in np.flatnonzero(labels == label)})
            for i, left in enumerate(owners):
                for right in owners[i + 1:]:
                    cosine = self._closest(self.events[left], self.events[right])
                    if cosine >= self.params.merge_floor:
                        pairs.add((cosine, left, right))
        return list(pairs)

    def run(self) -> dict[str, str]:
        order = np.argsort(self.times, kind="stable")
        slot_end = None
        for index in order:
            when = self.times[index]
            if slot_end is not None and when >= slot_end:
                self._propose(slot_end)
            slot_end = (when // SLOT_SECONDS + 1) * SLOT_SECONDS
            self._attach(int(index))
        if slot_end is not None:
            self._propose(slot_end)
        return {self.articles[i]["id"]: self.owner[i] for i in range(len(self.articles))}

    def spans_hours(self) -> list[float]:
        return [(e.last - e.first) / 3600 for e in self.events.values()]


def _iso(timestamp: float) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def run_hybrid(articles: list[dict], vectors: np.ndarray, params: HybridParams) -> dict[str, str]:
    return HybridClusterer(articles, vectors, params).run()


def hybrid_grid(similarities: np.ndarray) -> list[HybridParams]:
    off = similarities[~np.eye(len(similarities), dtype=bool)]
    floors = sorted({round(float(q), 3) for q in np.quantile(off, np.linspace(0.95, 0.998, 10))})
    grid = [HybridParams(merge_floor=1.01, proposer="none", guard_attach=guard) for guard in (False, True)]
    for proposer in ("pairs", "hdbscan"):
        for floor in floors:
            for strong_gap in (0.04, 0.08, None):
                for span in (48, 72):
                    for context in (0.2, 0.35):
                        strong = 1.01 if strong_gap is None else round(floor + strong_gap, 3)
                        grid.append(HybridParams(floor, strong, proposer, span, context))
    return grid
