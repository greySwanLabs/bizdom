"""Validate optional story blocks and Part 6 taxonomy rules before Jekyll renders the shared layout."""
from pathlib import Path
import re
import sys
import yaml

ROOT = Path(__file__).resolve().parents[1]
errors = []
warnings = []
source_warnings = []
stories_with_source_link = 0


def _item_has_url(item):
    if isinstance(item, dict):
        return bool(str(item.get("url") or "").strip())
    if isinstance(item, str):
        return item.strip().startswith(("http://", "https://"))
    return False


def _item_has_link(item):
    if _item_has_url(item):
        return True
    if isinstance(item, dict):
        html = str(item.get("html") or "")
        return bool(re.search(r"href=[\"']?https?://", html, re.I))
    if isinstance(item, str):
        return bool(re.search(r"https?://", item))
    return False

approved_path = ROOT / "_data" / "approved_tags.yml"
if not approved_path.is_file():
    raise SystemExit("Missing _data/approved_tags.yml required for Part 6 taxonomy validation")
APPROVED = yaml.safe_load(approved_path.read_text(encoding="utf-8")) or {}
APPROVED_FIELDS = {
    "tags": "story_tags",
    "business_houses": "business_houses",
    "communities": "communities",
    "business_types": "business_types",
    "regions": "regions",
}
BANNED = APPROVED.get("banned") or {}
BROAD_ERAS = set(APPROVED.get("eras") or [])
ERA_TO_BROAD = {
    "Before 1757": "Pre-1947",
    "Company Raj (1757-1857)": "Pre-1947",
    "Crown & Swadeshi (1858-1918)": "Pre-1947",
    "War & Freedom (1919-1947)": "Pre-1947",
    "Licence Raj (1947-1991)": "Licence Raj",
    "LPG (1991-2010)": "LPG era",
    "Current (2010-)": "Current era",
}
VALID_ERAS_FULL = set(APPROVED.get("detailed_eras") or [])

for path in sorted((ROOT / "_posts").glob("*.md")):
    raw = path.read_text(encoding="utf-8-sig")
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
    if not match:
        errors.append(f"{path.name}: invalid front matter")
        continue
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        errors.append(f"{path.name}: {exc}")
        continue
    if not isinstance(meta, dict):
        errors.append(f"{path.name}: front matter is not a mapping")
        continue

    # Part 6 rule 7: required category, era, business type and region; no repeated tags;
    # banned (retired/merged) names fail the build; unlisted new names print a warning.
    category = meta.get("category")
    if category not in (APPROVED.get("categories") or []):
        errors.append(f"{path.name}: missing or invalid category {category!r}")

    tags = meta.get("tags") or []
    if not isinstance(tags, list) or not tags:
        errors.append(f"{path.name}: missing or invalid tags list")
        tags = []

    for field in ("tags", "business_houses", "communities", "business_types", "regions", "eras_covered"):
        vals = meta.get(field)
        if vals is None:
            vals = []
        if isinstance(vals, str):
            vals = [vals]
        if not isinstance(vals, list):
            errors.append(f"{path.name}: {field} must be a list")
            continue
        if len(vals) != len(set(map(str, vals))):
            errors.append(f"{path.name}: repeated tag/value in {field}")
        for v in vals:
            if field in BANNED and v in BANNED[field]:
                errors.append(f"{path.name}: retired or merged {field} value {v!r} is not allowed")
            approved_key = APPROVED_FIELDS.get(field)
            if approved_key and v not in (APPROVED.get(approved_key) or []):
                warnings.append(f"{path.name}: unapproved {field} value {v!r} (add to _data/approved_tags.yml if intentional)")

    era_tags = [t for t in tags if t in BROAD_ERAS]
    main_era = meta.get("main_era")
    expected_broad = ERA_TO_BROAD.get(main_era)
    if len(era_tags) != 1 or era_tags[0] != expected_broad:
        errors.append(f"{path.name}: must have exactly one era tag matching main_era ({main_era!r} -> {expected_broad!r}), found {era_tags}")
    ec_list = meta.get("eras_covered") or []
    if isinstance(ec_list, str):
        ec_list = [ec_list]
    if main_era not in ec_list:
        errors.append(f"{path.name}: main_era {main_era!r} is not listed in eras_covered")
    reg_list = meta.get("regions") or []
    if isinstance(reg_list, str):
        reg_list = [reg_list]
    if "Global" in reg_list and len(reg_list) > 1:
        errors.append(f"{path.name}: region 'Global' must not appear beside named regions")

    for required_field in ("business_types", "regions"):
        rvals = meta.get(required_field) or []
        if isinstance(rvals, str):
            rvals = [rvals]
        if not rvals:
            errors.append(f"{path.name}: missing {required_field}")

    for ev in (meta.get("eras_covered") or []):
        if ev not in VALID_ERAS_FULL:
            errors.append(f"{path.name}: invalid detailed era in eras_covered: {ev!r}")
    if meta.get("main_era") and meta["main_era"] not in VALID_ERAS_FULL:
        errors.append(f"{path.name}: invalid main_era: {meta['main_era']!r}")

    body = match.group(2)
    heading_ids = set(re.findall(r"^#{2,3}\s+(.+?)\s*$", body, re.M))
    # Match Jekyll's ordinary GitHub-style heading slug for the supplied ids.
    for item in meta.get("infographics") or []:
        target = item.get("before", "")
        heading_pattern = re.compile(r"^#{2,3}\s+(.+)$", re.M)
        expected = []
        for heading in heading_pattern.findall(body):
            slug = re.sub(r"[^a-z0-9 -]", "", heading.strip().lower()).replace(" ", "-")
            expected.append(slug)
        if target not in expected:
            errors.append(f"{path.name}: infographic target not found: {target}")
        if target == expected[0] if expected else False:
            errors.append(f"{path.name}: infographic may not precede the first heading: {target}")
        for field in ("image", "tall"):
            source = item.get(field)
            if source and not (ROOT / source.lstrip("/")).is_file():
                errors.append(f"{path.name}: missing infographic file: {source}")
        for field in ("alt", "caption"):
            if not item.get(field):
                errors.append(f"{path.name}: infographic {target} lacks {field}")
    facts = meta.get("key_facts")
    if facts is not None and (not isinstance(facts, list) or len(facts) == 1):
        errors.append(f"{path.name}: key_facts must contain at least two entries or be omitted")
    quiz = meta.get("quiz")
    if quiz:
        for field in ("question", "options", "answer", "explanation"):
            if not quiz.get(field):
                errors.append(f"{path.name}: quiz lacks {field}")
        if quiz.get("answer") not in (quiz.get("options") or []):
            errors.append(f"{path.name}: quiz answer is not one of its options")

    # Source checks: warnings only, never fail the build. Inspect sources field only
    # for "as cited in this story" (infographic captions may legitimately use it).
    sources = meta.get("sources")
    if not sources:
        source_warnings.append(f"{path.name}: story has no sources field")
    else:
        if isinstance(sources, list):
            missing_url = sum(1 for item in sources if not _item_has_url(item))
            if missing_url:
                source_warnings.append(f"{path.name}: {missing_url} source(s) with no url field")
            if any(_item_has_link(item) for item in sources):
                stories_with_source_link += 1
        else:
            source_warnings.append(f"{path.name}: sources field is not a list")
            if _item_has_link(sources):
                stories_with_source_link += 1
        sources_dump = yaml.safe_dump(sources, allow_unicode=True) or str(sources)
        if re.search(r"as cited in this story", sources_dump, re.I):
            source_warnings.append(f"{path.name}: sources field contains 'as cited in this story'")

for w in warnings:
    print("TAXONOMY WARNING: " + w, file=sys.stderr)

for w in source_warnings:
    print("SOURCE WARNING: " + w, file=sys.stderr)

if errors:
    print("\n".join(errors), file=sys.stderr)
    raise SystemExit(f"Story-data validation failed: {len(errors)} problem(s)")
print(f"Story front matter, taxonomy rules and optional blocks are valid ({len(warnings)} taxonomy warning(s)).")
print(f"Stories with at least one source link: {stories_with_source_link}")
