"""Expose existing external Markdown references as optional source metadata.

Only links already present in story bodies are used. Internal links, images and
tracking parameters are excluded. No publication or update dates are invented.
Run from the repository root: python scripts/extract_sources.py
"""
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import json
import re

import yaml

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"(?<!!)\[([^\]]+)\]\((https?://[^)\s]+)(?:\s+[^)]*)?\)")
GENERIC = {"link", "more", "here", "book", "twitter", "source", "read more"}
PUBLISHERS = {
    "doi.org": "DOI",
    "rbi.org.in": "Reserve Bank of India",
    "pib.gov.in": "Press Information Bureau",
    "dot.gov.in": "Department of Telecommunications",
    "mopng.gov.in": "Ministry of Petroleum and Natural Gas",
    "api.parliament.uk": "UK Parliament",
    "nber.org": "National Bureau of Economic Research",
    "bseindia.com": "BSE",
    "twitter.com": "X / Twitter",
    "x.com": "X / Twitter",
    "thegreyswan.substack.com": "TheGreySwan",
    "academic.oup.com": "Oxford Academic",
    "books.google.com": "Google Books",
}


def publisher_for(host):
    if host in PUBLISHERS:
        return PUBLISHERS[host]
    for domain, publisher in PUBLISHERS.items():
        if host.endswith("." + domain):
            return publisher
    if host == "timesofindia.indiatimes.com":
        return "The Times of India"
    name = host.split(":")[0].split(".")
    return " ".join(part.capitalize() for part in name[:-1]) or host


def clean_url(url):
    parsed = urlparse(url)
    query = urlencode([
        (key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
    ])
    return urlunparse(parsed._replace(query=query))


def remove_field(front, field):
    front = re.sub(r"(?ms)^" + re.escape(field) + r":\s*\n(?:[ \t]+.*(?:\n|$))*", "", front)
    return re.sub(r"(?m)^" + re.escape(field) + r":[^\n]*\n?", "", front)


changed = 0
stories = 0
references = 0
for path in sorted((ROOT / "_posts").glob("*.md")):
    raw = path.read_text(encoding="utf-8-sig")
    match = re.match(r"^(---\s*\n)(.*?)(\n---\s*\n)", raw, re.S)
    if not match:
        raise ValueError(f"No front matter: {path}")
    front, body = match.group(2), raw[match.end():]
    meta = yaml.safe_load(front)
    if meta.get("sources"):
        # Preserve any hand-curated sources on subsequent runs.
        continue

    found = []
    seen = set()
    for anchor, original_url in LINK.findall(body):
        parsed = urlparse(original_url)
        host = parsed.netloc.lower().split(":")[0]
        bare_host = host[4:] if host.startswith("www.") else host
        if bare_host == "thebizdom.in" or bare_host.endswith(".thebizdom.in"):
            continue
        url = clean_url(original_url)
        if url in seen:
            continue
        seen.add(url)
        title = re.sub(r"[*_`]", "", anchor).strip()
        publisher = publisher_for(bare_host)
        if title.lower() in GENERIC:
            title = publisher + " reference"
        found.append({"title": title, "publisher": publisher, "url": url})

    cleaned = remove_field(front, "sources")
    if found:
        lines = ["sources:"]
        for source in found:
            lines.extend([
                "  - title: " + json.dumps(source["title"], ensure_ascii=False),
                "    publisher: " + json.dumps(source["publisher"], ensure_ascii=False),
                "    url: " + json.dumps(source["url"], ensure_ascii=False),
            ])
        cleaned = cleaned.rstrip() + "\n" + "\n".join(lines)
        stories += 1
        references += len(found)
    updated_raw = match.group(1) + cleaned + match.group(3) + body
    if updated_raw != raw:
        path.write_text(updated_raw, encoding="utf-8")
        changed += 1

print(f"Stories with existing external references: {stories}")
print(f"Unique references: {references}")
print(f"Files changed: {changed}")
