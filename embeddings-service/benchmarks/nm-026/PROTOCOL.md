# NM-026 evaluation protocol

Committed with `fresh.json`, before the settings were frozen and before any vector or score for that file existed.

## Question

NM-019 leaves 90 same-event pairs of the NM-021 news apart whose cosine is below its merge floor of 0.847. Does better candidate
generation recover them? Compared: a lower floor, against the same floor plus a few extra retrieval routes. Offline only.

## What is fixed

The production `EventMatcher` attach step, every consistency check, the classifier weights and the 0.5 gate, as committed in
`benchmarks/nm-021/frozen.json` (row `nm019 | none`). Only the set of event pairs handed to the checks by the merge step changes.

## Routes

A route links two reports published within 72 hours (NM-019 rejects anything wider) that share:

- **place**: a place name below country level
- **entity**: another named entity
- **time**: the estimated occurrence day, a country and an event family
- **headline**: one or two distinctive headline terms. Event vocabulary, country names, numbers and words used by headlines
  of two or more tuning events do not count.

Extraction is NM-017's and NM-018's, unchanged. Two groups are compared if any pair of their reports is linked.

## Data

| Set | Role |
| --- | --- |
| NM-017 tuning, NM-013, NM-018 dev, NM-019 tuning, NM-021 news | Diagnosis and every choice |
| `fresh.json` | Held out, scored once after `frozen.json` is committed |
| NM-011, NM-017, NM-018 and NM-019 held-out sets, NM-020 real news | Regression only: seen in earlier tasks |

The NM-021 news counts as tuning data because its misses are what this task diagnoses. A tuning set's own headlines are left out
of the word list used to score it, and NM-017 tuning, on which the classifier was fitted, uses out-of-fold probabilities.

## Fresh set

144 real reports of 55 events, 28 July to 15 December 2026. No story appears in an earlier set.

**Labels are not ours.** An event is a Wikipedia event article, or one dated entry in an article that covers several attacks. The label of a
report is the article or entry whose editors cited it. Where follow-up operations have their own dated paragraph (an arrest raid, retaliatory
air strikes), they are events of their own, marked `related`. Claude chose the articles and applied the rules, and assigned
reports to entries from the page reader's account of where each citation stands. For Kyiv that reader matched table rows to
citations by content.

NM-021's inclusion rules apply: English-language reports with a cited headline, in reference order, at most eight per event, dated from the
start of the event to three days after (one day before if the time is known), no video, live blogs or official statements, unknown
times set to 18:00 UTC. Leads are close restatements and exist only where the outlet allows automated reading.
Also left out: citations covering strikes in several places, citations whose headline and link disagree, and the 8 October Riyadh
attacks, whose citations could not be read.

**Repeated events at one place** (`repeatedPlace`): attacks on Kyiv (9), Riyadh airport (4), Zaporizhzhia (4), Sochi (3),
Saratov (2), Dammam airport (2) and Yahodyn (2). Joining any two is a false merge.

## Choice, made on tuning data only

Each arm takes the setting with the highest mean replay F1 over the five tuning sets among settings with no more false merge pairs than
NM-019. Ties go to higher candidate recall, then to fewer event pairs. The same rule picks the candidate from the two arms.
Single routes and "every pair" (no floor) are frozen too, as ablation and ceiling, and cannot be chosen.

## Measures

On each set, replayed in publication order: candidate recall (same-event pairs whose groups the merge step compares, or that are
already joined), pairs linked directly, candidates per report, end-to-end pair precision, recall, F1, false merge pairs, and
runtime. Difference to NM-019 with a 90% interval from resampling events. Where missed pairs stop is counted per check.

Later fixes are reported as post-hoc rows, never as replacements.
