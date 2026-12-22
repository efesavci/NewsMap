# NM-019 evaluation protocol

Written and committed together with `holdout.json`, before any NM-019 matching code and before the NM-019 tuning set. The commit that adds these two files is the freeze point; `tests/test_nm019_fixtures.py` pins the held-out SHA-256.

## Why a new held-out set

NM-018 found the regression on its own held-out set, and NM-019 was diagnosed on it (which same pairs split and why). From here on the NM-018 held-out set is a development set for this question, so its NM-019 numbers are reported as post-hoc. The NM-017 held-out set and NM-011 are reported for comparison and regression, as before; NM-011 has no related labels.

The claim that NM-019 recovers recall without losing NM-018's precision rests on this new set.

## How independence is kept

1. **Written first, frozen first.** `holdout.json` (49 articles, 26 events, 9 families, June 2026) is committed before any NM-019 code or tuning data. It is scored once, after development, and not changed afterwards. Later fixes are reported as post-hoc rows.
2. **Different stories and month.** June 2026, which no other set uses, and new domains (volcanoes, referendums, a derailment, cricket, Sahel kidnappings, a bank takeover, a concert crush, a national blackout, an air traffic strike).
3. **Separate tuning data.** Any training data NM-019 adds (`tuning.json`) is written after this freeze, in another month (May 2026), with different stories. The pair classifier is fitted on the NM-017 tuning set, optionally plus that file, never on a scored set.
4. **No rules keyed to these stories.** Time and role logic must be general (sources of a date, publication order, scheduled versus reported); no word lists drawn from this file.

## Phenomena covered

- Advance reporting: previews three to five days ahead, with a stated day ("on Sunday", "on June 4", "expected Monday", "Saturday's ODI", "tomorrow") and without one ("ahead of Swiss referendum").
- Delayed coverage: reports two to six days later with a possessive ("last Tuesday's fissure", "Thursday's strike"), with "last week" only, or with no day at all (survivor accounts, an explainer, a charity confirmation).
- Historical references: years and dated events used as comparisons ("since 2021", "Balasore in June 2023", "its 2019 World Cup exit", "since 2011"), an anniversary of an old stampede in the same city, and a sentencing for 2019 events.
- Paraphrases: passive and role-reversed wording ("England slip to defeat against Pakistan", "Vik Sparebank to be acquired by rival Ostra"), different actor naming, updated tolls.
- Precision traps: the same union striking again a week later (related), a return match with swapped roles (related), a women's match between the same countries, a referendum in another country on the same day, the same action in the same country the same week, and the buyer fined three days after its deal.

## Scores

- **Pairs**: same, related and unrelated precision, recall and F1, macro F1, hard look-alikes called same, for every article pair within 14 days, as in NM-017 and NM-018. Missed same pairs are broken down by the event's phenomenon tags.
- **False merges and splits**: clustering F1, false merge pairs and false split pairs in the aspect-gated NM-013 hybrid.
- **Occurrence day**: accuracy against the event's gold date, per article.

Success means same-pair recall back at or above NM-017's level while same precision, hard look-alikes called same and gated false merges stay at or near NM-018's.
