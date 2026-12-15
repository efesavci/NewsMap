"""Offline NM-014 location experiments. Never edits the supplied feeds."""
import argparse, hashlib, io, json, math, re, sqlite3, time, unicodedata, zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORD = re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*", re.UNICODE)
CUE = re.compile(r"\b(in|near|outside|across|through|off|at|around|inside|hits?|strikes?|rocks?|floods?|inundates?|devastates?) (?:the )?$", re.I)


def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s.casefold()) if not unicodedata.combining(c))


def catalog(archive, folder):
    countries = {}
    for feature in json.loads((ROOT/'resources/world.json').read_text())['features']:
        p = feature['properties']
        if not isinstance(p.get('label_y'), (int, float)):
            continue
        code = p.get('iso_a2_eh') or p.get('iso_a2')
        if not code or len(code) != 2:
            continue
        for n in (p['name'], p['name_long']):
            countries[n] = (p['name_long'], code, p['label_y'], p['label_x'], 'COUNTRY')
    for alias, code in [('US','US'),('U.S.','US'),('USA','US'),('UK','GB'),('U.K.','GB'),('Türkiye','TR')]:
        match = next((p for p in countries.values() if p[1] == code), None)
        if match:
            countries[alias] = match
    key = hashlib.sha256(archive.read_bytes()).hexdigest()[:16]
    db = sqlite3.connect(folder/f'cities-{key}.db')
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='city'").fetchone():
        def rows():
            with zipfile.ZipFile(archive) as z, z.open('cities500.txt') as f:
                for line in io.TextIOWrapper(f, encoding='utf8'):
                    a = line.rstrip('\n').split('\t')
                    for name in {norm(a[1]), norm(a[2])}:
                        yield name, a[1], a[8], float(a[4]), float(a[5]), int(a[14])
        with db:
            db.execute('BEGIN')
            db.execute('CREATE TABLE city(k,name,cc,lat,lon,pop)')
            db.executemany('INSERT INTO city VALUES(?,?,?,?,?,?)', rows())
            db.execute('CREATE INDEX city_key ON city(k)')
    return countries, db


def representatives(event):
    selected, seen = [], set()
    for a in sorted(event['articles'], key=lambda x:x.get('publishTime', x.get('publishedAt','')), reverse=True):
        if a['source'] in seen:
            continue
        seen.add(a['source'])
        selected.append((a['source'], a['title']+'\n'+(a.get('excerpt') or '')[:500]))
    return selected[:4]


def resolve(name, countries, db, hints):
    if name in countries:
        return countries[name]
    rows = db.execute('SELECT name,cc,lat,lon,pop FROM city WHERE k=? ORDER BY pop DESC', (norm(name),)).fetchall()
    narrowed = [r for r in rows if r[1] in hints]
    rows = narrowed or rows
    if not rows or (len(rows)>1 and rows[0][4] < 5*max(1,rows[1][4])):
        return None
    n,cc,lat,lon,pop = rows[0]
    if not narrowed and pop < 25000:
        return None
    return (n+', '+cc,cc,lat,lon,'CITY')


def predict(articles, annotations, mode, countries, db):
    votes, proof = Counter(), defaultdict(list)
    for source,text in articles:
        mentions = annotations[text]
        hints = {countries[n][1] for n,_,_ in mentions if n in countries}
        best = {}
        for name,pos,place in mentions:
            loc = place or resolve(name,countries,db,hints)
            if not loc:
                continue
            before, after = text[max(0,pos-45):pos], text[pos+len(name):pos+len(name)+36]
            cue = bool(CUE.search(before) or re.match(r" (?:hit by|struck by|floods|earthquake|blast|airport|residents|police|mayor)\b",after,re.I))
            score = 1
            if mode != 'mentions':
                score += 2*(pos < text.index('\n')) + 5*cue + int(loc[4]=='CITY')
                if re.match(r"(?:’s|'s)? (?:says|urges|condemns|warns|accuses|calls on|denies|vows)\b",after,re.I):
                    score -= 5
                if before.casefold().endswith(('from ','against ','according to ')):
                    score -= 2
            if score > best.get(loc,(0,''))[0]:
                best[loc] = (score, text[max(0,pos-42):pos+len(name)+46])
        for loc,(weight,quote) in best.items():
            votes[loc] += weight
            proof[loc].append([source,quote])
    if not votes:
        return {}
    if mode != 'mentions':
        for loc in votes:
            if loc[4]=='CITY' and loc[1] and any(x[4]=='COUNTRY' and x[1]==loc[1] for x in votes):
                votes[loc] += 2
    winner,score = votes.most_common(1)[0]
    runner = max((v for k,v in votes.items() if k!=winner and not
                  (winner[4]=='CITY' and winner[1] and k[4]=='COUNTRY' and k[1]==winner[1])),default=0)
    if mode != 'mentions' and (score < 5 or score-runner < 2):
        return {}
    name,cc,lat,lon,scope = winner
    return dict(location=name,lat=lat,lon=lon,locationScope=scope,points=score,evidence=proof[winner],
                margin=score-runner, sources=len(proof[winner]), countryCode=cc)


def outcome(expected, guess):
    if not expected:
        return 'spurious' if guess else 'correct_abstention'
    if not guess:
        return 'missed'
    a,b = map(math.radians,(expected['lat'], guess['lat']))
    dl = math.radians(expected['lon']-guess['lon'])
    km = 12742*math.asin(min(1,math.sqrt(math.sin((a-b)/2)**2+math.cos(a)*math.cos(b)*math.sin(dl/2)**2)))
    if km <= expected.get('toleranceKm',75):
        return 'correct'
    return 'coarse' if guess['location'] in expected.get('coarseNames',[]) else 'wrong'


def country_codes():
    codes = {}
    for feature in json.loads((ROOT/'resources/world.json').read_text())['features']:
        p = feature['properties']
        for suffix in ('', '_eh'):
            short, long = (p.get('iso_a'+n+suffix) for n in ('2','3'))
            if (short and long and len(short)==2 and len(long)==3
                    and short.isalpha() and long.isalpha()):
                codes[long.upper()] = short.upper()
    return codes


def mordecai_place(entity, codes):
    feature = (entity.get('feature_code') or '').upper()
    if feature.startswith('PCL'):
        scope = 'COUNTRY'
    elif feature.startswith('PPL'):
        scope = 'CITY'
    else:
        scope = 'PLACE'
    code = (entity.get('country_code3') or entity.get('country_code2') or '').upper()
    cc = code if len(code)==2 and code.isalpha() else codes.get(code, '')
    return entity['name'], cc, float(entity['lat']), float(entity['lon']), scope


def annotate(texts,backend):
    if backend=='mordecai':
        from mordecai3 import Geoparser
        docs = Geoparser().geoparse_batch(texts,batch_size=4,chunk_size=32,show_progress=False)
        codes = country_codes()
        results = {}
        for text,doc in zip(texts,docs,strict=True):
            if doc.get('error'):
                raise RuntimeError(doc['error'])
            results[text]=[(text[x['start_char']:x['end_char']],x['start_char'],
                mordecai_place(x, codes))
                for x in doc['geolocated_ents'] if not x.get('no_match') and x.get('score',0)>=0.7]
        return results
    if backend=='spacy':
        import spacy
        nlp=spacy.load('en_core_web_sm',enable=['tok2vec','ner'])
        return {text:[(e.text,e.start_char,None) for e in doc.ents if e.label_ in {'GPE','LOC'}]
                for text,doc in zip(texts,nlp.pipe(texts,batch_size=32),strict=True)}
    return {text:[(text[w.start():end.end()],w.start(),None)
                  for words in [list(WORD.finditer(text))] for i,w in enumerate(words)
                  if w.group()[0].isupper() for end in words[i:i+4]
                  if '\n' not in text[w.start():end.end()]] for text in texts}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--backend',choices=['gazetteer','spacy','mordecai'],required=True)
    parser.add_argument('--fixture',type=Path,default=ROOT/'embeddings-service/benchmarks/nm-011/events.json')
    parser.add_argument('--feed',type=Path)
    parser.add_argument('--archive',type=Path,default=ROOT/'data/geonames-cities500.zip')
    parser.add_argument('--out',type=Path,default=ROOT/'data/geo-lab')
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    countries,db=catalog(args.archive,args.out)
    inputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (args.archive,args.fixture,args.feed,ROOT/'resources/world.json') if p}
    examples=json.loads(args.fixture.read_text())['events']
    if not examples or not any(e.get('location') for e in examples):
        raise ValueError('Provide a labeled geographic fixture, not an unlabeled clustering set')
    if len({e['key'] for e in examples}) != len(examples):
        raise ValueError('Duplicate geographic fixture keys')
    feed=json.loads(args.feed.read_text())['events'] if args.feed else []
    if len({e['id'] for e in feed}) != len(feed):
        raise ValueError('Duplicate private event IDs')
    groups=[representatives(e) for e in examples+feed]
    texts=list(dict.fromkeys(t for group in groups for _,t in group))
    start=time.perf_counter()
    annotations=annotate(texts,args.backend)
    extraction=time.perf_counter()-start
    for mode in ('mentions','context'):
        start=time.perf_counter()
        predictions=[predict(g,annotations,mode,countries,db) for g in groups]
        seconds=time.perf_counter()-start
        rows=[dict(key=e['key'],expected=e.get('location'),prediction=p,outcome=outcome(e.get('location'),p))
              for e,p in zip(examples,predictions)]
        real={e['id']:p for e,p in zip(feed,predictions[len(examples):],strict=True)}
        summary=dict(outcomes=dict(Counter(r['outcome'] for r in rows)), mapped=sum(map(bool,real.values())),
                     real_events=len(real),texts=len(texts),extraction_seconds=round(extraction,3),resolution_seconds=round(seconds,3))
        print(args.backend,mode,summary,flush=True)
        (args.out/f'{args.backend}-{mode}.json').write_text(json.dumps(dict(inputs=inputs,summary=summary,labels=rows,real=real),indent=2))
    db.close()


if __name__=='__main__':
    main()
