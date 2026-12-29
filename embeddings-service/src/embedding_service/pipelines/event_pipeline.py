"""Persistent event matching pipeline."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone

from embedding_service.events.event_matcher import EventMatcher, parse_timestamp
from embedding_service.events.event_store import EventStore
from embedding_service.events.candidate_index import EventCandidateIndex
from embedding_service.io.embeddings import load_embeddings_h5


logger = logging.getLogger(__name__)

# Feeds sometimes publish times in a wrong zone or year. Such a timestamp may still date
# its own article, but it must not push the lifecycle clock past the real present.
MAX_CLOCK_SKEW = timedelta(hours=1)


def stable_event_id(article_id: str) -> str:
    digest = hashlib.sha256(article_id.encode("utf-8")).hexdigest()[:20]
    return f"evt_{digest}"


def run_event_pipeline(
    *,
    input_h5: str,
    state_db: str,
    output_json: str,
    threshold: float = 0.82,
    active_window_hours: int = 336,
    now: datetime | None = None,
    archived_hours: float | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    now = now.replace(tzinfo=now.tzinfo or timezone.utc)
    wall_clock = now + MAX_CLOCK_SKEW
    vectors, article_ids, metadata = load_embeddings_h5(input_h5)
    records = []
    for vector, article_id, raw in zip(vectors, article_ids, metadata, strict=True):
        publish_time = str(raw.get("publishTime") or raw.get("crawledAt") or "")
        records.append((min(parse_timestamp(publish_time), wall_clock), article_id, vector, raw))
    records.sort(key=lambda item: (item[0], item[1]))

    matcher = EventMatcher(threshold=threshold, active_window_hours=active_window_hours)
    created = matched = skipped = comparisons = 0
    batch_time = records[-1][0] if records else now
    with EventStore(state_db) as store:
        reference_time = store.lifecycle_reference(batch_time)
        index = EventCandidateIndex(store.matchable_events(), vectors.shape[1])
        for published_at, article_id, vector, raw in records:
            if store.has_article(article_id):
                skipped += 1
                continue

            article = {
                "article_id": article_id,
                "title": str(raw.get("title") or "Untitled article"),
                "source": str(raw.get("source") or "Unknown source"),
                "url": str(raw.get("url") or ""),
                "publish_time": published_at.isoformat(),
                "excerpt": str(raw.get("excerpt") or "")[:800],
                "author": str(raw.get("author") or "")[:200],
            }
            candidates = index.shortlist(vector, published_at, active_window_hours)
            comparisons += len(candidates)
            decision = matcher.match(
                vector=vector,
                title=article["title"],
                published_at=published_at,
                candidates=candidates,
            )
            if decision.accepted and decision.event_id:
                store.attach_article(
                    event_id=decision.event_id,
                    article=article,
                    vector=vector,
                    score=decision.score,
                    signals=decision.signals(),
                    reference_time=reference_time,
                )
                matched += 1
            else:
                store.create_event(event_id=stable_event_id(article_id), article=article, vector=vector)
                created += 1

            index.update(store.matching_event(decision.event_id if decision.accepted else stable_event_id(article_id)))

        lifecycle = store.refresh_lifecycle(reference_time=reference_time)
        projection = store.export_json(output_json, engine_version="persistent-events-v2",
                                       archived_hours=archived_hours, now=now)

    result = {
        "articlesSeen": len(records),
        "events": sum(lifecycle[status] for status in ("active", "dormant", "archived")),
        "exported": len(projection["events"]),
        "created": created,
        "matched": matched,
        "skipped": skipped,
        "detailedComparisons": comparisons,
        "lifecycle": lifecycle,
        "stateDb": state_db,
        "outputJson": output_json,
    }
    logger.info("Persistent event matching completed: %s", result)
    return result
