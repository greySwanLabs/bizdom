"""Build the grouped archive explorer from story front matter.

Legacy tag anchors are retained as canonical ids or empty alias anchors inside the
target entry. No story content is changed.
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

# Business houses renamed or merged in the 31 Dec 2026 taxonomy cleanup.
HOUSE_RENAMES = {
    "Reliance": "Reliance (Ambani)",
    "Hindustan Motors (Birla)": "Birla",
    "Premier (Walchand)": "Walchand",
    "SmithKline Beecham": "GSK (Haleon)",
    "GlaxoSmithKline": "GSK (Haleon)",
    "Haleon": "GSK (Haleon)",
    "Cadila Healthcare": "Zydus (Cadila Healthcare)",
    "Zydus Wellness": "Zydus (Cadila Healthcare)",
    "Siyaram": "Poddar (Siyaram, BKT)",
    "Balkrishna Industries": "Poddar (Siyaram, BKT)",
    "Kalyan / Malabar": "Malabar Gold",
    "Goenka": "Goenka (RPG)",
    "Khaitan": "Khaitan (Radico)",
}

# Old story tags merged into canonical story tags in the same cleanup.
STORY_TAG_MERGES = {
    "Agriculture & Plantations": "Agriculture",
    "Army": "Defence",
    "Bengal Renaissance": "Bengal",
    "Kolkata & Bengal": "Bengal",
    "Capital Markets": "Finance & Markets",
    "Finance": "Finance & Markets",
    "Confectionery": "Food & Beverage",
    "Milk": "Food & Beverage",
    "Liquor": "Food & Beverage",
    "Consumer Durables & Electronics": "Consumer & Retail",
    "Crafts & Small Industry": "Manufacturing",
    "Culture": "Culture & History",
    "Circus": "Culture & History",
    "Musical Instruments": "Culture & History",
    "Delhi NCR": "Delhi",
    "Digboi": "Assam",
    "East Africa": "Global",
    "Engineering & Machinery": "Engineering",
    "Heavy Engineering": "Engineering",
    "FMCG & Personal Care": "FMCG",
    "Newspapers": "Publishing & Media",
    "Oil": "Energy",
    "Tech": "Technology",
    "Textiles & Apparel": "Textiles",
    "Bihar": "North India",
    "Uttar Pradesh": "North India",
    "Udupi": "Karnataka",
}


def slugify(value):
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def liquid_slugify(value):
    # Jekyll/Liquid slugify keeps UTF-8 letters such as e-acute (e.g. house-estée-lauder).
    return re.sub(r"[^\w]+", "-", value.lower(), flags=re.UNICODE).strip("-")


def extra_aliases(prefix, name):
    head = (prefix + "-") if prefix else ""
    uni = head + liquid_slugify(name)
    asc = head + slugify(name)
    return [uni] if uni != asc else []


# (group_id, target_entry_name, [legacy_anchor_ids])
LEGACY_ANCHOR_TARGETS = [
    ("communities", "Hindu Gymkhana", ["house-hindu-gymkhana"]),
    ("communities", "Poona Club", ["house-poona-club"]),
    ("regions", "Madhya Pradesh & Chhattisgarh", ["region-madhya-pradesh"]),
]
for _old_house, _new_house in HOUSE_RENAMES.items():
    LEGACY_ANCHOR_TARGETS.append(("business-houses", _new_house, ["house-" + slugify(_old_house)]))
for _old_st, _new_st in STORY_TAG_MERGES.items():
    LEGACY_ANCHOR_TARGETS.append(("story-tags", _new_st, [slugify(_old_st)]))

legacy_by_entry = defaultdict(list)
for _gid, _name, _anchors in LEGACY_ANCHOR_TARGETS:
    for _a in _anchors:
        if _a not in legacy_by_entry[(_gid, _name)]:
            legacy_by_entry[(_gid, _name)].append(_a)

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
        entry = {
            "name": name,
            "anchor": prefix + "-" + slugify(name),
            "posts": sorted(buckets[name], key=lambda post: post["date"], reverse=True),
        }
        aliases = legacy_by_entry.get((group_id, name), []) + extra_aliases(prefix, name)
        if aliases:
            entry["aliases"] = aliases
        entries.append(entry)
    output.append({"id": group_id, "title": title, "description": description, "entries": entries})

legacy = defaultdict(list)
for post in posts:
    for tag in post["tags"]:
        legacy[tag].append({key: post[key] for key in ("title", "url", "date")})
legacy_entries = []
for name in sorted(legacy, key=str.casefold):
    entry = {
        "name": name,
        "anchor": slugify(name),
        "posts": sorted(legacy[name], key=lambda post: post["date"], reverse=True),
    }
    aliases = legacy_by_entry.get(("story-tags", name), []) + extra_aliases("", name)
    if aliases:
        entry["aliases"] = aliases
    legacy_entries.append(entry)
output.append({
    "id": "story-tags",
    "title": "Story tags",
    "description": "The original tag archive, retained with all existing anchors.",
    "entries": legacy_entries,
})

canonical_ids = {g["id"] for g in output} | {e["anchor"] for g in output for e in g["entries"]}
if len(canonical_ids) != len(output) + sum(len(g["entries"]) for g in output):
    raise ValueError("Duplicate taxonomy group or entry anchors")
alias_ids = []
for group in output:
    for entry in group["entries"]:
        for alias in entry.get("aliases", []):
            if alias in canonical_ids:
                raise ValueError(f"Alias anchor collides with canonical id: {alias} on {entry['name']}")
            alias_ids.append(alias)
if len(alias_ids) != len(set(alias_ids)):
    dupes = sorted({a for a in alias_ids if alias_ids.count(a) > 1})
    raise ValueError(f"Duplicate alias anchors: {dupes}")

path = ROOT / "_data" / "taxonomy.json"
path.write_text(json.dumps({"groups": output}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Stories: {len(posts)}")
for group in output:
    print(f"{group['title']}: {len(group['entries'])}")
print(f"Legacy anchor aliases: {len(alias_ids)}")
print(f"Output: {path}")
