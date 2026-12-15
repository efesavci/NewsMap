# NM-018 occurrence time and actor/target roles

Results: [RESULTS.md](RESULTS.md) · Findings: [FINDINGS.md](FINDINGS.md) · Protocol, frozen with the held-out set: [PROTOCOL.md](PROTOCOL.md)

Experimental and CPU only. Nothing here changes the production worker, its thresholds, the frontend, accounts, geography, topic classification or notifications.

NM-017 found that occurrence time was the only aspect with a clear gain, that the headline parse found only about one actor in five, and that follow-ups were confused with the original event. NM-018 rewrites the two extractors and measures them directly, then feeds them into the unchanged NM-017 pair classifier and aspect gate.

## What changed

| | NM-017 | NM-018 (`experiments/eventtime.py`, `experiments/roles.py`) |
| --- | --- | --- |
| Relative days | "on Tuesday", "yesterday" | also "late on Monday", "Monday night", "before dawn on Thursday", "yesterday evening", "enters second day" |
| Publication vs occurrence | weekday counted back from publication | the same, plus previews resolved forward ("sets Thursday launch", "will lift off on Friday") and a source label (stated or defaulted to publication) |
| References | "Tuesday's crash" and "last week's" kept as reference days | possessives, "after/since/following" clauses, "N days after X" counted back from the occurrence, "N days ago", "last month", historical years, months and dates ("since 2014", "January 2000", "41 years after", "13 November 1985"). A "day after the collapse" that names the headline's own event moves the occurrence instead |
| Who can be an actor | named people, organisations and countries | also common nouns that WordNet files under people or groups (gunmen, activists, the navy), vehicles and weapons (drones, jets); targets may be any artifact (a dam, buses, a tanker) |
| Passive voice | passive subject is a target | also headline participles without an auxiliary ("Tanker seized by pirates", "Five fishermen kidnapped", "Quispe charged in Lima") and noun-modifying participles ("systems hit by hackers") |
| Reporting and blame | the subject of "says" could become the agent | reporting verbs are skipped for their complement; "accuses X of", "blames X for" make X the agent; "X claims attack" makes X the attacker |
| Event nouns | ignored | "Iran's seizure of Gulf Star", "attack on the convoy", "Djibo convoy attack" |
| Reversals | "lose to", "fall to" | also "crash to defeat against", "at the hands of", things that capsize or collapse and people who die as targets |
| Headline repair | none | when spaCy reads the headline verb as a plural noun ("Armenia rejects claim"), it is rewritten as "will reject" and parsed again |
| Sentences used | headline | headline first; the excerpt's first main clause only fills an empty role |

New pair features (`time18`, `actors18`): same day, within a day, day gap, both days stated, cross-reference (one article's occurrence is a reference of the other), shared reference, hours apart; agent match, target match, role swap and consistent roles, matched by head word.

## Data and independence

| Set | Articles | Use |
| --- | --- | --- |
| `holdout.json` (NM-018) | 60 in 35 events, 13 families, November 2026 | scored once; per-article gold agents, targets and references |
| `dev.json` (NM-018) | 26 in 18 events, August 2026 | extractor development |
| NM-017 tuning | 70 | extractor development and the only training set for the pair classifier |
| NM-017 held-out, NM-011 | 71, frozen | comparison with NM-017 and regression check |

The held-out set and [PROTOCOL.md](PROTOCOL.md) were committed in [de3a0d7](https://github.com/efesavci/NewsMap/commit/de3a0d7) before any extractor code; the extractor code was frozen in [8082ed8](https://github.com/efesavci/NewsMap/commit/8082ed8) before the first held-out run. `tests/test_nm018_fixtures.py` pins its SHA-256 and checks that it shares no month, family, headline or ID with any development set. Development runs use `evaluate --dev-only`, which puts the dev sets in the held-out slots so the held-out files are never read. The actor test is a WordNet category, not a hand list: 1 of 99 gold actor head words in the held-out set appears in the 59 hand-listed words (`results.json`, `audit`).

The remaining weakness is the author: one person wrote the held-out stories, the dev stories and the rules. Writing the held-out set first, from a phenomenon checklist and in a different style, limits but does not remove that bias. The private crawl with blind labels is the fair test.

## Running

```bash
cd embeddings-service
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu   # cu126 on the RTX laptop
pip install -r requirements-nm018.txt
pip install -e . --no-deps
python -m nltk.downloader -d ~/nltk_data wordnet
python -m unittest discover -s tests -p "test_nm018_*.py"
python -m embedding_service.experiments.nm018 evaluate --dev-only --output-json /tmp/dev.json --output-md /tmp/dev.md   # development
python -m embedding_service.experiments.nm018 evaluate                                                                   # the scored run
```

`evaluate` needs the NM-018 vectors for each neural model (`vectors/`), which the `NM-018 time and role comparison` workflow builds on a GitHub CPU runner and commits; without them it scores the model-free `hashing` row only. `embed --model <name>` builds them locally.
