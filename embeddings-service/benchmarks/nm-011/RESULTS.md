# NM-011 results, 2026-12-14

Generated from `events.json` (25 labeled events, 55 articles). Regenerate with the commands in README.md.

## Summary

- Matching with production Jina vectors: pair precision 0.95, recall 0.53. 1 false merge, 13 of 25 events split apart, 1 stable ID changed.
- Matching without embeddings (hashing baseline): nothing reaches the 0.78 cosine floor, so every article becomes its own event.
- Location (local GeoTagger, no Gemini): 5 correct, 5 confidently wrong, 14 unresolved, 1 correctly unresolved.

## Main findings

1. False merge: the Halvane recall and the next-day Halvane earnings story merged (E21/E22). Same company and CEO in both. The earnings headline mentions the recall, which pushes lexical and entity overlap up. This also gave E22 the wrong stable ID.
2. False splits are the bigger problem. Paraphrases that drop the place name split off: "Spain's east coast hit by record rainfall" (E01), "Dutch dock unions..." (E02) and "Ukrainian capital restores underground service" (E20). So did the next-day airport explanation (E25). The matcher requires lexical or entity corroboration below 0.94 cosine, and those headlines share almost no tokens with the first report.
3. Two-article events often split even with near-identical meaning (E04, E05, E07, E08, E12, E16, E24). Recall is the weak side at the current 0.82 threshold. B1 should tune on separate examples and avoid tuning on this set.
4. The ferry capsizes in the Philippines and on Lake Kivu (E07/E08) stayed separate, and so did the two Tokyo stories and the two London fires. The same-place and recurring-type guards work.
5. Location wrong-place errors all come from keyword matching: Paris, Texas → Paris, France; New Mexico → Mexico; "Brazil's Senate" → United States (the word "senate"); "Chinese carmaker... in Hungary" → China; Brazzaville → DR Congo ("congo"). These are the cases B5 should flag as uncertain rather than show as verified.
6. Location misses are mostly places outside the 40-entry keyword list (Rotterdam, Stockholm, Kiruna, Tbilisi, Georgia, Mauritius, French Guiana, Brazil). Valencia only matches through "Spain" in one of four headlines. The optional OpenRouter/Gemini step was not measured here, since it needs keys and isn't repeatable.

## Event matching benchmark (saved vectors vectors-jina-v3, threshold 0.82)

55 articles, 25 labeled events, 37 predicted events.

| Metric | Value |
| --- | --- |
| Pair precision | 0.95 |
| Pair recall | 0.5278 |
| Pair F1 | 0.6786 |
| False merge pairs | 1 |
| False split pairs | 17 |
| Events with a false merge | 1 |
| Events split apart | 13 |
| Stable ID mismatches | 1 |

### By scenario

| Tag | Events | False merge pairs | False split pairs |
| --- | --- | --- | --- |
| actor-not-location | 3 | 0 | 0 |
| ambiguous-place | 7 | 0 | 3 |
| changed-headline | 2 | 0 | 2 |
| follow-up | 2 | 0 | 2 |
| no-single-location | 1 | 0 | 0 |
| paraphrase | 3 | 0 | 6 |
| place-not-in-gazetteer | 1 | 0 | 2 |
| recurring-event-type | 2 | 0 | 2 |
| same-people-different-incident | 4 | 1 | 3 |
| same-place-different-event | 4 | 0 | 2 |

### False merges

- E21, E22: [E21] Halvane Motors recalls 200,000 cars in Germany over brake fault / [E22] Halvane Motors posts record quarterly profit despite recall

### False splits

- E01 (paraphrase): Spain's east coast hit by record rainfall, rescuers reach stranded drivers | Flash floods sweep through Valencia after overnight downpour / Torrential rain leaves Valencia streets underwater / Valencia flooding: schools shut and trains halted
- E02 (paraphrase, place-not-in-gazetteer): Dutch dock unions stage 48-hour stoppage against automated cranes | Dockworkers walk out at Rotterdam port over automation plans / Rotterdam port strike halts container traffic
- E04 (same-people-different-incident): Tomas Erlund to lead new Arctic research centre in Kiruna | Ex-minister Erlund appointed head of Kiruna Arctic station
- E05 (same-place-different-event): Strong quake rattles Tokyo, trains briefly halted | Magnitude 5.8 earthquake shakes Tokyo, no tsunami warning
- E07 (recurring-event-type): Rescuers search for missing after Philippine ferry overturns near Cebu | Ferry capsizes off central Philippines, dozens missing
- E08 (recurring-event-type, ambiguous-place): Lake Kivu boat disaster: search continues near Goma | Ferry capsizes on Lake Kivu in eastern Congo, dozens missing
- E12 (ambiguous-place): Storm leaves trail of damage across northeast Texas town of Paris | Tornado damages homes in Paris, Texas
- E16 (ambiguous-place): European rocket lifts off from French Guiana with weather satellite | Weather satellite launched from Kourou spaceport
- E20 (paraphrase): Ukrainian capital restores underground service on red line | Kyiv metro line reopens after two-year renovation
- E21 (same-people-different-incident): Halvane recall hits shares as Okonkwo apologises | Halvane Motors recalls 200,000 cars in Germany over brake fault
- E22 (same-people-different-incident): Okonkwo: Halvane profit jumps on electric car sales | Halvane Motors posts record quarterly profit despite recall
- E24 (same-place-different-event): Camden flat fire: 60 people led to safety | Residents evacuated after fire in Camden tower block, north London
- E25 (follow-up, changed-headline): Thai aviation authority blames faulty software update for check-in outage | Check-in systems fail at Bangkok airport, flights delayed / Bangkok airport chaos as check-in outage delays hundreds of flights

## Location benchmark (local GeoTagger heuristic)

25 labeled events. An event counts as resolved at confidence 0.7 or above, as in GeoTagger.

| Outcome | Events |
| --- | --- |
| correct | 5 |
| coarse | 0 |
| wrong place | 5 |
| missed | 14 |
| spurious | 0 |
| correctly unresolved | 1 |

| Event | Expected | Shown | Confidence | Error km | Outcome |
| --- | --- | --- | --- | --- | --- |
| E01 | Valencia, Spain | unresolved | 0.48 |  | missed |
| E02 | Rotterdam, Netherlands | unresolved | 0.00 |  | missed |
| E03 | Stockholm, Sweden | unresolved | 0.00 |  | missed |
| E04 | Kiruna, Sweden | unresolved | 0.00 |  | missed |
| E05 | Tokyo, Japan | Tokyo, Japan | 0.99 | 0 | correct |
| E06 | Tokyo, Japan | Tokyo, Japan | 0.99 | 0 | correct |
| E07 | Philippines | unresolved | 0.65 |  | missed |
| E08 | Lake Kivu, DR Congo | unresolved | 0.65 |  | missed |
| E09 | Abuja, Nigeria | Abuja, Nigeria | 0.99 | 0 | correct |
| E10 | Atlanta, Georgia, United States | unresolved | 0.00 |  | missed |
| E11 | Tbilisi, Georgia | unresolved | 0.00 |  | missed |
| E12 | Paris, Texas, United States | Paris, France | 0.99 | 7783 | wrong place |
| E13 | Debrecen, Hungary | China | 0.99 | 6650 | wrong place |
| E14 | Brasilia, Brazil | United States | 0.99 | 8108 | wrong place |
| E15 | Mauritius | unresolved | 0.65 |  | missed |
| E16 | Kourou, French Guiana | unresolved | 0.35 |  | missed |
| E17 | New Mexico, United States | Mexico | 0.99 | 1252 | wrong place |
| E18 | none | unresolved | 0.00 |  | correctly unresolved |
| E19 | Brazzaville, Republic of the Congo | DR Congo | 0.99 | 723 | wrong place |
| E20 | Kyiv, Ukraine | unresolved | 0.50 |  | missed |
| E21 | Germany | unresolved | 0.65 |  | missed |
| E22 | Germany | unresolved | 0.00 |  | missed |
| E23 | Croydon, London, United Kingdom | London, UK | 0.99 | 15 | correct |
| E24 | Camden, London, United Kingdom | unresolved | 0.65 |  | missed |
| E25 | Bangkok, Thailand | Bangkok, Thailand | 0.77 | 28 | correct |
