# NM-021 evaluation protocol

Committed together with `fresh.json`, before any NM-021 matching code ran. `tests/test_nm021_hybrid.py` pins its SHA-256.

## Question

Do NM-020's cross-encoder scores improve the NM-019 gated hybrid when they are used as evidence inside its gate?
Offline only. Production, its thresholds and the frontend are not touched.

## Fresh set

`fresh.json`: 96 real reports of 14 events, 7 November to 14 December 2026, later than every story in NM-020's real set.

**Labels are not ours.** A report's event is the Wikipedia event article whose editors cited it. Wikipedia covers the three
Crimean Bridge attacks of 16, 17 and 19 November in one article, so there the label is the paragraph (one per attack) in
which the footnote stands. Claude chose the events and applied the rules below, but assigned no report to an event.

Inclusion, in reference order, at most eight reports per event:

1. English-language news report with a headline in the citation. No live blogs, video pages, social posts, press offices
   or repeats of one URL.
2. Dated within three days after the event began. The date is the citation's, else the one in the URL, else the page's,
   else the retrieval date if it can only be that day. No date, no entry.
3. The headline is the cited one, without the outlet's name. The lead is the first two sentences, closely restated by the page
   reader (some are quoted or cut short), kept only if that version of the page dates from the same window. Outlets
   that refuse automated reading stay in with the headline alone.
4. Where only a date is known the time is set to 18:00 UTC (`timeKnown: false`). Local times without a zone are read in the
   outlet's own zone.

Eight reports are marked `sideStory` (a lawsuit, a third country's condolences, effects on sport). Wikipedia's label counts,
and a second score without them shows how much depends on it. The marks were set before any score existed.

`related` marks different events of one story: the three bridge attacks, and the FAA ground stop with the Microsoft outage
(listed together in Wikipedia's article on the November outages). Joining related events is a false merge.

## Other data

| Set | Role |
| --- | --- |
| NM-017 tuning, NM-018 dev, NM-019 tuning, NM-013, HLGD train | Fitting and every choice |
| `fresh.json` | Held out, scored once after `frozen.json` is committed |
| NM-011, NM-017, NM-018, NM-019 held-out sets, NM-020 real news | Regression only: seen in earlier tasks |
| Private 60 pairs and private 447 articles | Not used, not available here, not in this repository |

## Methods

Every method uses the same Jina v3 vectors, the same extractors, the same hybrid and the same gate grid as NM-019.

- **NM-019 alone**: its candidate classifier, training data and gate tuning, unchanged.
- **With cross-encoder**: the same classifier with joined headline and lead scores as extra columns: ms-marco-MiniLM only,
  the NLI model only, or all three models.
- **Training pools**, for both: `nm019` (NM-017 tuning set, as merged), `fixtures` (all three labelled tuning sets) and
  `fixtures+hlgd` (plus HLGD train pairs). Rows without cross-encoder on the same pool separate the effect of the
  cross-encoder from the effect of more data.

## Choice, made on tuning data only

The candidate is the cross-encoder row with the highest mean replay F1 over the four tuning sets, out of fold where a set is
trained on, among rows with no more false merge pairs there than NM-019 alone. If none qualifies, the row with the
fewest false merges. Gate, merge floor and classifier are then written to `frozen.json` with the coefficients and the hash of
`fresh.json`. Scoring the fresh set refuses to run without that file or if the set differs, and uses the
frozen coefficients without refitting.

## Measures

Replay each set in publication order. Over article pairs: precision, recall, F1, false merge pairs, plus events wrongly
joined. Difference to NM-019 alone with a 90% interval from resampling events. Runtime: cross-encoder time on the pairs the
gate actually reads, next to the time NM-019 needs, on the same CPU runner.

Later fixes are reported as post-hoc rows, never as replacements.
