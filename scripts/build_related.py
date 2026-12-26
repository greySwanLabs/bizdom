"""Generate and validate three scored Read Next picks for every post."""
import collections
import datetime
import glob
import json
import os
import re
import sys
import yaml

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


def slugify_url(value):
    return str(value).strip().strip('/').split('/')[-1]


def post_date(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return datetime.date.fromisoformat(str(value)[:10])


posts = []
for path in sorted(glob.glob(os.path.join(ROOT, '_posts', '*.md'))):
    raw = open(path, encoding='utf-8-sig').read()
    match = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)$', raw, re.S)
    if not match:
        raise ValueError(f'Missing front matter: {path}')
    meta = yaml.safe_load(match.group(1)) or {}
    body = match.group(2)
    slug = os.path.basename(path)[11:-3]
    further = re.findall(r'^\s*[-*]\s*\[[^]]+\]\((?:https?://(?:www\.)?thebizdom\.in)?/([^/)]+)/?\)', body, re.M)
    posts.append(dict(slug=slug, date=post_date(meta.get('date', os.path.basename(path)[:10])), title=meta['title'],
                      category=meta.get('category', ''), tags=meta.get('tags') or [],
                      manual=[slugify_url(x) for x in (meta.get('read_next') or [])][:3],
                      further=further))

paths = collections.defaultdict(set)
for coll in yaml.safe_load(open(os.path.join(ROOT, '_data', 'collections.yml'), encoding='utf-8')) or []:
    for slug in coll.get('stories') or []:
        paths[slug].add(coll['slug'])

by_slug = {p['slug']: p for p in posts}
usage = collections.Counter()
out = {}


def facets(post):
    era = [t for t in post['tags'] if t in ERAS]
    place = [t for t in post['tags'] if t in PLACES and t not in SCOPE]
    sector = [t for t in post['tags'] if t not in ERAS and t not in PLACES and t not in SCOPE]
    return era, place, sector


def score(post, candidate):
    pe, pp, ps = facets(post)
    qe, qp, qs = facets(candidate)
    value = 5 * bool(paths[post['slug']] & paths[candidate['slug']])
    value += 3 * bool(candidate['slug'] in post['further'])
    value += 3 * len(set(ps) & set(qs))
    value += 2 * len(set(pp) & set(qp))
    value += 2 * (post['category'] == candidate['category'])
    value += len(set(pe) & set(qe))
    return value


def label(post, candidate):
    if paths[post['slug']] & paths[candidate['slug']]:
        return 'Same reading path'
    if candidate['slug'] in post['further']:
        return 'From this story’s reading list'
    pe, pp, ps = facets(post)
    qe, qp, qs = facets(candidate)
    shared_sector = sorted(set(ps) & set(qs))
    shared_place = sorted(set(pp) & set(qp))
    if shared_sector:
        return 'Also about ' + shared_sector[0]
    if shared_place:
        return 'Also in ' + shared_place[0]
    if set(pe) & set(qe):
        return 'Same era'
    return 'More from ' + CATLABEL.get(candidate['category'], candidate['category'])


errors = []
for post in sorted(posts, key=lambda x: x['date'], reverse=True):
    if post['manual']:
        if len(post['manual']) != 3:
            errors.append(f"{post['slug']}: read_next must contain exactly three stories")
        missing = [s for s in post['manual'] if s not in by_slug or s == post['slug']]
        if missing:
            errors.append(f"{post['slug']}: invalid or self read_next: {', '.join(missing)}")
        picks = [by_slug[s] for s in post['manual'] if s in by_slug and s != post['slug']]
        out[post['slug']] = [dict(slug=q['slug'], why='Hand-picked') for q in picks]
        continue
    candidates = []
    for candidate in posts:
        if candidate['slug'] == post['slug'] or usage[candidate['slug']] >= 12:
            continue
        value = score(post, candidate)
        if value <= 0:
            continue
        difference = abs((candidate['date'] - post['date']).days)
        candidates.append((-value, usage[candidate['slug']], difference, candidate['slug'], candidate))
    candidates.sort(key=lambda item: item[:4])
    picks = [item[4] for item in candidates[:3]]
    if picks and all(q['category'] == post['category'] for q in picks):
        alternative = next((item for item in candidates if item[4]['category'] != post['category'] and -item[0] >= 3), None)
        if alternative:
            picks[-1] = alternative[4]
    for candidate in picks:
        usage[candidate['slug']] += 1
    out[post['slug']] = [dict(slug=q['slug'], why=label(post, q)) for q in picks]

for slug, entries in out.items():
    targets = [entry['slug'] for entry in entries]
    if len(entries) != 3 or len(set(targets)) != 3 or slug in targets:
        errors.append(f'{slug}: expected three distinct, non-self recommendations; got {targets}')
for slug, count in usage.items():
    if count > 12:
        errors.append(f'{slug}: automatic recommendation cap exceeded ({count})')

if errors:
    print('\n'.join(errors), file=sys.stderr)
    raise SystemExit(f'Read Next validation failed: {len(errors)} problem(s)')

with open(os.path.join(ROOT, '_data', 'related.json'), 'w', encoding='utf-8') as handle:
    json.dump(out, handle, indent=1, ensure_ascii=False)
    handle.write('\n')
print(f'Validated {len(out)} stories; each has three distinct Read Next cards.')
print('Most-used automatic picks:', usage.most_common(5))
