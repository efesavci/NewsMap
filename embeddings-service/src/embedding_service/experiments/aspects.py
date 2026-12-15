"""Aspect extraction for NM-017 multi-aspect event representations. CPU only.

Splits a news article into the parts that decide whether two reports describe the same
event, and keeps each part separately so its contribution can be measured:

  action      what happened: broad event families from a generic news vocabulary, plus an
              "action text" (the headline's main verb and its non-name arguments) that the
              embedding model encodes on its own
  actors      who did it and to whom, from spaCy's dependency parse of the headline:
              subjects are agents, objects are targets, "by X" is an agent, a passive
              subject is a target, and "lose to X" or "fall to X" flips the roles
  location    countries (experiments/places.py, from resources/world.json) and other
              place names that spaCy tags GPE, LOC or FAC
  time        estimated occurrence day: "on Tuesday" or an explicit date moves it away
              from the publication day; "Tuesday's crash" is kept only as a reference day,
              because it may point at this event or at an earlier one
  quantities  numbers with their unit word ("21 killed", "magnitude 5.4", "$6 billion")
  entities    other named entities, minus countries

spaCy's small English model (en_core_web_sm, the same pin as experiments/geo) does the
tagging; it runs on CPU in a few milliseconds per headline. Nothing here is used by the
production worker.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import lru_cache

from embedding_service.events.event_matcher import STOPWORDS, parse_timestamp
from embedding_service.experiments.methods import content_tokens
from embedding_service.experiments.places import countries, lexicon

EPOCH = date(1970, 1, 1)

# Broad event families, in the spirit of the ACE and CAMEO event categories. An article can
# name several. "strike" is resolved separately (labour or military).
ACTION_FAMILIES: dict[str, set[str]] = {
    "accident": {"crash", "derail", "derailment", "collide", "collision", "capsize", "overturn", "plunge", "wreck",
                 "ram", "sink", "accident", "go down"},
    "collapse": {"collapse", "rockfall", "cave-in", "trap"},
    "attack": {"attack", "drone", "missile", "bombing", "bomb", "shell", "shelling", "airstrike", "raid", "ambush",
               "explosion", "cannon", "gunfire", "shoot"},
    "abduction": {"kidnap", "abduct", "hostage", "abduction"},
    "release": {"free", "release", "hand over"},
    "seizure": {"seize", "board", "detain", "impound", "capture"},
    "disaster": {"earthquake", "quake", "tremor", "aftershock", "magnitude", "flood", "flooding", "typhoon",
                 "hurricane", "cyclone", "storm", "landslide", "wildfire", "blaze", "fire", "eruption", "erupt",
                 "volcano", "drought", "rainfall"},
    "sport": {"beat", "thrash", "edge", "defeat", "win", "lose", "draw", "final", "match", "qualifier", "cup",
              "trophy", "champion", "wicket", "goal", "leg", "title", "tournament"},
    "legal": {"sue", "countersue", "lawsuit", "suit", "charge", "indict", "court", "trial", "sentence", "convict",
              "antitrust", "patent", "prosecutor", "accuse"},
    "inquiry": {"inquiry", "investigation", "probe", "report", "blame", "cause", "suspend", "ground", "audit"},
    "politics": {"resign", "resignation", "quit", "appoint", "reappoint", "no-confidence", "election", "runoff",
                 "vote", "elect", "concede", "budget", "minister", "summon", "ambassador", "parliament"},
    "protest": {"protest", "protester", "demonstrator", "march", "rally", "tear gas", "clash", "riot"},
    "labour": {"walkout", "walk out", "union", "wage", "salary", "pay", "staffing", "pension"},
    "economy": {"profit", "earnings", "forecast", "revenue", "share", "stock", "rate", "basis point", "currency",
                "inflation", "banknote", "rally", "slide", "record low", "spending", "borrowing", "investor"},
    "business": {"recall", "bid", "offer", "takeover", "buy", "acquire", "acquisition", "deal", "purchase",
                 "merger", "reject"},
    "cyber": {"ransomware", "cyberattack", "hacker", "hack", "breach", "outage"},
    "opening": {"open", "inaugurate", "unveil", "relaunch", "launch", "link", "test"},
}
MILITARY = {"drone", "missile", "air", "military", "army", "jet", "rocket", "artillery", "force", "navy"}
REVERSING_VERBS = {"lose", "fall", "crash"}           # "X lose to Y", "X fall to Y", "X crash to defeat against Y"
REVERSING_PREPS = {"to", "against", "by"}
PLACE_LABELS = {"GPE", "LOC", "FAC"}
NAME_LABELS = {"PERSON", "ORG", "NORP", "GPE", "LOC", "FAC", "PRODUCT", "EVENT", "WORK_OF_ART", "LAW"}
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july",
                                          "august", "september", "october", "november", "december"])}
WORD_NUMBERS = {w: i for i, w in enumerate(["zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
                                            "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
                                            "sixteen", "seventeen", "eighteen", "nineteen", "twenty"])}
WORD_NUMBERS.update({"thirty": 30, "forty": 40, "fifty": 50, "hundred": 100, "dozens": 24, "hundreds": 200})
NUMBER_RE = re.compile(
    r"(?P<cur>[$€£])?(?P<num>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?P<pct>%)?(?:-(?P<num2>\d+)\b)?"
    r"(?:\s*(?P<scale>billion|million|bn|km|mm|hectares|basis points)\b)?")
SCALE = {"billion": 1e9, "bn": 1e9, "million": 1e6}


@dataclass
class Aspects:
    actions: set[str]
    action_text: str
    agents: set[str]
    targets: set[str]
    actor_text: str
    countries: set[str]
    places: set[str]
    day: int                      # estimated occurrence day (days since 1970-01-01)
    reference_days: set[int]      # days mentioned possessively ("Monday's crash")
    published: float              # publication time (epoch seconds)
    quantities: dict[str, set[float]]
    entities: set[str]
    words: set[str] = field(default_factory=set)


@lru_cache(maxsize=1)
def nlp():
    import spacy
    return spacy.load("en_core_web_sm")


@lru_cache(maxsize=4096)
def parse(text: str):
    return nlp()(text)


@lru_cache(maxsize=1)
def country_words() -> frozenset[str]:
    return frozenset(name.lower() for name in lexicon())


def _norm(span: str) -> str:
    span = re.sub(r"['’]s$", "", span.strip(" ,.:;'\""))
    return re.sub(r"^the\s+", "", span.lower())


def _names(doc) -> list:
    return [e for e in doc.ents if e.label_ in NAME_LABELS]


def extract_actions(doc) -> set[str]:
    lemmas = {t.lemma_.lower() for t in doc} | {t.text.lower() for t in doc}
    text = doc.text.lower() + " | " + " ".join(t.lemma_.lower() for t in doc)
    found = set()
    for family, vocabulary in ACTION_FAMILIES.items():
        if any((" " in term and term in text) or term in lemmas for term in vocabulary):
            found.add(family)
    if "strike" in lemmas:
        found.add("attack" if lemmas & MILITARY else "labour")
    return found


def action_text(doc) -> str:
    """The headline's predicate without names and numbers: what happened, not who or where."""
    name_tokens = {t.i for e in _names(doc) for t in e}
    keep = [t.lemma_.lower() for t in doc
            if t.i not in name_tokens and t.pos_ in {"VERB", "NOUN", "ADJ", "ADP", "ADV", "PROPN"}
            and not t.like_num and t.text.lower() not in country_words() and t.lemma_.lower() not in STOPWORDS
            and t.pos_ != "ADP"]
    return " ".join(keep) or doc.text.lower()


def canonical(name: str) -> str:
    """Country names and adjectives ("Iranian") map to the country, so actors compare."""
    names = lexicon()
    for candidate in (name, name.title()):
        if candidate in names:
            return names[candidate].lower()
    return name


def _span_of(token, spans) -> str | None:
    for span in spans:
        if span.start <= token.i < span.end:
            return canonical(_norm(span.text))
    return None


def _actor_spans(doc) -> list:
    """Named spans that can act: people, organisations, groups and countries. A city or region
    in subject position ("Baidoa helicopter crash") is a place, not an actor."""
    country = country_words()
    spans = []
    for e in _names(doc):
        if any(t.like_num for t in e) or e.label_ in {"LOC", "FAC"}:
            continue
        if e.label_ == "GPE" and _norm(e.text) not in country:
            continue
        spans.append(e)
    return spans


def roles(doc) -> tuple[set[str], set[str]]:
    """Agents and targets of the headline's main predicate, from the dependency parse."""
    names = _actor_spans(doc)
    if not names:
        return set(), set()
    root = next((t for t in doc if t.dep_ == "ROOT"), None)
    agents, targets = set(), set()
    place_preps = {"in", "near", "at", "off", "outside", "across", "over", "from", "into", "on"}
    for token in doc:
        name = _span_of(token, names)
        if name is None:
            continue
        ancestors = list(token.ancestors)
        dep = token.dep_
        # climb compounds and appositions to the governing relation
        head = token
        while head.dep_ in {"compound", "amod", "nmod", "poss", "appos", "conj", "flat"} and head.head is not head:
            if head.dep_ == "poss":
                break
            head = head.head
        dep = head.dep_
        if dep in {"nsubj", "csubj"} and head.head == root:
            agents.add(name)
        elif dep == "nsubjpass" or (dep in {"dobj", "attr", "oprd"} and head.head in (root, *root.children)):
            targets.add(name)
        elif dep == "pobj" and head.head.dep_ == "agent":
            agents.add(name)
        elif dep == "pobj" and head.head.text.lower() not in place_preps:
            targets.add(name)
        elif dep == "poss":
            targets.add(name)
        elif token.i < (root.i if root is not None else 0) and dep not in {"pobj"}:
            agents.add(name)
        elif dep not in {"pobj"} and ancestors:
            targets.add(name)
    if root is not None and root.lemma_.lower() in REVERSING_VERBS and any(
            t.text.lower() in REVERSING_PREPS for t in root.subtree):
        agents, targets = targets, agents
    if not agents and not targets:
        agents = {canonical(_norm(e.text)) for e in names}
    return agents, targets - agents


def places(doc) -> set[str]:
    return {_norm(e.text) for e in doc.ents if e.label_ in PLACE_LABELS} - set(country_words())


def occurrence(text: str, published: datetime) -> tuple[int, set[int]]:
    """Estimated occurrence day and possessive reference days, in days since 1970-01-01."""
    pub_day = (published.date() - EPOCH).days
    lower = text.lower()
    day, references = pub_day, set()

    def back_to(weekday: int) -> int:
        return pub_day - ((published.weekday() - weekday) % 7)

    for match in re.finditer(r"\b(on\s+)?(" + "|".join(WEEKDAYS) + r")(['’]s)?\b", lower):
        target = back_to(WEEKDAYS.index(match.group(2)))
        if match.group(3):
            references.add(target)
        elif match.group(1):
            day = target
    if re.search(r"\byesterday['’]s\b", lower):
        references.add(pub_day - 1)
    elif re.search(r"\byesterday\b", lower):
        day = pub_day - 1
    if re.search(r"\blast week['’]s\b", lower):
        references.add(pub_day - 7)
    pattern = r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\b|\b(\d{1,2})\s+(" + "|".join(MONTHS) + r")\b"
    for match in re.finditer(pattern, lower):
        month = MONTHS[match.group(1) or match.group(4)]
        try:
            explicit = date(published.year, month, int(match.group(2) or match.group(3)))
        except ValueError:
            continue
        if abs((explicit - published.date()).days) <= 31:
            day = (explicit - EPOCH).days
    return day, references


def quantities(text: str) -> dict[str, set[float]]:
    """Numbers keyed by unit. Money, percentages, scores, magnitudes and scaled units come from
    patterns; other counts take the noun they modify in spaCy's parse ("21 people" -> person)."""
    found: dict[str, set[float]] = {}
    lower = text.lower()
    handled: set[int] = set()
    for match in NUMBER_RE.finditer(text):
        raw = match.group("num")
        before = text[max(0, match.start() - 1):match.start()]
        if before == "-" or before.isalpha():
            continue  # part of a name such as Mi-17
        if re.fullmatch(r"(19|20)\d\d", raw) and not match.group("cur"):
            continue  # a year
        if text[match.end():match.end() + 1] == ":" or before == ":":
            continue  # a clock time
        value = float(raw.replace(",", ""))
        scale = (match.group("scale") or "").lower()
        unit = None
        if match.group("num2"):
            unit, value = "score", value * 1000 + float(match.group("num2"))
        elif match.group("cur"):
            unit, value = "money", value * SCALE.get(scale, 1)
        elif match.group("pct"):
            unit = "percent"
        elif scale in {"km", "mm", "hectares", "basis points"}:
            unit = scale
        elif scale in SCALE:
            unit, value = "count", value * SCALE[scale]
        elif "magnitude" in lower[max(0, match.start() - 12):match.end() + 12]:
            unit = "magnitude"
        if unit:
            found.setdefault(unit, set()).add(value)
            handled.update(range(match.start(), match.end()))
    offset = 0
    for line in text.split("\n"):
        for token in parse(line):
            if not token.like_num or token.idx + offset in handled or token.dep_ != "nummod":
                continue
            raw = token.text.lower().replace(",", "")
            if re.fullmatch(r"(19|20)\d\d", raw):
                continue
            try:
                value = float(raw) if raw[0].isdigit() else float(WORD_NUMBERS[raw])
            except (KeyError, ValueError, IndexError):
                continue
            unit = token.head.lemma_.lower()
            if unit in {"day", "week", "month", "year", "decade", "hour", "minute", "time"}:
                continue  # durations describe the story, not the size of the event
            found.setdefault(unit, set()).add(value)
        offset += len(line) + 1
    return found


def extract(article: dict) -> Aspects:
    title, excerpt = article["title"], article.get("excerpt", "")
    text = f"{title}\n{excerpt}"
    published = parse_timestamp(article["publishedAt"])
    head, body = parse(title), parse(excerpt) if excerpt else None
    agents, targets = roles(head)
    words_c = country_words()
    entity_set = {_norm(e.text) for doc in (head, body) if doc is not None for e in _names(doc)}
    entity_set = {e for e in entity_set if e not in words_c and len(e) > 2}
    day, references = occurrence(text, published)
    bits = []
    if agents:
        bits.append("by " + ", ".join(sorted(agents)))
    if targets:
        bits.append("against " + ", ".join(sorted(targets)))
    return Aspects(
        actions=extract_actions(head) or (extract_actions(body) if body is not None else set()),
        action_text=action_text(head),
        agents=agents, targets=targets,
        actor_text="; ".join(bits) or ", ".join(sorted(entity_set)) or "unknown",
        countries=countries(text),
        places=places(head) | (places(body) if body is not None else set()),
        day=day, reference_days=references, published=published.timestamp(),
        quantities=quantities(text), entities=entity_set, words=content_tokens(text),
    )


def from_gold(article: dict, gold: dict) -> Aspects:
    """Oracle aspects from the fixture's event annotation: the ceiling for perfect extraction
    of action, actors, countries and date. Places, quantities and entities stay extracted."""
    base = extract(article)
    return Aspects(
        actions={gold["action"]}, action_text=gold["action"],
        agents={a.lower() for a in gold["agents"]}, targets={t.lower() for t in gold["targets"]},
        actor_text=f"by {', '.join(gold['agents']) or 'unknown'}; against {', '.join(gold['targets']) or 'unknown'}",
        countries=set(gold["countries"]), places=base.places,
        day=(date.fromisoformat(gold["date"]) - EPOCH).days, reference_days=base.reference_days,
        published=base.published, quantities=base.quantities, entities=base.entities, words=base.words,
    )
