"""Validate optional story blocks before Jekyll renders the shared layout."""
from pathlib import Path
import re
import sys
import yaml

ROOT = Path(__file__).resolve().parents[1]
errors = []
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
    body = match.group(2)
    heading_ids = set(re.findall(r"^#{2,3}\s+(.+?)\s*$", body, re.M))
    # Match Jekyll's ordinary GitHub-style heading slug for the supplied ids.
    rendered = raw.lower()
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

if errors:
    print("\n".join(errors), file=sys.stderr)
    raise SystemExit(f"Story-data validation failed: {len(errors)} problem(s)")
print("Story front matter, infographic targets and optional blocks are valid.")
