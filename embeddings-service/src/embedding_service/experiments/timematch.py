"""NM-019 pair evidence for event identity: occurrence-time confidence, asymmetric time windows
and role-aware matching. Reads NM-018 extraction (eventtime.py, roles.py); changes none of it.

NM-018 found that its classifier split previews and late reports from their event. The NM-017
tuning set it learned from has no previews or week-late reports, so "published a day apart" and
"different stated days" both look like a follow-up event. NM-019 replaces those raw gaps with
evidence that says how sure each article is about its own day and which way the gap can go:

  confidence  how the occurrence day was found: a stated date or weekday is firm, a possessive
              fallback is weaker, a day defaulted to publication says almost nothing
  window      the days the article's event can fall on. A firm day is that day (one day of
              slack for time zones). A defaulted day is open backwards: a report can come up to
              LATE_DAYS after the event, so [published - LATE_DAYS, published]. A headline that
              reads as a preview with no stated day is open forwards instead
  direction   a later article that dates its event before its own publication, onto the
              earlier article's day, is a late report. An earlier article scheduled for the
              later article's day is a preview. A later article that firmly dates its event
              after the earlier one's is a follow-up candidate

Roles are matched across positions, so a passive or reversed paraphrase ("England slip to defeat
against Pakistan") still shares its participants, and disagreement only counts when both sides
name an agent the parse is sure of (a named entity). Nothing here is used by production.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

import numpy as np

from embedding_service.experiments.eventtime import FUTURE_CUES, EventTime
from embedding_service.experiments.roles import Roles, _norm, head_overlap

LATE_DAYS = 3          # how far back a report that states no day can reach (7 is an ablation)
SLACK = 1              # time zones and late-night events
CONFIDENCE = {"explicit": 1.0, "weekday": 0.9, "scheduled": 0.8, "relative": 0.8, "reference-fallback": 0.5,
              "publication": 0.0}
FIRM = 0.8
_PREVIEW = re.compile(r"\b(ahead of|to (?:vote|meet|host|strike|unveil|decide|face|play|launch)|expected|set to|"
                      r"plans? to|preview|nears)\b")


@dataclass(frozen=True)
class Window:
    lo: int
    hi: int
    confidence: float
    day: int
    published: int
    preview: bool

    @property
    def firm(self) -> bool:
        return self.confidence >= FIRM


def is_preview(title: str) -> bool:
    """A headline written before its event: "Swiss to vote", "ahead of", "expected", "nears deal"."""
    lower = title.lower()
    return bool(_PREVIEW.search(lower) or re.search(r"\bwill\b", lower)) and not re.search(r"\b(after|since)\b", lower)


def window(t: EventTime, title: str, asymmetric: bool = True, confidence: bool = True,
           late_days: int = LATE_DAYS) -> Window:
    conf = CONFIDENCE.get(t.source, 0.5) if confidence else 1.0
    preview = t.source == "scheduled" or (t.source == "publication" and is_preview(title))
    if not asymmetric or conf > 0.0:
        return Window(t.day - SLACK, t.day + SLACK, conf, t.day, t.published_day, preview)
    if preview:
        return Window(t.published_day - SLACK, t.published_day + late_days, conf, t.day, t.published_day, True)
    return Window(t.published_day - late_days, t.published_day + SLACK, conf, t.day, t.published_day, False)


_WEEKDAY = r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday)"


def repair(t: EventTime, title: str) -> EventTime:
    """Two general NM-018 time slips that split previews from their event, fixed after extraction:
    a weekday a headline schedules ("march for Saturday", "squad for Saturday's ODI", "to vote on
    Sunday") is resolved forward, and a future date in an article that is not a preview ("goes on
    sale on May 29") is not the article's own occurrence."""
    lower = title.lower()
    m = re.search(r"\b(for|ahead of|before)\s+(?:next\s+)?" + _WEEKDAY + r"(['’]s)?\b", lower)
    if not m and is_preview(title):
        m = re.search(r"()\b" + _WEEKDAY + r"\b", lower)
    if m and not re.search(r"\b(after|since|following|last)\s+" + _WEEKDAY, lower):
        from embedding_service.experiments.eventtime import EPOCH, WEEKDAYS
        weekday = WEEKDAYS.index(m.group(2))
        pub_weekday = (EPOCH.toordinal() + t.published_day - 1) % 7      # date.weekday() of publication
        forward = t.published_day + ((weekday - pub_weekday) % 7)
        if t.day != forward:
            return replace(t, day=forward, source="scheduled", references=set(t.references) - {("day", forward)})
        return t
    if t.source == "explicit" and t.day > t.published_day + SLACK and not is_preview(title):
        return replace(t, day=t.published_day, source="publication", references=set(t.references) | {("day", t.day)})
    return t


def gap(a: Window, b: Window) -> int:
    """Days between the two windows; 0 when they overlap."""
    return max(0, max(a.lo, b.lo) - min(a.hi, b.hi))


TIME_FEATURES = ["t_within", "t_log_gap", "t_firm_agree", "t_firm_conflict", "t_conflict", "t_late_report",
                 "t_preview", "t_follow_on", "t_cross_ref"]
ROLE_FEATURES = ["r_participants", "r_agent_agree", "r_target_agree", "r_true_swap", "r_named_conflict"]


def time_row(ta: EventTime, tb: EventTime, wa: Window, wb: Window) -> list[float]:
    """Time evidence for a pair, ordered by publication: the earlier article can be a preview of
    the later one's event and the later article a late report of the earlier one's, never the
    other way round."""
    early_t, late_t, early, late = (ta, tb, wa, wb) if wa.published <= wb.published else (tb, ta, wb, wa)
    g = gap(early, late)
    firm = early.firm and late.firm
    conf = min(early.confidence, late.confidence)
    # Late report: the later article dates its event before its own publication, onto the
    # earlier article's day, or says nothing and the earlier day lies in its backward window.
    late_report = (late.confidence > 0 and late.day < late.published and abs(late.day - early.day) <= SLACK)
    # A report that states no day only counts as late when it comes out at least two days after
    # the earlier article; within a day the NM-018 day features already allow a match.
    late_report = late_report or (late.confidence == 0 and not late.preview and early.confidence > 0
                                  and late.lo <= early.day <= late.hi and early.day < late.published
                                  and late.published - early.published >= 2)
    # Preview: the earlier article is scheduled for the later article's day.
    preview = early.preview and early.confidence > 0 and abs(early.day - late.day) <= SLACK
    preview = preview or (early.preview and early.confidence == 0 and early.lo <= late.day <= early.hi)
    follow_on = firm and late.day - early.day > SLACK and not preview
    refs_late = {d for d in late_t.reference_days if abs(d - late.published) <= 60}
    refs_early = {d for d in early_t.reference_days if abs(d - early.published) <= 60}
    cross = any(abs(early.day - d) <= SLACK for d in refs_late) or any(abs(late.day - d) <= SLACK for d in refs_early)
    firm_conflict = firm and g > 0 and not late_report and not preview
    return [float(g == 0), float(np.log1p(min(g, 30))), float(firm and abs(wa.day - wb.day) <= SLACK),
            float(firm_conflict), conf * float(np.log1p(min(g, 30))), float(late_report), float(preview),
            float(follow_on), float(cross)]


def _named(mentions: set[str], entities: set[str]) -> set[str]:
    names = {_norm(e) for e in entities}
    return {m for m in mentions if _norm(m) in names or any(_norm(m).endswith(" " + n) or n.endswith(" " + _norm(m))
                                                            for n in names if n)}


def role_row(ra: Roles, rb: Roles, ea: set[str], eb: set[str]) -> list[float]:
    pa, pb = ra.agents | ra.targets, rb.agents | rb.targets
    participants = head_overlap(pa, pb)
    agent_agree = head_overlap(ra.agents, rb.agents)
    target_agree = head_overlap(ra.targets, rb.targets)
    swap = (head_overlap(ra.agents, rb.targets) and head_overlap(ra.targets, rb.agents)
            and not agent_agree and not target_agree)
    na, nb = _named(ra.agents, ea), _named(rb.agents, eb)
    conflict = bool(na and nb) and not head_overlap(na, nb) and not participants
    return [float(participants), float(agent_agree), float(target_agree), float(swap), float(conflict)]


@dataclass(frozen=True)
class MatchOptions:
    asymmetric: bool = True      # open-ended windows for defaulted days
    confidence: bool = True      # weight conflicts by how the day was found
    repair: bool = True          # forward-resolve scheduled weekdays, drop future dates in reports
    late_days: int = LATE_DAYS   # how far back a defaulted day's window reaches


def pair_rows(times: list[EventTime], roles: list[Roles], titles: list[str], entities: list[set[str]],
              pairs: np.ndarray, options: MatchOptions = MatchOptions()) -> np.ndarray:
    if options.repair:
        times = [repair(t, title) for t, title in zip(times, titles)]
    wins = [window(t, title, options.asymmetric, options.confidence, options.late_days) for t, title in zip(times, titles)]
    rows = [time_row(times[i], times[j], wins[i], wins[j]) + role_row(roles[i], roles[j], entities[i], entities[j])
            for i, j in pairs]
    return np.array(rows, dtype=np.float64).reshape(len(pairs), len(TIME_FEATURES) + len(ROLE_FEATURES))


def firm_conflict(times: list[EventTime], titles: list[str], pairs: np.ndarray) -> np.ndarray:
    """Pairs whose two firmly stated days are more than a day apart, with neither a preview of
    the other nor a late report onto it: the only time evidence the veto uses."""
    times = [repair(t, title) for t, title in zip(times, titles)]
    wins = [window(t, title) for t, title in zip(times, titles)]
    out = []
    for i, j in pairs:
        out.append(bool(time_row(times[i], times[j], wins[i], wins[j])[3]))
    return np.array(out, dtype=bool)
