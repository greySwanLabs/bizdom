"""Localise remote covers and generate committed responsive WebP assets.

Run: python scripts/build_responsive_images.py
Original files remain in place for fallbacks and social sharing metadata.
"""
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
import hashlib
import json
import re
import sys

from PIL import Image, ImageOps
import yaml

ROOT = Path(__file__).resolve().parents[1]
UPLOADS = ROOT / "assets" / "img" / "uploads"
OUTPUT = ROOT / "assets" / "img" / "responsive"
UPLOADS.mkdir(parents=True, exist_ok=True)
OUTPUT.mkdir(parents=True, exist_ok=True)
WIDTHS = (480, 960, 1600)
FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif"}


def load_post(path):
    raw = path.read_text(encoding="utf-8-sig")
    match = re.match(r"^(---\s*\n)(.*?)(\n---\s*\n)", raw, re.S)
    if not match:
        raise ValueError(f"No front matter: {path}")
    return raw, match, yaml.safe_load(match.group(2))


def replace_field(raw, match, field, value):
    front = match.group(2)
    pattern = re.compile(r"(?m)^" + re.escape(field) + r":\s*.*$")
    replacement = field + ": " + json.dumps(value, ensure_ascii=False)
    if not pattern.search(front):
        raise ValueError(f"Missing {field} in {match.string[:80]}")
    front = pattern.sub(replacement, front, count=1)
    return match.group(1) + front + match.group(3) + raw[match.end():]


remote_map = {}
failures = []
for path in sorted((ROOT / "_posts").glob("*.md")):
    raw, match, meta = load_post(path)
    for field in ("image", "optimized_image", "cover_plain"):
        value = meta.get(field)
        if not value or not str(value).startswith(("http://", "https://")):
            continue
        if value not in remote_map:
            try:
                request = Request(value, headers={"User-Agent": "Mozilla/5.0 (compatible; TheBizdom image archiver)"})
                with urlopen(request, timeout=40) as response:
                    data = response.read()
                with Image.open(BytesIO(data)) as probe:
                    extension = FORMATS.get(probe.format, ".jpg")
                digest = hashlib.sha1(value.encode()).hexdigest()[:8]
                destination = UPLOADS / f"{path.stem[11:]}-{digest}{extension}"
                destination.write_bytes(data)
                remote_map[value] = "/assets/img/uploads/" + destination.name
                print("Downloaded", value, "->", destination.name)
            except Exception as error:
                failures.append((path.name, field, value, str(error)))
                print("Download failed:", value, error)
                continue
        if value in remote_map:
            local = remote_map[value]
            raw = replace_field(raw, match, field, local)
            match = re.match(r"^(---\s*\n)(.*?)(\n---\s*\n)", raw, re.S)
            meta[field] = local
    path.write_text(raw, encoding="utf-8")

local_images = set()
for path in sorted((ROOT / "_posts").glob("*.md")):
    _, _, meta = load_post(path)
    for field in ("image", "optimized_image", "cover_plain"):
        value = meta.get(field)
        if value and str(value).startswith("/"):
            local_images.add(str(value))

mapping = {}
for source in sorted(local_images):
    source_path = ROOT / source.lstrip("/")
    if not source_path.exists():
        failures.append(("local", "image", source, "File not found"))
        continue
    try:
        with Image.open(source_path) as original:
            image = ImageOps.exif_transpose(original)
            width, height = image.size
            if image.mode not in ("RGB", "RGBA"):
                image = image.convert("RGBA" if "transparency" in image.info else "RGB")
            digest = hashlib.sha1(source.encode()).hexdigest()[:10]
            variants = []
            for target_width in WIDTHS:
                actual_width = min(width, target_width)
                if variants and variants[-1]["width"] == actual_width:
                    continue
                actual_height = round(height * actual_width / width)
                resized = image.resize((actual_width, actual_height), Image.Resampling.LANCZOS) if actual_width != width else image
                name = f"{source_path.stem}-{digest}-{target_width}.webp"
                destination = OUTPUT / name
                size_cap = 60000 if actual_width <= 480 else 150000
                for quality in (78, 60, 45, 32, 24):
                    resized.save(destination, "WEBP", quality=quality, method=2)
                    if destination.stat().st_size <= size_cap:
                        break
                variants.append({"src": "/assets/img/responsive/" + name, "width": actual_width, "bytes": destination.stat().st_size})
            mapping[source] = {"width": width, "height": height, "variants": variants}
    except Exception as error:
        failures.append(("local", "image", source, str(error)))
        print("Conversion failed:", source, error)

(ROOT / "_data" / "responsive_images.json").write_text(
    json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
(ROOT / "_data" / "image_download_failures.json").write_text(
    json.dumps([
        {"post": post, "field": field, "url": url, "error": error}
        for post, field, url, error in failures
    ], ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(f"Remote URLs localised: {len(remote_map)}")
print(f"Local source images: {len(local_images)}")
print(f"Responsive mappings: {len(mapping)}")
print(f"WebP variants: {sum(len(item['variants']) for item in mapping.values())}")
print(f"Failures: {len(failures)}")

missing_dimensions = []
for path in sorted((ROOT / "_posts").glob("*.md")):
    _, _, meta = load_post(path)
    cover = meta.get("image")
    if not cover or cover not in mapping or not mapping[cover].get("width") or not mapping[cover].get("height"):
        missing_dimensions.append(f"{path.name}: {cover or 'no cover'}")
if missing_dimensions:
    print("Covers without intrinsic dimensions:", *missing_dimensions, sep="\n", file=sys.stderr)
if failures or missing_dimensions:
    raise SystemExit("Responsive image build failed; every cover must exist and have width and height.")
