# NM-018 evaluation protocol

Written and committed together with `holdout.json`, before any NM-018 extractor code existed. The commit that adds these two files is the freeze point; `tests/test_nm018_fixtures.py` pins the held-out SHA-256.

## Why a new held-out set

NM-017's held-out set was written by the same author as its word lists and has already been scored, so it no longer tests generalisation for occurrence time or roles. NM-018 keeps it for comparison with NM-017, but the claim of improvement rests on a new set built to be as independent as one author can make it.

## How independence is kept

1. **Written first, frozen first.** `holdout.json` was written from the phenomenon checklist below and committed before any NM-018 extraction rule. Its SHA-256 is pinned. It is scored once, after development, and nothing is changed afterwards. Any later fix is reported as a post-hoc row, never as the main result.
2. **Different stories, domains and style from everything used for tuning.** New month (November 2026 against September and October for NM-017), new domains (piracy, a chemical spill, WTO disputes, avalanches, street unrest, rocket launches, rugby, a hospital data leak, ferries, a dairy takeover, landslides, the Sahel), wire-style datelines and two-sentence excerpts with attribution.
3. **Development happens on a separate set.** Extraction rules are developed only against `dev.json` (written after this freeze, with different stories) and the NM-017 tuning set. The pair classifier is fitted on the NM-017 tuning set only, exactly as in NM-017.
4. **General resources instead of hand word lists where possible.** Who can be an actor is decided from WordNet's noun hierarchy (person, group, organisation, vehicle, weapon and so on), not from a list written with these stories in mind. The remaining hand lists (temporal anchors, role-reversing verbs) are reported with their size, and the report measures how many held-out gold actor head words appear in any hand list.
5. **Per-article gold, not event gold.** Roles and references are annotated per article, as the article phrases them, so extraction is scored against what the text actually says.

## Phenomena covered

Time: relative days (yesterday, on Tuesday, early on Saturday, late on Monday, Monday night, before dawn), publication lag (reports one to five days later), time zones (Pacific and Asian events published on the previous or next UTC day), scheduled future events (a Monday preview of a Thursday launch), historical references (2000, 2012, 2014, 2018, 2023, 1985 anniversaries), references to other events in the same family ("eight days after Chile's own filing", "four days after the Manaslu disaster"), and possessives that point at the article's own event ("Monday's dam failure").

Roles: passive with a by-agent ("boarded by pirates", "beaten by Samoa"), agentless passives ("kidnapped", "killed in air raids"), headline passives without an auxiliary, common-noun actors (gunmen, activists, marines, detectives, jihadists), "at the hands of", reporting verbs whose subject is not a participant ("army says jihadists ambushed", "Bangladesh blames opposition"), role-swapped responses (countersuits, return legs, rejections, retaliation), and look-alikes with the same actors in the same roles.

## Scores

- **Occurrence day**: accuracy over all articles, and precision and recall for "moved" days (articles whose gold day differs from the publication day): recall is the share of those the extractor dates correctly; precision is the share of the extractor's moved dates that are correct.
- **References**: precision, recall and F1 of extracted reference dates at the gold granularity (year, month or day).
- **Agents and targets**: micro precision, recall and F1 over per-article actor mentions. A prediction matches a gold entry when it equals one of the entry's surface forms after lower-casing and dropping "the", or when one is a word-boundary suffix of the other ("Nigerian navy" and "navy"). Each gold entry can be matched once. A gold agent predicted as a target counts as a miss for agents and a false positive for targets.
- **Pairs**: same, related and unrelated precision, recall and F1, macro F1 and hard look-alikes called same, for every article pair within 14 days, as in NM-017.
- **False merges**: false merge pairs and merged gold events in the aspect-gated NM-013 hybrid.
