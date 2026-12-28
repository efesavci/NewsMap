# NM-030 evaluation protocol

Committed with `fresh.json`, before any setting was chosen and before any vector or score for that file existed.

## Question

With every candidate pair proposed, NM-019's matcher found 48% of same-event pairs on the NM-026 news. Which rule rejects the others, and
does changing the largest one help? Offline only.

## What is fixed

Candidate generation: NM-019's attach step and its merge floor of 0.847, as committed in `benchmarks/nm-021/frozen.json`. The extraction,
the Jina v3 vectors, the merge order and the 72-hour, country, event-type and shared-name checks are unchanged too. Only the gate, the check that
the diagnosis finds to reject most genuine pairs, may change. Every arm is also run with every pair proposed, as a ceiling only.

## Diagnosis

On the NM-021 and NM-026 news, both already seen. For each same-event pair, all rules are asked about the two reports alone, so a pair can fail
several. For the gate, each evidence group is set to its average among accepted genuine pairs, one group at a time: how many rejected pairs would
then pass, and how many close pairs of different events would pass with them.

## Arms

Each changes how the gate treats the hours between two publication times, the evidence that the diagnosis points to.

- **NM-019**: unchanged.
- **capped gap**: same weights, but gaps up to a limit count as zero.
- **no gap**: the column is removed and the classifier refitted on NM-019's training data.
- **real news**: refitted with the seen real news added to the training data, with and without the column.

The gate threshold is tuned for each arm. A guard that blocks merges between separate attacks may be added to any arm if tuning supports it.

## Data

| Set | Role |
| --- | --- |
| NM-017 tuning, NM-013, NM-018 dev, NM-019 tuning, NM-021, NM-026 and NM-020 news | Diagnosis, fitting and every choice |
| `fresh.json` | Held out, scored once after `frozen.json` is committed |
| NM-011, NM-017, NM-018 and NM-019 held-out sets | Regression only: seen in earlier tasks |

A set used for fitting is scored in tuning with a classifier that did not see it: real news by leaving the whole set out, synthetic sets by family folds.

## Fresh set

226 real reports of 72 events, 18 January to 17 November 2026. No report appears in an earlier set.

**Labels are not ours.** An event is a Wikipedia event article, or one dated entry in an article that covers several. A report's label is the
article or entry whose editors cited it. Claude chose the articles, split them into entries and, where the page reader's account
was unclear, matched reports to entries by content. Entries of one story are marked `related`. Joining them is a false merge.

- **Repeated events** (`repeated`, 40): the same kind of event again, such as drone incidents around Romania, hoax bomb threats, attacks on
  supermarket fridges, school attacks in Poland, two Spanish derailments, French protest days, election rounds and Starship flights.
- **Follow-ups** (`followUp`, 20): a different event caused by an earlier one, such as King Harald's illness, death, oath and funeral, an expelled
  diplomat, a strike call, or a pause in air strikes.

NM-021's inclusion rules apply: English-language reports with a cited headline, in reference order, at most eight per event, dated from the
start of the event to three days after, no video, live blogs or official statements. Also left out: commentary, citations covering several
entries, undated citations and one entry of protests on 2 October that could not be told from the day before.

Leads and publication times were requested for 61 reports, chosen before any score, from outlets that seemed open to automated reading. 38 leads and
31 times came back. Leads are close restatements. All other times are set to 18:00 UTC, and page times without a zone are read as UTC.
For the hoax emails to British and Irish schools, sent from 14 October, the start is 19 October, when the main wave was reported.

## Choice, made on tuning data only

The candidate is the arm with the highest mean replay F1 over the seven tuning sets among those with no more false merge pairs in total than NM-019.
Ties go to fewer false merge pairs. If no arm qualifies, NM-019 stays the recommendation and the arm with the best F1 is reported as an experiment.

## Measures

On each set, replayed in publication order: pair precision, recall and F1, false merge pairs, events wrongly joined, and runtime. Difference to
NM-019 with a 90% interval from resampling events. Slices for repeated events, follow-ups, and reports with and without a lead.

Later fixes are reported as post-hoc rows, never as replacements.

## Amendment, before any fresh vector existed

- **The guard**, in full: a gap is forgiven only if the pair shares a place, a named entity or two distinctive headline terms, and not if exactly one
  headline announces a repeat ("again", "third", "aftershock"). For every arm, a pair with two conflicting firm event days is never forgiven.
- **The grid was refined once**, on tuning data. The first (limits 12, 24, 36, 48, 72 h; gate 0.35, 0.5, 0.65, 0.8) chose the plain cap at 12 h with
  gate 0.8 (F1 0.682, 22 false merge pairs) and left the guarded cap at 0.710 with 24, just over the limit. The final one (12, 18, 24, 30, 36, 48 h;
  gate 0.5, 0.55, 0.6, 0.65, 0.7, 0.8) finds a guarded cap within the limit. The choice rule is unchanged. More settings tried means a more
  optimistic tuning score, so only the fresh score counts.
- **Both refinements were informed by the fresh headlines.** Whoever chose the guard's words and the second grid had read those headlines while
  collecting them, though no fresh vector or score existed. The fresh set is therefore independent news but not a blind test. Runs of the
  candidate without each guard are therefore reported beside it.

