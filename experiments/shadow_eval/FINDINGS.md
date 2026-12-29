# NM-056 findings

**The reviewer is not ready to merge anything, and its `same` label should not be read as "duplicate" yet.** It never joined unrelated stories, but it calls many later steps and reactions `same`.
Data: 246 stored reports of the five publishers whose feeds are on, 27 to 29 December 2026 (112 from RSS, 134 from the earlier page crawler), and 259 labelled pairs.

## Shortlist

- It offered **7 of the 9** pairs of events that report one occurrence. Both missed pairs were in the largest story, the US strike on Cuba, where the limit of three per event was used up by other Cuba pairs.
- None of the 9 was lost to the 0.75 cutoff or the shared-words rule. Nine pairs are too few to call the recall settled.
- Of the 199 offered pairs that could be labelled, 7 were `same`, 109 `next-step`, 60 `different` and 23 `unclear`. The other 106 of the 305 offered pairs involve a publisher outside this evaluation.

## Classifier (local Qwen3 8B)

| | All 240 clear pairs | Without the Cuba story (119) |
| --- | --- | --- |
| `same` precision | 52 of 100 | 27 of 35 |
| `same` recall | 52 of 54 | 27 of 28 |
| False merges, `next-step` | 48 | 8 |
| False merges, `different` | 0 | 0 |

- The sheet was filled up with `same` pairs, so its precision is **better than in use**. Weighted to all 199 offered pairs, about 8 of 59 clear `same` answers would be right, or **1 in 8**.
- It finds nearly every true pair: all 7 that the shortlist offered were answered `same`.
- `next-step` is hardly used. Of 124 such pairs it labelled 8 correctly, 48 `same` and 68 `different`. So it cannot link a story's steps either.
- It never answered `unclear`, although 19 pairs do not settle it. It gave 11 of those `same`.
- Typical false merges: a stadium crush and the arrest of its organisers, a strike and one country's reaction to it, a warning of arrest and the later refusal at the border.
- Speed here: 9.3 seconds per pair on four cloud CPU cores. This says nothing about the Mac.

## Publisher and headline completeness

- Pairs with an excerpt under 200 characters look much worse (`same` precision 10 of 38, against 42 of 62), but most are Cuba reports. Within that story the share of later steps called `same` is
  equal: 26 of 61 with a short excerpt, 14 of 34 without. **This set does not show that short RSS text causes the errors.**
- The Independent has the lowest precision (35 of 76) and Euronews the highest (25 of 33). The Independent also has the most Cuba reports, so this is not a verdict on its feed. SAnews and MercoPress have too few pairs.
- 53 Independent excerpts saved by the old crawler start with sign-in text ("Removed from bookmarks..."), which leaves a median of 310 of the 480 characters the model reads. RSS reports do not have it.

## What the reviewer cannot see

It compares events, using one report from each. Wrong joins **inside** an event never reach it. Among the 108 clear report pairs that the live matcher holds together, 62 are `next-step`, 1 is `different` and
45 are `same`. That is a larger problem than the 9 missed duplicates, and more merging would add to it.

## Recommendations for Codex

1. Keep it in shadow. Do not act on `same` alone.
2. Point the reviewer at pairs inside an event first. That is where most of the errors are.
3. Rework the prompt or labels for reactions, arrests and later statements, then test on a new snapshot. These pairs are now seen and may only be used for tuning.
4. Let the per-event limit grow for events in a crowded story, or rank `same`-looking pairs apart from related ones.
5. Do not rely on `unclear` as a safety net. The model does not use it.

## Limits

- One reader, a Claude model, following NM-038's rules. The first reading by story and the second pair by pair differed on 28 of 224 pairs. All 28 involved `unclear`; none turned `same` into another clear label.
  The 35 pairs added later were known to be coded `same`.
- 131 of the 259 pairs are Cuba reports from one day. The results without that story are the better guide to an ordinary day.
- There are repeated attacks, an election, disasters and diplomatic statements, but **no sporting event**: the stored RSS reports had no two reports of one match.
- Only 112 of the 246 reports came from RSS. The other 134 were saved by the page crawler before the switch at 14:02 UTC on 28 December and have longer text.
  Pairs of two RSS reports score `same` precision 8 of 27 and recall 8 of 8, but 58 of those 80 pairs are Cuba reports.
- The model is Qwen3-8B Q4_K_M (sha256 120307ba...). The Mac's file may differ. Five sheet pairs also appear in Codex's ten pilot answers, and all five got the same label.
