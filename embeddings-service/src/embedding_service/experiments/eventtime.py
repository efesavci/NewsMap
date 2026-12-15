"""NM-018 occurrence-time extraction. CPU only, rules over the headline and excerpt.

NM-017 estimated one occurrence day per article from "on Tuesday", "yesterday" and explicit
dates, and kept "Tuesday's crash" only as a reference. NM-018 separates three things that the
NM-017 rules mixed up:

  occurrence   the day the article's own event happened: relative days ("late on Monday",
               "Monday night", "before dawn on Thursday", "yesterday evening"), explicit
               dates, and scheduled future days in previews ("sets Thursday launch",
               "will lift off on Friday")
  references   dates of other occurrences the article mentions: possessives and clauses after
               "after", "since", "following", "than" ("after Friday's deadly fire"),
               "N days after ..." counted back from the occurrence, "last week's", "N days
               ago", "last month", and historical years or dates ("since 2014", "the 2000
               Baia Mare disaster", "41 years after", "13 November 1985")
  source       how the occurrence day was found (explicit, weekday, relative, scheduled,
               reference-fallback or publication), so a pair feature can tell a guessed day
               from a stated one

Every switch in `TimeOptions` exists for the NM-018 ablations. Nothing here is used by the
production worker.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

EPOCH = date(1970, 1, 1)
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july",
                                          "august", "september", "october", "november", "december"])}
MONTHS.update({m[:3]: v for m, v in list(MONTHS.items())})
MONTHS["sept"] = 9
NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
                "thirty": 30, "forty": 40, "fifty": 50, "several": 3}
UNIT_DAYS = {"day": 1, "week": 7, "fortnight": 14, "month": 30, "year": 365, "decade": 3650}
# Words that put the next date into another event's frame: "after Monday's attack", "since 2014".
REFERENCE_CUES = {"after", "since", "following", "than", "before", "over", "avenged", "avenging", "revenge", "from",
                  "of", "for"}
# Words that mark a preview of the article's own event: "will lift off on Thursday".
FUTURE_CUES = re.compile(r"\b(will|to be|is set to|are set to|sets?|plans?|planned|scheduled|due to|expected to|"
                         r"ahead of|next)\b")
HISTORICAL_DAYS = 60     # an explicit date further back than this is a historical reference, not the occurrence

_NUM = r"(\d+|" + "|".join(NUMBER_WORDS) + r")"
_UNIT = r"(day|week|fortnight|month|year|decade)s?"
_WD = r"(" + "|".join(WEEKDAYS) + r")"
_MON = r"(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"


@dataclass(frozen=True)
class TimeOptions:
    relative_parts: bool = True       # "late on Monday", "Monday night", "before dawn", "yesterday evening"
    future: bool = True               # previews resolve weekdays forward
    references: bool = True           # separate references from the occurrence
    offsets: bool = True              # "N days after X" and "N days ago" as references
    historical: bool = True           # years, old dates and "N years after" as references
    excerpt: bool = True              # read the excerpt, not only the headline
    possessive_fallback: bool = True   # with no own date, a recent possessive day becomes the occurrence


NM018 = TimeOptions()


@dataclass
class EventTime:
    day: int                                       # occurrence, days since 1970-01-01
    source: str                                    # explicit, weekday, relative, scheduled, reference-fallback, publication
    references: set[tuple[str, int]] = field(default_factory=set)   # (granularity, value): day, month or year
    published_day: int = 0

    @property
    def reference_days(self) -> set[int]:
        return {v for g, v in self.references if g == "day"}

    @property
    def reference_years(self) -> set[int]:
        return {v for g, v in self.references if g == "year"} | {v // 100 for g, v in self.references if g == "month"} \
            | {(EPOCH + timedelta(days=v)).year for g, v in self.references if g == "day"}

    @property
    def stated(self) -> bool:
        return self.source != "publication"


def _days(d: date) -> int:
    return (d - EPOCH).days


def _number(token: str) -> int | None:
    token = token.lower()
    if token.isdigit():
        return int(token)
    return NUMBER_WORDS.get(token)


def _cue_before(text: str, start: int, window: int = 3) -> str | None:
    """The reference cue among the few words before a match, if any ("after", "since", ...)."""
    words = re.findall(r"[a-z']+", text[max(0, start - 40):start].lower())[-window:]
    for word in reversed(words):
        if word in REFERENCE_CUES:
            return word
    return None


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text.strip()) if s]


def _is_future(sentence: str, start: int, headline: bool = False) -> bool:
    before = sentence[:start].lower()
    if headline and _headline_infinitive(sentence[:start]):
        return True             # "Council to vote on Saturday"
    return bool(FUTURE_CUES.search(before)) and not re.search(r"\b(said|says|announced)\b", before[-25:])


def _headline_infinitive(text: str) -> bool:
    from embedding_service.experiments.aspects import parse
    return any(t.lower_ == "to" and t.dep_ == "aux" and t.head.pos_ == "VERB" and t.head.dep_ == "ROOT"
               for t in parse(text.strip()))


def _own_event(rest: str, title: str) -> bool:
    """Whether "a day after the collapse" points at the headline's own event: the first content
    word after the cue also appears in the headline."""
    words = [w for w in re.findall(r"[a-z]+", rest.lower()) if w not in {"the", "a", "an", "its", "their", "his", "her"}]
    title_words = {w[:5] for w in re.findall(r"[a-z]+", title.lower()) if len(w) > 3}
    return bool(words) and len(words[0]) > 3 and words[0][:5] in title_words


def extract_time(title: str, excerpt: str, published: datetime, options: TimeOptions = NM018) -> EventTime:
    pub = published.date()
    pub_day = _days(pub)
    out = EventTime(pub_day, "publication", set(), pub_day)
    texts = [title] + (_sentences(excerpt) if options.excerpt and excerpt else [])
    occurrence: tuple[int, str] | None = None
    possessives: list[int] = []
    offsets: list[int] = []       # "N days after X": X = occurrence - N, resolved once the occurrence is known

    def weekday_back(weekday: int) -> int:
        return pub_day - ((pub.weekday() - weekday) % 7)

    def weekday_forward(weekday: int) -> int:
        return pub_day + ((weekday - pub.weekday()) % 7)

    def add_ref(granularity: str, value: int) -> None:
        if options.references:
            out.references.add((granularity, value))

    def set_occurrence(day: int, source: str) -> None:
        nonlocal occurrence
        if occurrence is None:
            occurrence = (day, source)

    for text in texts:
        lower = text.lower()
        taken: list[tuple[int, int]] = []

        def free(m) -> bool:
            return not any(s < m.end() and m.start() < e for s, e in taken)

        # Historical and explicit dates: "13 November 1985", "January 2000", "Oct. 9", "August 26".
        date_re = (r"\b(?:(\d{1,2})(?:st|nd|rd|th)?\s+" + _MON + r"|" + _MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?)"
                   r"(?:,?\s+((?:19|20)\d\d))?\b")
        for m in re.finditer(date_re, lower):
            day_s, mon_s = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
            year = int(m.group(5)) if m.group(5) else pub.year
            try:
                explicit = date(year, MONTHS[mon_s], int(day_s))
            except (ValueError, KeyError):
                continue
            if not m.group(5) and explicit > pub + timedelta(days=60):
                explicit = explicit.replace(year=pub.year - 1)
            taken.append(m.span())
            gap = (pub - explicit).days
            if gap > HISTORICAL_DAYS:
                if options.historical:
                    add_ref("day", _days(explicit))
            elif _cue_before(lower, m.start()) in {"since", "after", "following", "before", "than"} and options.references:
                add_ref("day", _days(explicit))
            else:
                set_occurrence(_days(explicit), "explicit")
        for m in re.finditer(r"\b" + _MON + r"\s+((?:19|20)\d\d)\b", lower):
            if not free(m):
                continue
            taken.append(m.span())
            if options.historical:
                add_ref("month", int(m.group(2)) * 100 + MONTHS[m.group(1)])
        # "41 years after", "five years since", "a decade ago": historical anchors.
        for m in re.finditer(r"\b" + _NUM + r"\s+(years?|decades?)\s+(after|since|ago|on)\b", lower):
            n = _number(m.group(1))
            if n is None or not options.historical:
                continue
            taken.append(m.span())
            years = n * (10 if m.group(2).startswith("decade") else 1)
            add_ref("year", pub.year - years)
        # Bare years: "since 2014", "the 2023 debut", "a corruption case from 2018".
        for m in re.finditer(r"\b((?:19|20)\d\d)\b", lower):
            if not free(m):
                continue
            year = int(m.group(1))
            if year < pub.year and options.historical:
                add_ref("year", year)
            taken.append(m.span())
        # "last month", "earlier this month".
        for m in re.finditer(r"\blast month\b", lower):
            if options.references and options.historical:
                prev = (pub.replace(day=1) - timedelta(days=1))
                add_ref("month", prev.year * 100 + prev.month)
            taken.append(m.span())
        # "last week's 41-12 loss", "last week's seizure".
        for m in re.finditer(r"\blast week['’]s\b", lower):
            add_ref("day", pub_day - 7)
            taken.append(m.span())
        # "N days ago" (background) and "N days after X" (X is earlier than this event).
        for m in re.finditer(r"\b" + _NUM + r"\s+" + _UNIT + r"\s+(ago|after|later|before)\b(?P<rest>[^.,;]*)", lower):
            n = _number(m.group(1))
            if n is None or not free(m):
                continue
            taken.append((m.start(), m.start("rest")))
            span = n * UNIT_DAYS[m.group(2)]
            if span > 60 or not options.offsets:
                continue
            if m.group(3) == "ago":
                add_ref("day", pub_day - span)
            elif m.group(3) == "after":
                offsets.append((span, _own_event(m.group("rest"), title)))
        for m in re.finditer(r"\ba (day|week)\s+(after|later)\b(?P<rest>[^.,;]*)", lower):
            if not free(m):
                continue
            taken.append((m.start(), m.start("rest")))
            if options.offsets and m.group(2) == "after":
                offsets.append((UNIT_DAYS[m.group(1)], _own_event(m.group("rest"), title)))
        # Weekdays, with parts of the day and possessives.
        wd_re = (r"\b(?:(early|late|before dawn|after dark)\s+(?:on\s+)?)?(on\s+|last\s+|this\s+|next\s+|by\s+)?"
                 + _WD + r"(['’]s)?(?:\s+(morning|afternoon|evening|night|overnight))?\b")
        for m in re.finditer(wd_re, lower):
            if not free(m):
                continue
            taken.append(m.span())
            weekday = WEEKDAYS.index(m.group(3))
            part = m.group(1) or m.group(5)
            if part and not options.relative_parts:
                continue
            prefix = (m.group(2) or "").strip()
            cue = _cue_before(lower, m.start())
            future = options.future and (prefix == "next" or (prefix != "last" and _is_future(text, m.start(), text is title)))
            day = weekday_forward(weekday) if future else weekday_back(weekday)
            if prefix == "last" and day == pub_day:
                day -= 7
            if m.group(4):                       # "Monday's dam failure"
                if options.references:
                    possessives.append(day)
                else:
                    add_ref("day", day)
                continue
            if cue in {"after", "since", "following", "before"} and not prefix and options.references:
                add_ref("day", day)
                continue
            set_occurrence(day, "scheduled" if future else "weekday")
        # "enters second day", "offline for a third day": the event began earlier.
        for m in re.finditer(r"\b(?:for a|enters?|entered|into (?:a|its))\s+(second|third|fourth|fifth)\s+day\b", lower):
            taken.append(m.span())
            if options.relative_parts:
                set_occurrence(pub_day - ["second", "third", "fourth", "fifth"].index(m.group(1)) - 1, "relative")
        # Relative days.
        if options.relative_parts:
            rel = [(r"\b(yesterday|last night|the night before)\b", -1), (r"\bovernight\b", 0),
                   (r"\b(today|tonight|this morning|earlier today|this afternoon)\b", 0),
                   (r"\btomorrow\b", 1)]
        else:
            rel = [(r"\byesterday\b", -1), (r"\b(today|tonight)\b", 0)]
        for pattern, shift in rel:
            for m in re.finditer(pattern + r"(?P<poss>['’]s)?", lower):
                if not free(m):
                    continue
                taken.append(m.span())
                if m.group("poss") or _cue_before(lower, m.start()) in {"after", "since", "following"} and options.references:
                    add_ref("day", pub_day + shift)
                else:
                    set_occurrence(pub_day + shift, "relative")

    if occurrence is None and possessives:
        recent = [d for d in possessives if 0 <= pub_day - d <= 6]
        if options.possessive_fallback and recent:
            occurrence = (max(recent), "reference-fallback")
            possessives = [d for d in possessives if d != max(recent)]
    if occurrence is not None:
        out.day, out.source = occurrence
    for d in possessives:
        if d != out.day:
            add_ref("day", d)
    for span, own in offsets:
        if own and out.source != "publication":
            out.day -= span          # "on Wednesday, a day after the collapse" dates the collapse
        else:
            add_ref("day", out.day - span)
    years_with_detail = {v // 100 for g, v in out.references if g == "month"} | {
        (EPOCH + timedelta(days=v)).year for g, v in out.references if g == "day"}
    out.references = {r for r in out.references if not (r[0] == "year" and r[1] in years_with_detail)}
    if not options.references:
        out.references = {r for r in out.references if r[0] != "day" or r[1] < pub_day - HISTORICAL_DAYS}
    return out
