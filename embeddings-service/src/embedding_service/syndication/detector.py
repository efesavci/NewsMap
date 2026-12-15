"""Offline signals for telling syndicated copies from independent reports.

Everything here is plain text processing: no model, network or production wiring.
Two articles "share an origin" when one republishes, trims, updates or credits the
other. Articles of one event that do not share an origin are independent reports.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import combinations

from embedding_service.events.event_matcher import STOPWORDS, title_tokens

WORD_RE = re.compile(r"[^\W_]+")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[^\W\d_\"]|\")")
TOKEN_RE = re.compile(r"[^\W\d_][\w'’]*")
# A dateline credit opens the text: "ROTTERDAM, Netherlands (Meridian Press) — ...".
# The place before the credit must be in capitals, so "Acme Corp (ACME) - ..." is not a dateline.
DATELINE_CREDIT_RE = re.compile(r"^([^()\n,]{2,40})(?:,[^()\n]{0,40})?\s*\(([^()\d]+?)\)\s*(?:—|–|--|-)\s*")


def _dateline(text: str) -> re.Match | None:
    match = DATELINE_CREDIT_RE.match(text)
    return match if match and match.group(1).strip().isupper() else None
ABBREVIATIONS = {"mr.", "mrs.", "ms.", "dr.", "gov.", "sen.", "rep.", "gen.", "st.", "jr.", "inc.", "co.", "no.", "vs."}
CALENDAR = {
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december",
}
SHINGLE = 5


def words(text: str) -> list[str]:
    return WORD_RE.findall(text.lower())


def shingles(text: str, size: int = SHINGLE) -> set[tuple[str, ...]]:
    tokens = words(text)
    return {tuple(tokens[i:i + size]) for i in range(max(0, len(tokens) - size + 1))}


def containment(left: set, right: set) -> float:
    """Share of the shorter text that also appears in the longer one. Robust to trims."""
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


def first_sentence(text: str) -> str:
    sentence = ""
    for piece in SENTENCE_RE.split(text.strip()):
        sentence = f"{sentence} {piece}".strip()
        last = sentence.rsplit(" ", 1)[-1].lower()
        # Keep going past "Gov." or "U.S." rather than cutting the lede at an abbreviation.
        if last not in ABBREVIATIONS and not re.fullmatch(r"(?:\w\.)+", last):
            break
    return sentence


def strip_dateline(text: str) -> str:
    match = _dateline(text)
    return text[match.end():] if match else text


def lede_names(text: str) -> set[str]:
    """Runs of capitalized words in the first sentence after the dateline.

    A run that opens the sentence is ignored ("Thousands of workers", "Shipping firms"),
    unless it is possessive ("Poland's central bank"), which marks a name.
    """
    sentence = first_sentence(strip_dateline(text))
    names, run, starts_sentence = set(), [], False

    def flush() -> None:
        if run and (not starts_sentence or run[-1].endswith(("'s", "’s"))):
            name = " ".join(run).lower().removesuffix("'s").removesuffix("’s")
            if name not in CALENDAR and name not in STOPWORDS:
                names.add(name)

    for index, match in enumerate(TOKEN_RE.finditer(sentence)):
        token = match.group(0)
        if token[0].isupper():
            if not run:
                starts_sentence = index == 0
            run.append(token)
            continue
        flush()
        run = []
    flush()
    return names


def jaccard(left: set, right: set) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


@dataclass(frozen=True)
class Doc:
    id: str
    source: str
    outlet: str
    title: str
    body: str
    event: str | None = None

    @property
    def credit(self) -> str:
        """Who wrote the text: a dateline credit such as "(Meridian Press) —", else the outlet."""
        match = _dateline(self.body)
        return match.group(2).strip() if match else self.outlet


@dataclass(frozen=True)
class PairSignals:
    headline: float
    containment: float
    lede_shared: bool
    lede_conflict: bool
    credits: bool
    same_event: bool


def pair_signals(left: Doc, right: Doc) -> PairSignals:
    left_shingles, right_shingles = shingles(left.body), shingles(right.body)
    lede_shared = bool(shingles(first_sentence(left.body)) & right_shingles) or bool(
        shingles(first_sentence(right.body)) & left_shingles
    )
    left_names, right_names = lede_names(left.body), lede_names(right.body)
    return PairSignals(
        headline=jaccard(title_tokens(left.title), title_tokens(right.title)),
        containment=containment(left_shingles, right_shingles),
        lede_shared=lede_shared,
        lede_conflict=bool(left_names and right_names and not left_names & right_names),
        credits=_credits(left, right) or _credits(right, left),
        same_event=left.event is not None and left.event == right.event,
    )


def _credits(writer: Doc, original: Doc) -> bool:
    """`writer` names `original`'s author as its source and is not that author."""
    return original.credit != writer.credit and original.credit in writer.body


# Each method answers: do these two articles share an origin?
HEADLINE_MIN = 0.5
CONTAINMENT_MIN = 0.3


def same_origin_headline(signals: PairSignals) -> bool:
    return signals.headline >= HEADLINE_MIN


def same_origin_shingles(signals: PairSignals) -> bool:
    return signals.containment >= CONTAINMENT_MIN


def same_origin_guarded(signals: PairSignals) -> bool:
    """Shingles, but the overlap must include a lede and the ledes must not name different places or people."""
    return same_origin_shingles(signals) and signals.lede_shared and not signals.lede_conflict


def same_origin_guarded_credit(signals: PairSignals) -> bool:
    """Guarded shingles, plus rewrites that name the other article's author as their source.

    Credits are only trusted inside one event, which the event matcher decides upstream.
    Text overlap alone is too weak for short rewrites, and a wire name appears in many
    unrelated stories."""
    return same_origin_guarded(signals) or (signals.credits and signals.same_event)


METHODS = {
    "headline": same_origin_headline,
    "shingles": same_origin_shingles,
    "guarded": same_origin_guarded,
    "guarded+credit": same_origin_guarded_credit,
}


def origin_groups(docs: list[Doc], decide) -> dict[str, str]:
    """Union articles whose pair is judged same-origin. Returns article id -> group root id."""
    parent = {doc.id: doc.id for doc in docs}

    def find(item: str) -> str:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    for left, right in combinations(docs, 2):
        if decide(pair_signals(left, right)):
            parent[find(right.id)] = find(left.id)
    return {doc.id: find(doc.id) for doc in docs}
