"""Build the grouped archive explorer from story front matter.

Legacy tag anchors are retained. New classification anchors use explicit
prefixes so they cannot collide with old tags. No story content is changed.
Run: python scripts/build_taxonomy.py
"""
from collections import defaultdict
from pathlib import Path
import json
import re
import unicodedata

import yaml

ROOT = Path(__file__).resolve().parents[1]
ERA_ORDER = [
    "Before 1757", "Company Raj (1757-1857)", "Crown & Swadeshi (1858-1918)",
    "War & Freedom (1919-1947)", "Licence Raj (1947-1991)",
    "LPG (1991-2010)", "Current (2010-)",
]
GROUPS = [
    ("detailed-eras", "Detailed eras", "eras_covered", "era-detail", "Follow stories across the periods they cover."),
    ("business-houses", "Business houses", "business_houses", "house", "Companies, groups and family enterprises connected across the archive."),
    ("communities", "Communities", "communities", "community", "Trading, mercantile and entrepreneurial communities discussed in the stories."),
    ("business-types", "Business types", "business_types", "type", "Industries and forms of enterprise, from banking to textiles."),
    ("regions", "Regions", "regions", "region", "Indian states, cities and international connections."),
]


def slugify(value):
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


posts = []
for path in sorted((ROOT / "_posts").glob("*.md")):
    raw = path.read_text(encoding="utf-8-sig")
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n", raw, re.S)
    if not match:
        raise ValueError(f"No front matter: {path}")
    meta = yaml.safe_load(match.group(1))
    tags = meta.get("tags") or []
    if isinstance(tags, str):
        tags = [tags]
    posts.append({
        "title": meta["title"],
        "url": "/" + path.stem[11:] + "/",
        "date": (meta.get("date") or path.stem[:10]).strftime("%Y-%m-%d") if hasattr(meta.get("date") or path.stem[:10], "strftime") else str(meta.get("date") or path.stem[:10]),
        "tags": tags,
        **{field: meta.get(field) or [] for _, _, field, _, _ in GROUPS},
    })

output = []
for group_id, title, field, prefix, description in GROUPS:
    buckets = defaultdict(list)
    for post in posts:
        values = post[field]
        if isinstance(values, str):
            values = [values]
        for value in values:
            buckets[value].append({key: post[key] for key in ("title", "url", "date")})
    names = list(buckets)
    if field == "eras_covered":
        names.sort(key=lambda value: ERA_ORDER.index(value) if value in ERA_ORDER else len(ERA_ORDER))
    else:
        names.sort(key=str.casefold)
    entries = []
    for name in names:
        entries.append({
            "name": name,
            "anchor": prefix + "-" + slugify(name),
            "posts": sorted(buckets[name], key=lambda post: post["date"], reverse=True),
        })
    output.append({"id": group_id, "title": title, "description": description, "entries": entries})

legacy = defaultdict(list)
for post in posts:
    for tag in post["tags"]:
        legacy[tag].append({key: post[key] for key in ("title", "url", "date")})
legacy_entries = [{
    "name": name,
    "anchor": slugify(name),
    "posts": sorted(legacy[name], key=lambda post: post["date"], reverse=True),
} for name in sorted(legacy, key=str.casefold)]
output.append({
    "id": "story-tags",
    "title": "Story tags",
    "description": "The original tag archive, retained with all existing anchors.",
    "entries": legacy_entries,
})

anchors = [entry["anchor"] for group in output for entry in group["entries"]]
if len(anchors) != len(set(anchors)):
    duplicates = sorted({anchor for anchor in anchors if anchors.count(anchor) > 1})
    raise ValueError(f"Duplicate taxonomy anchors: {duplicates}")

path = ROOT / "_data" / "taxonomy.json"
path.write_text(json.dumps({"groups": output}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Stories: {len(posts)}")
for group in output:
    print(f"{group['title']}: {len(group['entries'])}")
print(f"Output: {path}")
