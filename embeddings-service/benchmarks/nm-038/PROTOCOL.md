# NM-038 evaluation protocol

Committed before the step check was written and before any fresh report was labelled, embedded or scored. Changes after this commit go under Amendments.

## Question

NM-033 found that the live matcher's main fault on real news is joining a report to an earlier step of the same story: 81 of its 185 joined pairs.
Can a check on what changed between two reports remove those joins without losing genuine ones? Offline only. Production is not touched.

## Labels

Each pair of reports gets one label. The question is what each report is **mainly** about, judged from its headline, lead and time.

- `same`: one occurrence, meaning one thing that happened at one place and time. A rising death toll, a new detail, an explainer or a different angle on
  that occurrence is still `same`.
- `next-step`: the same story, but a different occurrence. This covers a reaction, arrest, charge, funeral or inquiry; a decision after a proposal; and a further attack.
- `different`: another story.
- `unclear`: the text does not settle it. Left out of the main scores. Scored once as all `same` and once as all `next-step` to show how much it matters.

The four hard cases:

| Case | Rule |
| --- | --- |
| Ongoing conflict | Attacks in different waves or on different days are different occurrences, even in the same city. Two reports of one overnight wave are `same`, whatever toll or target they lead with. Round-ups follow the occurrence they lead with |
| Announcement and implementation | Proposing, approving, signing, taking effect and being carried out are separate occurrences. A preview of a step and the report of that step are `next-step` |
| Illness and death | Falling ill, a reported change in condition, death and funeral are separate occurrences. Repeating an unchanged condition is `same` |
| Attacks in one place | Separate attacks are different occurrences, also within one day if the reports treat them as separate |

## Fresh sets

Neither may share a report with NM-020, NM-021, NM-026, NM-030 or NM-033.

- **Crawled** (private, natural mix): articles from NewsMap's own crawler in a separate worktree on the Mac. AP, BBC and DW are paused and are not fetched. Text and labels
  stay on the Mac; only totals are published. The sheet holds every pair that any arm joined and a seeded random sample of up to 60 unjoined pairs per cosine band (0.90 and up, 0.847 to 0.90,
  0.80 to 0.847). Rows are shuffled, and nothing on the sheet says which arm joined a pair. The labeller is a separate Claude session that has not seen the step check, its settings or any
  arm's output. Recall is an estimate, weighted by sampling rate, as in NM-033.
- **Targeted** (public, built for the four hard cases): real reports found by web search, at least six stories per case, each with two or more steps. Stories are chosen by case, never by how a
  matcher treats them. Collection starts only after the step check is frozen. Claude assigns each report to an occurrence. A second Claude session, without those labels, labels a shuffled sheet of within-story pairs from the text alone.

The first reader's labels are used for the main score. Agreement and Cohen's kappa are reported, and scores are repeated on the pairs where both agree. Neither reader is a person, and
both are the same model, so their agreement is weaker evidence than a human check. Codex is asked for a further reading.

## Arms

- **Live matcher**: `run_event_pipeline` at 0.82 with a 336-hour window, unchanged, on production vectors.
- **Live matcher with step check**: the same decision, but an accepted event is refused when the check finds a different step. The next accepted event is tried, otherwise a new event starts.
- Each signal of the check alone, and the check without each signal: descriptive only.

The check may read the headline, lead and publication time. No model download, no network and no GPU.

## Tuning data

Already seen: NM-011, NM-013, NM-017, NM-018, NM-019, NM-020, NM-021, NM-026, NM-030 and the NM-033 labels. Settings are chosen on these only. The choice is the
setting with the highest F1 on the pooled real sets (NM-020, NM-021, NM-026, NM-030, NM-033) among those that lose at most 5% of the live matcher's genuine pairs there. Ties go to fewer false merges, then to fewer signals.
`frozen.json` records the setting, and a test pins its hash and the hash of the check's code.

## Measures

Pair precision, recall and F1; false merge pairs, split into `next-step` and `different`; events that hold more than one occurrence; and seconds per report for matching, excluding embedding, which both arms share. On the
targeted set also per hard case. Differences carry a 90% interval from resampling whole stories (targeted) or connected groups of pairs (crawled).

## Decision rule

The check is recommended for a reviewed live trial only if, on **both** fresh sets, it removes at least 25% of false merge pairs, lowers recall by at most 0.05 and does not lower F1. Otherwise it stays an experiment.
Each set is scored once. Later fixes are reported as post-hoc and never replace these scores.

## Amendments

Made with the freeze of `frozen.json`, before any fresh report was labelled, embedded by an arm or scored:

- **Al Jazeera is left out of the crawled set**, because the terms in its robots.txt prohibit scraping and text and data mining without permission. France 24 is left out of later crawls.
  Its first-crawl articles stay, since its robots.txt allows NewsMap's crawler.
- One web search for stories ran before the freeze by mistake. It returned only "deaths of the year" lists, and nothing from it was used.
- The settings grid was run once. Before that, the word lists were revised once, after reading errors on the public seen sets. The NM-033 tuning run returned counts only.

Made on 2026-12-28 at 02:40 UTC, before any fresh report was labelled or scored:

- **The crawled set is the first crawl only.** A second crawl was planned for 03:10 UTC and was cancelled, because the project moved to RSS and HTML crawling is not to be restarted for benchmarking.
  The set is therefore smaller than planned and comes mostly from CNN and Euronews.
- Codex gets a blank copy of the targeted sheet for an independent reading. It does not replace the scores.

Made with the freeze of `targeted.json`, before it was embedded or scored:

- The crawled set was labelled and scored while the last 14 of the 107 targeted reports were being read. The stories and pages for those had been listed before that score, except the two funeral stories,
  the Gaza strikes and Kremenchuk, which were chosen from search headlines to fill cases that had fewer than six stories. No report was tried against either arm.
- Two stories were dropped because only one step could be read: a hospitalised president and a singer's death.
- Leads are restated in under 45 words, not copied. `timeKnown: false` marks a page that gave a date only.
