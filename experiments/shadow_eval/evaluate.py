"""Independent evaluation of the shadow reviewer (NM-056). Reads a database copy, never writes to it.

draw      builds the blind pair sheet and a separate key. Prints counts only, no score.
classify  asks the reviewer's own classify() for each sheet pair, through a local server.
score     joins labels, key and predictions into totals without article text.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import random
import sqlite3
import time

LABELS = ('same', 'next-step', 'different', 'unclear')
SHORT = 200  # characters of excerpt
BOILERPLATE = 'Removed from bookmarks'  # page text that the crawler left at the start of Independent excerpts
RSS_SINCE = '2026-12-28T14:02'  # first run that read feeds instead of pages


def load_reviewer(path):
    spec = importlib.util.spec_from_file_location('shadow_reviewer', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def coded_label(a, b):
    """Label of two coded reports. Each is {'story': str, 'occurrences': [str, ...]}."""
    if a['story'] != b['story']:
        return 'different'
    x, y = set(a['occurrences']), set(b['occurrences'])
    if not x & y:
        return 'next-step'
    return 'same' if x == y and len(x) == 1 else 'unclear'


def shortlist_reason(a, b, similarity, chosen):
    """Why the reviewer did or did not offer an event pair. Mirrors the rules in review.candidates()."""
    if chosen:
        return 'shortlisted'
    if similarity < .75:
        return 'cosine below 0.75'
    common, shared = len(a['tokens'] & b['tokens']), len(a['entities'] & b['entities'])
    if similarity < .88 and not (common >= 2 or (shared and common)):
        return 'no shared words'
    return 'outside the top three'


def reports(db):
    """Every stored report, cut to what the reviewer sends to the model."""
    with closing(sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True)) as src:
        rows = src.execute('SELECT article_id, event_id, source, publish_time, matched_at, title, excerpt FROM event_articles')
        return {r[0]: dict(event=r[1], source=r[2], published=r[3], stored=r[4], title=r[5], excerpt=r[6],
                           sent=dict(title=r[5][:250], published=r[3], excerpt=r[6][:480])) for r in rows}


def latest(items):
    """The report the reviewer picks for each event: newest, then lowest article id."""
    best = {}
    for key, item in sorted(items.items()):
        if item['event'] not in best or item['published'] > items[best[item['event']]]['published']:
            best[item['event']] = key
    return best


def event_pairs(reviewer, db, now, codes):
    events = reviewer.recent(Path(db), now)
    chosen = {(c[2], c[3]) for c in reviewer.candidates(events)}
    representative = latest(reports(db))
    known = sorted((e for e in events if representative[e['id']] in codes), key=lambda e: e['id'])
    out = []
    for a, b in itertools.combinations(known, 2):
        similarity = float(a['vector'] @ b['vector'])
        x, y = sorted((representative[a['id']], representative[b['id']]))
        out.append(dict(a=x, b=y, cosine=similarity, coded=coded_label(codes[x], codes[y]), story=codes[x]['story'],
                        reason=shortlist_reason(a, b, similarity, (a['id'], b['id']) in chosen)))
    return out, dict(events=len(events), events_in_scope=len(known), shortlisted=len(chosen))


def capped(rng, rows, size):
    """Random rows, with at most half from one story."""
    rows, taken, used = rng.sample(rows, len(rows)), [], Counter()
    for row in rows:
        if len(taken) < size and (row['coded'] == 'different' or used[row['story']] < size / 2):
            taken.append(row)
            used[row['story']] += row['coded'] != 'different'
    return taken


def draw(pairs, items, codes, seed=56):
    rng = random.Random(seed)
    joined = [dict(a=a, b=b, coded=coded_label(codes[a], codes[b]), story=codes[a]['story'], reason='joined by live matcher')
              for a, b in itertools.combinations(sorted(codes), 2) if items[a]['event'] == items[b]['event']]
    rest = [p for p in pairs if p['reason'] != 'shortlisted']
    strata = [
        ('shortlisted', [p for p in pairs if p['reason'] == 'shortlisted'], 90),
        ('joined', joined, 40),
        ('0.88 and up', [p for p in rest if p['cosine'] >= .88], 15),
        ('0.75 to 0.88', [p for p in rest if .75 <= p['cosine'] < .88], 30),
        ('below 0.75', [p for p in rest if p['cosine'] < .75], 20),
        ('coded related', [p for p in rest if p['coded'] != 'different'], 45),
    ]
    sheet, seen = [], set()
    for name, rows, size in strata:
        for row in capped(rng, [r for r in rows if (r['a'], r['b']) not in seen], size):
            seen.add((row['a'], row['b']))
            sheet.append(dict(row, stratum=name))
    rng.shuffle(sheet)
    # Too few positives turned up, so coded same pairs of any two reports are added. See the first amendment.
    extra = [dict(a=a, b=b, coded='same', story=codes[a]['story'], reason='any two reports', stratum='coded same')
             for a, b in itertools.combinations(sorted(codes), 2)
             if (a, b) not in seen and coded_label(codes[a], codes[b]) == 'same']
    return sheet + capped(random.Random(seed + 1), extra, 40)


def rate(hits, total):
    return dict(hits=hits, of=total, rate=round(hits / total, 3) if total else None)


def classifier_scores(rows):
    """rows: dicts with truth and predicted. Unclear truth is left out here and bounded in score()."""
    clear = [r for r in rows if r['truth'] != 'unclear']
    said = [r for r in clear if r['predicted'] == 'same']
    real = [r for r in clear if r['truth'] == 'same']
    hits = sum(r['truth'] == 'same' for r in said)
    return dict(pairs=len(clear), correct=rate(sum(r['truth'] == r['predicted'] for r in clear), len(clear)),
                same_precision=rate(hits, len(said)), same_recall=rate(hits, len(real)),
                false_merges={k: sum(r['truth'] == k for r in said) for k in ('next-step', 'different')},
                abstained=rate(sum(r['predicted'] == 'unclear' for r in clear), len(clear)),
                confusion={t: {p: sum(r['truth'] == t and r['predicted'] == p for r in rows) for p in LABELS} for t in LABELS})


def joined_labels(items, codes, labels):
    """Labels of the report pairs that the live matcher already holds in one event. The reviewer never sees these."""
    return Counter(labels.get(a + '|' + b, coded_label(codes[a], codes[b]))
                   for a, b in itertools.combinations(sorted(codes), 2) if items[a]['event'] == items[b]['event'])


def shortlist_estimate(pairs, rows, largest):
    """Expected number of offered pairs per (truth, answer), weighting the sampled ones by story size group."""
    inside = lambda r: r['story'] == largest and r['coded'] != 'different'
    total = Counter()
    for group in (True, False):
        offered = sum(p['reason'] == 'shortlisted' and inside(p) == group for p in pairs)
        read = [r for r in rows if r['stratum'] == 'shortlisted' and inside(r) == group]
        for r in read:
            total[r['truth'] + ' answered ' + r['predicted']] += offered / len(read)
    return {k: round(v, 1) for k, v in sorted(total.items())}


def score(pairs, rows, items):
    def group(key):
        found = defaultdict(list)
        for row in rows:
            found[key(row)].append(row)
        return {k: classifier_scores(v) for k, v in sorted(found.items())}

    def shortlist(chosen_pairs):
        by = {t: Counter(p['reason'] for p in chosen_pairs if p['truth'] == t) for t in LABELS}
        return dict(same_recall=rate(by['same']['shortlisted'], sum(by['same'].values())),
                    offered={t: by[t]['shortlisted'] for t in LABELS}, reasons={t: dict(by[t]) for t in LABELS})

    largest = Counter(p['story'] for p in pairs if p['truth'] in ('same', 'next-step')).most_common(1)[0][0]
    completeness = lambda r: 'short' if min(len(items[r[k]]['excerpt']) for k in 'ab') < SHORT else 'full'
    origin = lambda r: 'both from RSS' if min(items[r[k]]['stored'] for k in 'ab') >= RSS_SINCE else 'one or both crawled'
    noise = lambda r: 'page text in excerpt' if any(BOILERPLATE in items[r[k]]['sent']['excerpt'] for k in 'ab') else 'clean'
    publishers = lambda r: 'one publisher' if items[r['a']]['source'] == items[r['b']]['source'] else 'two publishers'
    result = dict(shortlist=shortlist(pairs), shortlist_without_largest=shortlist([p for p in pairs if p['story'] != largest or p['truth'] == 'different']))
    if rows and all('predicted' in r for r in rows):
        predicted = {(r['a'], r['b']): r['predicted'] for r in rows}
        same = [p for p in pairs if p['truth'] == 'same']
        result['end_to_end'] = rate(sum(p['reason'] == 'shortlisted' and predicted.get((p['a'], p['b'])) == 'same' for p in same), len(same))
        result['end_to_end_unread'] = sum(p['reason'] == 'shortlisted' and (p['a'], p['b']) not in predicted for p in same)
        steps = defaultdict(list)
        for r in rows:
            if r['truth'] == 'next-step':
                steps[('largest story' if r['story'] == largest else 'other stories') + ', ' + completeness(r)].append(r['predicted'] == 'same')
        result.update(largest_story_pairs=sum(r['story'] == largest and r['truth'] != 'different' for r in rows),
                      shortlist_estimate=shortlist_estimate(pairs, rows, largest),
                      next_step_called_same={k: rate(sum(v), len(v)) for k, v in sorted(steps.items())},
                      classifier=classifier_scores(rows),
                      without_largest=classifier_scores([r for r in rows if r['story'] != largest or r['truth'] == 'different']),
                      unclear_as_same=classifier_scores([dict(r, truth='same' if r['truth'] == 'unclear' else r['truth']) for r in rows]),
                      unclear_as_next_step=classifier_scores([dict(r, truth='next-step' if r['truth'] == 'unclear' else r['truth']) for r in rows]),
                      by_stratum=group(lambda r: r['stratum']), by_completeness=group(completeness), by_publishers=group(publishers),
                      by_origin=group(origin), by_noise=group(noise),
                      by_publisher={s: classifier_scores([r for r in rows if s in (items[r['a']]['source'], items[r['b']]['source'])])
                                    for s in sorted({items[r[k]]['source'] for r in rows for k in 'ab'})})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=('draw', 'classify', 'score'))
    parser.add_argument('--db', type=Path, required=True, help='a copy of events.db')
    parser.add_argument('--work', type=Path, required=True, help='private folder outside Git: codes.json, sheet.json, labels.json, ...')
    parser.add_argument('--now', type=datetime.fromisoformat, default='2026-12-29T02:20:00+00:00')
    parser.add_argument('--reviewer', type=Path, default=Path(__file__).parents[1] / 'shadow_review' / 'review.py')
    parser.add_argument('--port', type=int, default=11449)
    args = parser.parse_args()
    reviewer, items, work = load_reviewer(args.reviewer), reports(args.db), args.work
    codes = json.loads((work / 'codes.json').read_text())
    pairs, population = event_pairs(reviewer, args.db, args.now, codes)
    if args.step == 'draw':
        sheet = draw(pairs, items, codes)
        (work / 'key.json').write_text(json.dumps(sheet))
        (work / 'sheet.json').write_text(json.dumps([[r['a'], r['b']] for r in sheet]))
        print(json.dumps(dict(sheet=len(sheet))))
        return
    sheet = json.loads((work / 'key.json').read_text())
    predictions = work / 'predictions.json'
    done = json.loads(predictions.read_text()) if predictions.exists() else {}
    if args.step == 'classify':
        for row in sheet:
            key = row['a'] + '|' + row['b']
            if key in done:
                continue
            order = sorted((row['a'], row['b']), key=lambda k: (items[k]['event'], k))
            start = time.monotonic()
            label = reviewer.classify([items[k]['sent'] for k in order], args.port)
            done[key] = dict(label=label, seconds=round(time.monotonic() - start, 2))
            predictions.write_text(json.dumps(done))
        return
    labels = json.loads((work / 'labels.json').read_text())  # {"a|b": label}, the final pair labels
    for row in pairs:
        row['truth'] = labels.get(row['a'] + '|' + row['b'], row['coded'])
    for row in sheet:
        key = row['a'] + '|' + row['b']
        row['truth'] = labels[key]
        if key in done:
            row['predicted'] = done[key]['label']
    result = dict(population=dict(population, reports=len(codes), sheet=len(sheet),
                                  sources=Counter(items[k]['source'] for k in codes),
                                  labels=Counter(r['truth'] for r in sheet), strata=Counter(r['stratum'] for r in sheet),
                                  changed_from_coding=sum(r['truth'] != r['coded'] for r in sheet)),
                  joined_by_live_matcher=joined_labels(items, codes, labels),
                  labels_sha256=hashlib.sha256((work / 'labels.json').read_bytes()).hexdigest(), **score(pairs, sheet, items))
    if done:
        result['seconds_per_pair'] = round(sum(d['seconds'] for d in done.values()) / len(done), 2)
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
