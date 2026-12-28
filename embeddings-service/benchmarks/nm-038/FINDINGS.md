# NM-038 findings

**Do not put the step check into production.** It fails the decision rule on both fresh sets, because it loses too many genuine merges.

1. **The fault NM-033 found is confirmed.** On both fresh sets all of the live matcher's false merges join a report to a different step of the same story. None joined unrelated stories.
2. **The check works on the hard cases it was built for.** On the targeted set it cut false merges from 30 to 6 and raised F1 from 0.594 to 0.680, but recall fell 0.067 and the limit was 0.05.
3. **It fails on ordinary crawled news.** It removed 2 of 13 false merges and lost 8 of 18 correct ones. F1 fell from 0.621 to 0.417.
4. **The day signal did that damage.** It separates reports that name different days. Without it the crawled set keeps all 18 correct merges, and the targeted set scores 35 correct and 8 false.
   This was seen after scoring, so it is a lead for a new test and not a result.
5. **A refused match was not redirected to another wrong event** on the targeted set. 16 reports were placed differently there: 13 started a new event and 3 joined only reports of their own occurrence.
   This was counted after scoring, at Codex's request.

## One labelling choice matters

On the crawled set, 9 of the 27 `same` pairs join a preview or the voting itself to the outcome of the same election or meeting. 6 of the 8 merges the check lost are among them.
If those 9 pairs counted as `next-step`, the live matcher would score P 0.323, R 0.556, F1 0.408 and the check P 0.381, R 0.444, F1 0.410, with false merges falling from 21 to 13.
That was worked out after scoring. The check would still fail, because recall falls 0.111. The first labels stand.

NewsMap has not decided whether a vote and its result are one event or two. That needs settling before another attempt.

## Limits

- The readers are the same model as the author. The targeted labels follow how the stories were collected, and the second reader was told that a vote, signing or start after a plan is a next step.
  It also knew the crawled totals by then. The kappa of 0.988 is therefore weak evidence. Codex's independent reading is the real check.
- The crawled set is small: 27 same pairs, one crawl, and 181 of 199 articles from CNN and Euronews.
- The targeted set was picked to be hard and does not show how often these cases occur. Its leads are short restatements, and some reports carry the same wire story.
- Al Jazeera is excluded from the crawled set, and the second crawl was cancelled.

## Next

Settle the vote and result question, get Codex's labels, then test the check without the day signal on fresh RSS reports. The two sets here are now seen and can only be used for tuning.
