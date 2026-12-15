"""Generate private, prediction-blind review examples from two context runs."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from compare import agree
from bench import representatives


def sample(feed, a, b, limit):
    if limit < 1:
        raise ValueError('Sample size must be positive')
    if a['inputs'] != b['inputs'] or a['real'].keys() != b['real'].keys():
        raise ValueError('Different benchmark inputs')
    events = {e['id']: e for e in feed}
    if events.keys() != a['real'].keys() or len(events) != len(feed):
        raise ValueError('Private event IDs do not match')
    groups = defaultdict(list)
    for key, x in a['real'].items():
        y = b['real'][key]
        if x and y:
            group = 'agree' if agree(x, y) else 'conflict'
        elif x or y:
            group = 'spacy_only' if x else 'gazetteer_only'
        else:
            group = 'neither'
        groups[group].append(key)

    def rank(key):
        return hashlib.sha256(key.encode()).digest()

    chosen = sorted((key for keys in groups.values()
                     for key in sorted(keys, key=rank)[:limit]), key=rank)
    return ({k:len(v) for k,v in groups.items()},
            [dict(key=k, articles=representatives(events[k]), decision='unreviewed')
             for k in chosen])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--feed', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--per-group', type=int, default=10)
    args = parser.parse_args()
    a,b = [json.loads((args.out/f'{name}-context.json').read_text())
           for name in ('spacy','gazetteer')]
    raw = args.feed.read_bytes()
    if a['inputs'].get(args.feed.name) != hashlib.sha256(raw).hexdigest():
        raise ValueError('Feed checksum mismatch')
    counts,rows = sample(json.loads(raw)['events'],a,b,args.per_group)
    print(counts, len(rows), 'review cases')
    with (args.out/'blind-review.json').open('x') as out:
        json.dump(rows,out,ensure_ascii=False,indent=2)


if __name__ == '__main__':
    main()
