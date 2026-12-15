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
from dataclasses import dataclass

import numpy as np

from embedding_service.experiments.eventtime import FUTURE_CUES, EventTime
from embedding_service.experiments.roles import Roles, _norm, head_overlap

LATE_DAYS = 7          # how long after an event a report about it still counts as coverage
SLACK = 1              # time zones and late-night events
CONFIDENCE = {"explicit": 1.0, "weekday": 0.9, "scheduled": 0.8, "relative": 0.8, "reference-fallback": 0.5,
              "publication": 0.0}
FIRM = 0.8
_PREVIEW = re.compile(r"\b(ahead of|to (?:vote|meet|host|strike|unveil|decide|face|play|launch)|expected|set to|"
                      r"plans? to|preview|nears?)\b")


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


def window(t: EventTime, title: str, asymmetric: bool = True, confidence: bool = True) -> Window:
    conf = CONFIDENCE.get(t.source, 0.5) if confidence else 1.0
    preview = t.source == "scheduled" or (t.source == "publication" and is_preview(title))
    if not asymmetric or conf > 0.0:
        return Window(t.day - SLACK, t.day + SLACK, conf, t.day, t.published_day, preview)
    if preview:
        return Window(t.published_day - SLACK, t.published_day + LATE_DAYS, conf, t.day, t.published_day, True)
    return Window(t.published_day - LATE_DAYS, t.published_day + SLACK, conf, t.day, t.published_day, False)


def gap(a: Window, b: Window) -> int:
    """Days between the two windows; 0 when they overlap."""
    return max(0, max(a.lo, b.lo) - min(a.hi, b.hi))


TIME_FEATURES = ["t_conflict", "t_gap_firm", "t_agree_firm", "t_compatible", "t_late_report", "t_preview",
                 "t_follow_on", "t_cross_ref"]
ROLE_FEATURES = ["r_participants", "r_agent_agree", "r_target_agree", "r_true_swap", "r_named_conflict"]


def time_row(ta: EventTime, tb: EventTime, wa: Window, wb: Window) -> list[float]:
    early_t, late_t, early, late = (ta, tb, wa, wb) if wa.published <= wb.published else (tb, ta, wb, wa)
    g = gap(early, late)
    firm = early.firm and late.firm
    conf = min(early.confidence, late.confidence)
    late_report = (late.confidence > 0 and late.day < late.published and abs(late.day - early.day) <= SLACK
                   and late.published - early.published >= 1)
    if late.confidence == 0 and early.confidence > 0 and late.lo <= early.day <= late.hi and not late.preview:
        late_report = True
    preview = early.preview and abs(early.day - late.day) <= SLACK
    preview = preview or (early.preview and early.confidence == 0 and late.lo <= early.hi and late.day >= early.published)
    follow_on = firm and late.day - early.day > SLACK
    refs_a = {d for d in late_t.reference_days if abs(d - late.published) <= 60}
    refs_b = {d for d in early_t.reference_days if abs(d - early.published) <= 60}
    cross = any(abs(early.day - d) <= SLACK for d in refs_a) or any(abs(late.day - d) <= SLACK for d in refs_b)
    return [conf * float(np.log1p(min(g, 30))), float(firm and g > 0), float(firm and abs(wa.day - wb.day) <= SLACK),
            float(g == 0), float(late_report), float(preview), float(follow_on), float(cross)]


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


def pair_rows(times: list[EventTime], roles: list[Roles], titles: list[str], entities: list[set[str]],
              pairs: np.ndarray, options: MatchOptions = MatchOptions()) -> np.ndarray:
    wins = [window(t, title, options.asymmetric, options.confidence) for t, title in zip(times, titles)]
    rows = [time_row(times[i], times[j], wins[i], wins[j]) + role_row(roles[i], roles[j], entities[i], entities[j])
            for i, j in pairs]
    return np.array(rows, dtype=np.float64).reshape(len(pairs), len(TIME_FEATURES) + len(ROLE_FEATURES))


def firm_conflict(times: list[EventTime], titles: list[str], pairs: np.ndarray) -> np.ndarray:
    """Pairs whose two firmly stated days are more than a day apart, with neither a preview of
    the other nor a late report onto it: the only time evidence the veto uses."""
    wins = [window(t, title) for t, title in zip(times, titles)]
    out = []
    for i, j in pairs:
        row = time_row(times[i], times[j], wins[i], wins[j])
        out.append(bool(row[1]) and not row[4] and not row[5])
    return np.array(out, dtype=bool)
