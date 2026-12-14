"""Combine measurements only when the two runs reference identical inputs."""
import argparse
from collections import Counter
import json
from pathlib import Path
from bench import ROOT, outcome


def agree(a, b):
    return a if a and b and (a['lat'],a['lon']) == (b['lat'],b['lon']) else {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=ROOT/'data/geo-lab')
    folder = parser.parse_args().out
    a,b = [json.loads((folder/f'{name}-context.json').read_text()) for name in ('spacy','gazetteer')]
    if a['inputs'] != b['inputs'] or a['real'].keys()!=b['real'].keys():
        raise ValueError('Different benchmark inputs')
    rows = []
    for x,y in zip(a['labels'],b['labels'],strict=True):
        if x['key']!=y['key']:
            raise ValueError('Label order mismatch')
        p=agree(x['prediction'],y['prediction'])
        rows.append(dict(x,prediction=p,outcome=outcome(x['expected'],p)))
    real={k:agree(v,b['real'][k]) for k,v in a['real'].items()}
    summary=dict(outcomes=dict(Counter(r['outcome'] for r in rows)),mapped=sum(map(bool,real.values())),real_events=len(real))
    print('agreement',summary)
    (folder/'agreement.json').write_text(json.dumps(dict(inputs=a['inputs'],summary=summary,labels=rows,real=real),indent=2))


if __name__=='__main__':
    main()
