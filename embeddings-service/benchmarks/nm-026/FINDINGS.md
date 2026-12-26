# NM-026 findings, 2026-12-25

Source: [RESULTS.md](RESULTS.md), [TRACE.md](TRACE.md). Settings were frozen on tuning data ([PROTOCOL.md](PROTOCOL.md)), then the fresh set was
scored once. The matcher is NM-019's in every row.

## Recommendation

**Do not adopt the extra routes.** If one thing changes in the offline reference, lower the merge floor from 0.847 to 0.83. The gain is small,
and candidate generation is not the main limit: with no floor at all, the fixed matcher still finds only 48% of same-event pairs.

| Fresh news, 144 reports, 283 same-event pairs | Candidate recall | Event pairs per report | Precision | Recall | F1 | False merge pairs |
| --- | --- | --- | --- | --- | --- | --- |
| NM-019, floor 0.847 | 0.67 | 1.42 | 0.88 | 0.39 | 0.54 | 15 |
| Lower floor, 0.83 | 0.75 | 1.84 | 0.89 | 0.44 | 0.59 | 15 |
| Extra routes (chosen in tuning) | 0.80 | 1.47 | 0.84 | 0.45 | 0.59 | 24 |
| Every pair, the ceiling | 1.00 | 8.09 | 0.77 | 0.48 | 0.59 | 42 |

The frozen rule had picked the extra routes (entity, time and two shared headline terms, at cosine 0.70 or more). They find more candidates with
fewer comparisons than the lower floor, but end up at the same F1 with nine more false merge pairs. The 90% intervals for the F1 gain are
[+0.000, +0.114] for the floor and [-0.006, +0.117] for the routes. The floor's gain is 14 pairs from two events, the air strikes in Afghanistan and
the Moscow restaurant bombing.

## The 90 missed pairs

- **61 were never proposed for a merge.** 24 of them were not even shortlisted when the report arrived. The other 37 were, but the production
  matcher scored them too low.
- **29 were proposed**, through a closer report in the same two groups, and rejected: 21 by the gate, 4 by event type, 4 by country.
- Of the 61, only **14 would pass** the fixed checks if the two reports were compared alone. The gate rejects 31, the shared-name rule 15 and the
  country check 1. That bounds what any generator can win back.

## Is there a hard floor further down?

- **The 0.847 floor is inside the merge step itself.** A route placed in front of it adds nothing, so the experiment lets routes bypass it.
- **After that no check has a cosine cut-off, but one depends on it.** Below 0.887 two groups must share a name or enough words. With every pair
  proposed, this rule is involved in 22 of the 146 misses on fresh news, and the 0.5 gate in 108.
- **The gate is not a cosine floor in disguise.** Of the 31 pairs it rejects in the trace, 4 would pass if their cosine read 0.887.
- **The attach step has its own cut-off at 0.78**, twice: in the shortlist and in the production matcher, both against the group average. It was left alone. 53 of the 283 fresh
  same-event pairs lie below 0.78 themselves, so they mostly depend on the merge step or on a closer report.

## Routes one by one

- **Time caused the new false merges.** Same day, same country and same kind of event joined three strikes of 4 September (Kyiv, Sterlitamak and
  Crimea). In a war, that describes most reports.
- **Place, headline terms and entities alone added no false merges.** Place alone matches the lower floor (recall 0.44, 15 false merge pairs) with
  fewer event pairs, 1.57 per report. This was noticed after scoring and tuning had not picked it, so it is a lead, not a result.

## Repeated events at one place

26 of the 55 events are repeats, such as nine attacks on Kyiv and four on Riyadh airport. Neither arm joined a pair of repeated events that
NM-019 had kept apart, though the routes grew one wrong group (7 false merge pairs against 5). Kyiv, Sochi, Saratov and Zaporizhzhia stayed apart
throughout. But **NM-019 itself makes 15 false merge pairs here, against none on the NM-021 news**: it joins the Riyadh attacks of 10 and 11 October with the
Dammam attack, and the Jordanian arrest raid with the air strikes in Syria. The earlier precision of 1.00 was optimistic.

## Runtime

Replay takes about 0.15 s for 144 reports in every arm, near 1 ms per report, and linking adds 0.02 ms. Differences between arms are noise.
Extraction and pair features (12 ms per report) and the embedding are the same for all.

## Limits

- 31 of the 55 events have a single report. They test false merges, not recall, and 251 of the 283 same-event pairs come from eleven events.
- Attacks and disasters dominate. Politics, business and sport are missing.
- 96 of 144 reports have a headline only, and many publication times are assumed. With leads, all arms score the same (0.65 F1, 48 reports).
- Labels follow Wikipedia's citations. Claude chose the articles and split follow-up operations into their own events, which adds false merges
  that a looser definition would not count.
- The 8 October Riyadh attacks are missing because their citations could not be read.

## Next step, if wanted

Not started, needs Efe's approval: work on the matcher, not on candidates. The gate stops most of what is left, and NM-021 already showed that more
training data moves it. The false merges between nearby attacks need a rule of their own first. This set is now seen and can only serve as tuning data.
