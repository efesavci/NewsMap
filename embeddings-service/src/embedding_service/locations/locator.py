"""Choose where an event happened from the places its recent reports mention.

Production port of the spaCy context method measured in experiments/geo (NM-014) and
benchmarks/nm-033. Tune scoring there first, then carry the frozen rules over. The everyday
place names in place_index.py and MISSED_NAMES are additions to the measured method.
"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from typing import NamedTuple

from embedding_service.locations.place_index import Place, PlaceIndex


logger = logging.getLogger(__name__)

SPACY_MODEL = "en_core_web_sm"
MAX_REPORTS = 4
EXCERPT_CHARS = 500
MAX_EVIDENCE = 3
MAX_QUOTE_CHARS = 300

MIN_SCORE = 5
MIN_MARGIN = 2
HEADLINE_WEIGHT = 2
CUE_WEIGHT = 5
CITY_WEIGHT = 1
ACTOR_PENALTY = 5
ORIGIN_PENALTY = 2
COUNTRY_SUPPORT = 2

WORD = re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*")
CUE_BEFORE = re.compile(
    r"\b(in|near|outside|across|through|off|at|around|inside|hits?|strikes?|rocks?|floods?|inundates?|devastates?)"
    r" (?:the )?$", re.I)
CUE_AFTER = re.compile(r" (?:hit by|struck by|floods|earthquake|blast|airport|residents|police|mayor)\b", re.I)
ACTOR_AFTER = re.compile(r"(?:’s|'s)? (?:says|urges|condemns|warns|accuses|calls on|denies|vows)\b", re.I)
# The model skips these, or tags only "Congo", which is a different country.
MISSED_NAMES = re.compile(r"\b(?:DRC|D\.?R\.? Congo|UAE)\b")
ORIGIN_BEFORE = ("from ", "against ", "according to ")


class Report(NamedTuple):
    article_id: str
    source: str
    text: str


class Mention(NamedTuple):
    name: str
    start: int


def select_reports(event: dict) -> list[Report]:
    """Newest report from each of up to four publishers: headline, newline, article opening."""
    selected, seen = [], set()
    for article in sorted(event["articles"], key=lambda item: item.get("publishTime") or "", reverse=True):
        if article["source"] in seen:
            continue
        seen.add(article["source"])
        text = article["title"] + "\n" + (article.get("excerpt") or "")[:EXCERPT_CHARS]
        selected.append(Report(article["articleId"], article["source"], text))
    return selected[:MAX_REPORTS]


def _capitalised_mentions(text: str) -> list[Mention]:
    words = list(WORD.finditer(text))
    mentions = []
    for i, first in enumerate(words):
        if not first.group()[0].isupper():
            continue
        for last in words[i:i + 4]:
            name = text[first.start():last.end()]
            if "\n" not in name:
                mentions.append(Mention(name, first.start()))
    return mentions


def find_mentions(texts: list[str]) -> dict[str, list[Mention]]:
    try:
        import spacy

        nlp = spacy.load(SPACY_MODEL, enable=["tok2vec", "ner"])
    except (ImportError, OSError) as error:
        # Less accurate, but keeps fetched news flowing on a host that has not been updated.
        logger.warning("spaCy model unavailable (%s); matching capitalised names instead", error)
        return {text: _capitalised_mentions(text) for text in texts}
    return {
        text: _with_missed_names(text, [Mention(entity.text, entity.start_char) for entity in doc.ents
                                        if entity.label_ in {"GPE", "LOC"}])
        for text, doc in zip(texts, nlp.pipe(texts, batch_size=32), strict=True)
    }


def _with_missed_names(text: str, found: list[Mention]) -> list[Mention]:
    names = [Mention(match.group(), match.start()) for match in MISSED_NAMES.finditer(text)]

    def covered(mention: Mention) -> bool:
        return any(mention.start < name.start + len(name.name) and name.start < mention.start + len(mention.name)
                   for name in names)

    return sorted([mention for mention in found if not covered(mention)] + names, key=lambda item: item.start)


def _score(text: str, mention: Mention, place: Place) -> int:
    end = mention.start + len(mention.name)
    before, after = text[max(0, mention.start - 45):mention.start], text[end:end + 36]
    score = 1
    if mention.start < text.index("\n"):
        score += HEADLINE_WEIGHT
    if CUE_BEFORE.search(before) or CUE_AFTER.match(after):
        score += CUE_WEIGHT
    if place.scope == "CITY":
        score += CITY_WEIGHT
    if ACTOR_AFTER.match(after):
        score -= ACTOR_PENALTY
    if before.casefold().endswith(ORIGIN_BEFORE):
        score -= ORIGIN_PENALTY
    return score


def _quote(text: str, mention: Mention) -> str:
    """The headline or sentence containing the mention, copied exactly from the report."""
    start, end = 0, len(text)
    for boundary in re.finditer(r"\n|(?<=[.!?])\s+", text):
        if boundary.end() <= mention.start:
            start = boundary.end()
        elif boundary.start() >= mention.start + len(mention.name):
            end = boundary.start()
            break
    if end - start > MAX_QUOTE_CHARS:
        start = max(start, mention.start - MAX_QUOTE_CHARS // 2)
        end = min(end, start + MAX_QUOTE_CHARS)
    return text[start:end].strip()


def locate(reports: list[Report], mentions: dict[str, list[Mention]], index: PlaceIndex) -> dict | None:
    """Return the winning place with its evidence, or None when the reports do not settle one."""
    votes: Counter[Place] = Counter()
    evidence: dict[Place, list[dict]] = defaultdict(list)
    for report in reports:
        found = mentions[report.text]
        countries = {country.country_code for country in (index.country(m.name) for m in found) if country}
        best: dict[Place, tuple[int, Mention]] = {}
        for mention in found:
            place = index.resolve(mention.name, countries)
            if place is None:
                continue
            score = _score(report.text, mention, place)
            # Repeated mentions in one report count once, and only positive evidence votes.
            if score > best.get(place, (0, mention))[0]:
                best[place] = (score, mention)
        for place, (score, mention) in best.items():
            votes[place] += score
            evidence[place].append({"articleId": report.article_id, "quote": _quote(report.text, mention)})
    if not votes:
        return None

    mentioned_countries = {place.country_code for place in votes if place.scope == "COUNTRY"}
    for place in votes:
        if place.scope == "CITY" and place.country_code in mentioned_countries:
            votes[place] += COUNTRY_SUPPORT

    winner, score = votes.most_common(1)[0]
    # A city's own country supports it rather than competing with it.
    runner_up = max((votes[place] for place in votes if place != winner and not (
        winner.scope == "CITY" and place.scope == "COUNTRY" and place.country_code == winner.country_code)), default=0)
    if score < MIN_SCORE or score - runner_up < MIN_MARGIN:
        return None
    return {"place": winner, "evidence": evidence[winner][:MAX_EVIDENCE]}


def locate_events(events: list[dict], index: PlaceIndex) -> int:
    """Write location fields onto each event and return how many were placed."""
    groups = [select_reports(event) for event in events]
    texts = list(dict.fromkeys(report.text for group in groups for report in group))
    mentions = find_mentions(texts) if texts else {}
    placed = 0
    for event, reports in zip(events, groups, strict=True):
        result = locate(reports, mentions, index)
        # These are heuristic points, so no confidence percentage is reported.
        event["locationConfidence"] = None
        if result is None:
            event.update(lat=0.0, lon=0.0, location="Global / Unresolved", locationMethod="unresolved")
            continue
        place = result["place"]
        event.update(lat=place.lat, lon=place.lon, location=place.name, locationScope=place.scope,
                     locationMethod="geonames", locationEvidence=result["evidence"])
        placed += 1
    return placed
