"""NM-038 step check: do two reports of one story describe the same occurrence, or a later step?

The live matcher asks whether two reports are alike. Successive steps of a story are alike too: an
illness and a death, a plan and its start, Monday's strike and Thursday's. This check looks for what
changed. Each signal can only refuse a match, never create one:

  phase   the headlines sit at different points of one ladder (ill, dead, buried; proposed, approved,
          in force; attack, arrest, trial; talks, deal, breach; campaign, result, in office)
  repeat  the later headline announces a repeat ("second", "again", "new wave") and the earlier does not
  day     both reports state the day it happened, and the days differ
  toll    the later report counts clearly fewer deaths, which a developing toll does not do
  wave    both headlines are about attacks in a conflict and were published far apart

Only the part of a headline before "after", "following", "amid" and similar words counts for phases: what follows
is the background. Headlines about a toll, a search or victims are updates on the first occurrence and silence `day` and
`wave`. Rules only: no model, no network. Offline experiment, not used by the production worker.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, fields, replace
from functools import lru_cache

from embedding_service.events.event_matcher import parse_timestamp
from embedding_service.experiments.eventtime import extract_time

SIGNALS = ("phase", "repeat", "day", "toll", "wave")

BACKGROUND = re.compile(r"\s(?:after|following|amid|since|despite|weeks? after|days? after|in wake of|in the wake of|as)\s", re.I)


def _any(words: str) -> re.Pattern:
    return re.compile(r"\b(?:" + words + r")\b", re.I)


# Ladder -> phases. A headline can match several phases of a ladder.
LADDERS: dict[str, dict[str, re.Pattern]] = {
    "health": {
        "ill": _any(r"hospitali[sz]ed|in hospital|to hospital|gravely ill|seriously ill|critically ill|critical condition|(?:serious|stable) condition|"
                    r"life support|intensive care|diagnosed|undergo(?:es)?|surgery|infection|falls ill|health worsens|deteriorat\w+"),
        "recovered": _any(r"discharged|leaves hospital|released from hospital|recovers|recovering|returns to (?:work|duties)"),
        "dead": _any(r"dies|died|passes away|passed away|dead at|death of|obituary"),
        "buried": _any(r"funeral|buried|burial|laid to rest|farewell|memorials?|mourners|lying in state|lies in state|procession"),
    },
    "decision": {
        "proposed": _any(r"plans?|proposes?|proposed|proposal|considers?|considering|mulls?|weighs|seeks?|threatens?|vows? to|pledges? to|set to|"
                         r"expected to|will|could|may|might|wants?|urges?|calls? for|bids?|offers?|to (?:ban|cut|raise|impose|launch|open|close|vote|send|"
                         r"withdraw|sign|end|stop|start|begin|hold|deploy|introduce|leave|join|strike|resume|release|buy|sell|lift)"),
        "approved": _any(r"approves?|approved|passes|passed|backs|votes? (?:to|for)|adopts?|adopted|agrees?|agreed|signs?|signed|clears|ratif\w+|greenlights?|"
                         r"unveils?|announces?|announced"),
        "rejected": _any(r"rejects?|rejected|rebuffs?|turns? down|turned down|blocks?|blocked|vetoes|vetoed|scraps?|scrapped|cancels?|cancelled|canceled|suspends?"),
        "in force": _any(r"takes? effect|took effect|comes? into (?:force|effect)|came into (?:force|effect)|enters? into force|in force|begins?|began|starts?|started|"
                         r"kicks? in|kicks? off|rolls? out|imposes|imposed|under way|underway|gets? under way|launches|launched|opens|opened|withdraws|carries out"),
    },
    "incident": {
        "happened": _any(r"kill(?:s|ed|ing)?|injur\w+|wound\w+|crash(?:es|ed)?|explo\w+|blast|derail\w+|collapses?|collapsed|sinks?|capsizes?|shooting|stabbing|"
                         r"shot dead|gunmen|open(?:s|ed)? fire|quake|earthquake|ambush\w*|hijack\w*|kidnap\w*|abduct\w*"),
        "arrested": _any(r"arrest(?:s|ed)?|detain(?:s|ed)?|in custody|captured|suspects? held|manhunt ends"),
        "charged": _any(r"charged|charges|indicted|appears? in court|pleads?|on trial|trial|sues?|countersues"),
        "judged": _any(r"sentenced|jailed|convicted|found guilty|acquitted|verdict"),
        "mourned": _any(r"mourns?|mourning|vigil|tributes?|funeral|memorial|farewell"),
        "answered": _any(r"condemns?|visits?|pledges?|denies|rejects|accuses|blames|retaliat\w+|hits? back|vows?|claims? responsibility|grounds|compensation"),
    },
    "talks": {
        "talking": _any(r"talks|negotiat\w+|envoys?|mediators?"),
        "agreed": _any(r"(?:deal|ceasefire|truce|agreement) (?:reached|agreed|signed)|(?:agree|agrees|agreed|reach|reaches|reached|sign|signs|signed) (?:\w+ ){0,3}(?:deal|ceasefire|truce|agreement|pact)"),
        "broken": _any(r"(?:ceasefire|truce|deal|talks) (?:\w+ )?(?:collapses?|collapsed|ends|breaks down|violat\w+|fails?)|violat\w+ (?:\w+ ){0,2}(?:ceasefire|truce)|breach\w*"),
    },
    "contest": {
        "campaign": _any(r"runoff|run-off|ahead of (?:\w+ )?(?:election|vote|final)|campaign\w*|polls open|head to polls|candidates?|heads? to"),
        "decided": _any(r"wins?|won|elected|re-elected|concedes?|victory|crowned|beats?|defeats?"),
        "in office": _any(r"sworn in|inaugurat\w+|takes office|takes oath|oath"),
    },
}
REPEAT = _any(r"again|once more|(?:second|third|fourth|fifth)(?! day)|another|fresh|new (?:wave|round|strikes?|attacks?|raids?|threats?)|further|latest|"
              r"straight (?:day|night)|consecutive|aftershocks?|renewed")
LATER = _any(r"(?:days?|weeks?|months?|hours) after")            # "crashes, two days after deadly collision"
UPDATE = _any(r"toll|what (?:we|to) know|search|rescuers?|identified|victims?")   # still about the first occurrence
ATTACK = _any(r"strikes?|struck|airstrikes?|air raids?|raids?|attacks?|attacked|shelling|shelled|bomb(?:s|ed|ing|ings)?|bombard\w*|missiles?|drones?|offensive")

NUMBER = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
          "eleven": 11, "twelve": 12, "dozen": 12, "dozens": 24, "scores": 40, "hundreds": 200}
_N = r"(\d[\d,]*|" + "|".join(NUMBER) + r")"
TOLL = (re.compile(r"\bkill(?:s|ed|ing)?\s+(?:at least\s+|more than\s+|over\s+|nearly\s+|about\s+)?" + _N + r"\b(?!\s*(?:years?|days?|km|miles|per))", re.I),
        re.compile(r"\b" + _N + r"\s+(?:\w+\s+){0,2}(?:killed|dead|die|died|deaths)\b", re.I),
        re.compile(r"\b(?:death toll|toll)\s+(?:\w+\s+){0,6}?" + _N + r"\b", re.I))


@dataclass(frozen=True)
class Settings:
    """A signal is off when its value is None. Hours are publication gaps below which it stays silent."""
    phase: float | None = 0
    repeat: float | None = 6
    day: int | None = 1           # days between the two stated days
    toll: float | None = 0.6      # later deaths over earlier deaths
    wave: float | None = 36
    lone: bool = False            # an aftermath headline also conflicts with one that shows no aftermath
    share: float = 0.5            # of the event's reports that must conflict

    def only(self, signal: str) -> "Settings":
        return replace(self, **{s: None for s in SIGNALS if s != signal})

    def without(self, signal: str) -> "Settings":
        return replace(self, **{signal: None})

    def label(self) -> str:
        return ", ".join(f"{f.name}={getattr(self, f.name)}" for f in fields(self))


@dataclass(frozen=True)
class Report:
    time: float                                   # hours since 1970
    phases: tuple[tuple[str, frozenset[str]], ...]
    repeat: bool
    attack: bool
    update: bool
    day: int | None
    deaths: int | None


def _deaths(text: str) -> int | None:
    for pattern in TOLL:
        if m := pattern.search(text):
            raw = m.group(1).lower().replace(",", "")
            return int(raw) if raw.isdigit() else NUMBER[raw]
    return None


def foreground(title: str) -> str:
    return BACKGROUND.split(f" {title} ", maxsplit=1)[0].strip()


@lru_cache(maxsize=65536)
def read(title: str, lead: str, published: str) -> Report:
    when = parse_timestamp(published)
    front = foreground(title)
    phases = tuple((ladder, found) for ladder, steps in LADDERS.items()
                   if (found := frozenset(name for name, words in steps.items() if words.search(front))))
    occurred = extract_time(title, lead, when)
    stated = occurred.day if occurred.source in {"explicit", "weekday", "relative"} else None
    deaths = _deaths(title)
    return Report(when.timestamp() / 3600, phases, bool(REPEAT.search(front) or LATER.search(title)), bool(ATTACK.search(title)),
                  bool(UPDATE.search(title)), stated,
                  deaths if deaths is not None else _deaths(lead))


def read_article(article: dict) -> Report:
    return read(article["title"], article.get("excerpt") or "", article["publishedAt"])


def step_reason(a: Report, b: Report, s: Settings) -> str | None:
    """The first signal that places the two reports at different steps, or None."""
    first, later = sorted((a, b), key=lambda r: r.time)
    gap = later.time - first.time
    if s.phase is not None and gap >= s.phase:
        one, two = dict(first.phases), dict(later.phases)
        if any(not (one[ladder] & two[ladder]) for ladder in one.keys() & two.keys()):
            return "phase"
        if s.lone and two.get("incident", frozenset()) - {"happened"} and not one.get("incident", frozenset()) - {"happened"}:
            return "phase"
    if s.repeat is not None and gap >= s.repeat and later.repeat and not first.repeat:
        return "repeat"
    if s.day is not None and not later.update and first.day is not None and later.day is not None and abs(first.day - later.day) >= s.day:
        return "day"
    if s.toll is not None and gap >= 6 and first.deaths and later.deaths is not None and later.deaths <= s.toll * first.deaths:
        return "toll"
    if s.wave is not None and gap >= s.wave and not later.update and first.attack and later.attack:
        return "wave"
    return None


def refuses(report: Report, members: list[Report], s: Settings) -> bool:
    """Whether the report is a different step from at least `share` of the event's reports."""
    conflicts = sum(step_reason(report, m, s) is not None for m in members)
    return conflicts > 0 and conflicts >= s.share * len(members)
