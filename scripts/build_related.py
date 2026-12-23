"""Generate _data/related.json: scored Read Next picks for every post.

Scoring (build brief 2, stage 1.4):
  same reading path (collections) 5
  each shared sector tag          3
  each shared place tag           2 (India/Global ignored)
  same category                   2
  each shared era tag             1
Cap: a story appears in at most 12 Read Next blocks (manual read_next exempt).
Ties: least-used story first, then closest publish date.
Manual: front-matter `read_next:` list of up to three slugs/URLs always wins.
Labels explain each card: Same reading path / Also about X / Also in X / Same era.

Run after adding posts:  python scripts/build_related.py
"""
import os, re, json, glob, collections, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERAS = ['Pre-1947', 'Licence Raj', 'LPG era', 'Current era']
SCOPE = {'Global', 'India'}
PLACES = {'Bombay', 'Calcutta', 'Madras', 'Delhi', 'Bengal', 'Gujarat', 'Kerala',
          'Karnataka', 'Tamil Nadu', 'TamilNadu', 'Punjab', 'Pune', 'Assam',
          'Uttar Pradesh', 'South India', 'North India', 'Indian Ocean',
          'East Africa', 'Indore', 'Kota', 'Digboi', 'Udupi', 'Goa', 'Sivakasi',
          'Bhiwandi', 'Rajkot', 'Jamnagar', 'Ahmedabad', 'Ludhiana', 'Kanpur'}
CATLABEL = {'brands': 'Brands & Battles', 'founders': 'Founders & Houses',
            'clusters': 'Clusters', 'markets': 'Markets', 'tech': 'Tech', 'culture': 'Culture'}

def parse_date(s):
    return datetime.date(*map(int, s.split('-')))

posts = []
for p in sorted(glob.glob(os.path.join(ROOT, '_posts', '*.md'))):
    fn = os.path.basename(p)
    fm = re.match(r'^---\n(.*?)\n---\n', open(p, encoding='utf-8').read(), re.S).group(1)
    title = re.search(r'^title:\s*["\']?(.*?)["\']?\s*$', fm, re.M).group(1)
    cat = re.search(r'^category:\s*(.*)$', fm, re.M).group(1).strip().strip('"')
    tb = re.search(r'^tags:\s*\n((?:  - .*\n)+)', fm, re.M)
    tags = [l.strip()[2:].strip().strip('"') for l in tb.group(1).splitlines()] if tb else []
    rn = re.search(r'^read_next:\s*\n((?:  - .*\n)+)', fm, re.M)
    manual = [l.strip()[2:].strip().strip('"').strip('/').split('/')[-1] for l in rn.group(1).splitlines()][:3] if rn else []
    posts.append(dict(slug=fn[11:-3], date=parse_date(fn[:10]), title=title,
                      category=cat, tags=tags, manual=manual))

paths = collections.defaultdict(set)
colls = yaml_safe = None
coll_text = open(os.path.join(ROOT, '_data', 'collections.yml'), encoding='utf-8').read()
cur = None
for line in coll_text.splitlines():
    m = re.match(r'- slug:\s*(\S+)', line)
    if m:
        cur = m.group(1)
        continue
    m = re.match(r'\s+- ([a-z0-9-]+)\s*$', line)
    if m and cur:
        paths[m.group(1)].add(cur)

by_slug = {p['slug']: p for p in posts}
usage = collections.Counter()
out = {}

def facets(p):
    era = [t for t in p['tags'] if t in ERAS]
    place = [t for t in p['tags'] if t in PLACES and t not in SCOPE]
    sector = [t for t in p['tags'] if t not in ERAS and t not in PLACES and t not in SCOPE]
    return era, place, sector

def score(p, q):
    pe, pp, ps = facets(p)
    qe, qp, qs = facets(q)
    s = 0
    if paths[p['slug']] & paths[q['slug']]:
        s += 5
    s += 3 * len(set(ps) & set(qs))
    s += 2 * len(set(pp) & set(qp))
    if p['category'] == q['category']:
        s += 2
    s += len(set(pe) & set(qe))
    return s

def label(p, q):
    if paths[p['slug']] & paths[q['slug']]:
        return 'Same reading path'
    pe, pp, ps = facets(p)
    qe, qp, qs = facets(q)
    shared_s = sorted(set(ps) & set(qs))
    shared_p = sorted(set(pp) & set(qp))
    if shared_s:
        return 'Also about ' + shared_s[0]
    if shared_p:
        return 'Also in ' + shared_p[0]
    if set(pe) & set(qe):
        return 'Same era'
    return 'More from ' + CATLABEL.get(q['category'], q['category'])

for p in sorted(posts, key=lambda x: x['date'], reverse=True):
    if p['manual']:
        picks = [by_slug[s] for s in p['manual'] if s in by_slug and s != p['slug']]
        out[p['slug']] = [dict(slug=q['slug'], why='Hand-picked') for q in picks]
        continue
    cands = []
    for q in posts:
        if q['slug'] == p['slug'] or usage[q['slug']] >= 12:
            continue
        s = score(p, q)
        if s <= 0:
            continue
        diff = abs((q['date'] - p['date']).days)
        cands.append((-s, usage[q['slug']], diff, q['slug'], q))
    cands.sort(key=lambda t: t[:4])
    picks = [c[4] for c in cands[:3]]
    # at least one card from a different category if it scores 3+
    if picks and all(q['category'] == p['category'] for q in picks):
        alt = next((c for c in cands if c[4]['category'] != p['category'] and -c[0] >= 3), None)
        if alt:
            picks[-1] = alt[4]
    if len(picks) < 3:
        for c in cands:
            if len(picks) >= 3:
                break
            if c[4] not in picks:
                picks.append(c[4])
    for q in picks:
        usage[q['slug']] += 1
    out[p['slug']] = [dict(slug=q['slug'], why=label(p, q)) for q in picks]

dest = os.path.join(ROOT, '_data', 'related.json')
json.dump(out, open(dest, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)

# Build report
over = {k: v for k, v in usage.items() if v > 12}
print('posts:', len(out), '| over cap:', over)
print('top used:', usage.most_common(5))
selfrec = [s for s, v in out.items() if any(e['slug'] == s for e in v)]
print('self recommendations:', selfrec)
empty = [s for s, v in out.items() if len(v) < 3]
print('fewer than 3 cards:', empty)
for probe in ['s-chand-and-the-textbook-publishers-of-delhi', 'how-much-is-a-buttload', 'the-origins-of-icici']:
    print(probe, '->', out.get(probe))
