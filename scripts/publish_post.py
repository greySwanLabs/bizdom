"""One-command publication workflow for TheBizdom longform stories.

Usage (run from the repo root):
    python scripts/publish_post.py --input path/to/story.md --cover path/to/cover.jpg \
        --config path/to/meta.json

Or pass flags directly:
    python scripts/publish_post.py --input story.txt --title "Title" --category founders \
        --era licence-raj --tags "Licence Raj,Pharma & Healthcare,Bombay" --date 24-12-2025

What it does automatically:
1. Parses .md (with or without YAML front matter) or .txt input.
   - Drops stray standalone metadata lines ("Category: ...", "Tags: ...", "Era: ...", "Date: ...").
   - Converts bare subheading lines into `## ` Markdown headings (needed by the TOC and infographics).
   - Links earlier stories via config `links` ({exact phrase: full URL}) without double-linking.
   - Appends `## Further reading` from `further_reading` slugs.
   - Adds pull quotes from `pull_quotes` ([{before: h2-slug, text: ...}]) using `_includes/pull.html`.
2. Cover image (1600x900 JPG saved to assets/img/uploads/<slug>.jpg):
   - With `--cover`: places artwork on a black-to-charcoal radial background with feathered edges,
     a crimson theBizdom masthead badge and serif title (use `--cover-mode plain` to only resize/crop).
   - Without `--cover`: generates a masthead cover on the same black-grey background with title,
     subtitle and an understated geometric motif.
3. Infographics (`infographics` in config): renders landscape (1600x900) and tall (1080x1350)
   graphics in the cream/crimson theBizdom style. Each spec:
     {before: "<h2-slug>", kind: "timeline"|"bars", heading: "...", subtitle: "...",
      items: [...], callout: {value, label}, source: "...", caption: "...", alt: "...", name: "optional"}
   - timeline items: {year, title, text}
   - bars items: {label, value (number), display (optional string)}
   If `image`/`tall` are already given in a spec, no rendering happens and paths are used as-is.
4. Story metadata & blocks:
   - SEO `description` (<=160 chars), `subtitle`, `cover_alt`, `image`, `optimized_image`.
   - `main_era`, `eras_covered` (inferred from 4-digit years in body when omitted), `business_houses`,
     `communities`, `business_types` (snapped to canonical spellings), `regions` (snapped).
   - `key_facts`, `quiz`, `questions` (up to 3 Ask the Archive prompts), `sources`, `read_next`
     (3 hand-picked slugs, or auto-picked by tag/category overlap when omitted).
5. Rebuilds `assets/js/bizdom-knowledge.json` (Ask the Archive index) from ALL `_posts/*.md`,
   then runs `build_responsive_images.py`, `build_related.py`, `build_taxonomy.py`,
   and `validate_story_data.py` (skip with `--skip-build`).
6. Writes a promo draft (`--promo-out`, default `<slug>-promo.md` beside config or cwd) and prints
   a JSON summary with the live URL, share links (WhatsApp, LinkedIn), Read Next titles/URLs and More On links.

Does NOT git add/commit/push. Stage explicit paths only (never `git add -A`; ignore `techcat2.html`).
"""
import argparse
import datetime
import glob
import json
import math
import os
import random
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
UPLOADS = ROOT / "assets" / "img" / "uploads"

CRIMSON = (190, 22, 29)
CREAM_BG = (247, 244, 237)
CREAM_TEXT = (246, 241, 230)
INK = (28, 28, 30)
MUTED = (102, 100, 95)
GOLD = (214, 180, 106)

ERA_MAP = {
    "licence-raj": ("Licence Raj", "Licence Raj (1947-1991)", (1947, 1991)),
    "pre-1947": ("Pre-1947", "Crown & Swadeshi (1858-1918)", (1858, 1947)),
    "lpg-era": ("LPG era", "LPG (1991-2010)", (1991, 2010)),
    "current-era": ("Current era", "Current (2010-)", (2010, 2099)),
}
ERA_ORDER = [
    ("Before 1757", 0, 1756),
    ("Company Raj (1757-1857)", 1757, 1857),
    ("Crown & Swadeshi (1858-1918)", 1858, 1918),
    ("War & Freedom (1919-1947)", 1919, 1947),
    ("Licence Raj (1947-1991)", 1947, 1991),
    ("LPG (1991-2010)", 1991, 2010),
    ("Current (2010-)", 2010, 2099),
]

REGION_ALIASES = {
    "bombay": "Maharashtra", "mumbai": "Maharashtra", "pune": "Maharashtra", "maharashtra": "Maharashtra",
    "indore": "Madhya Pradesh & Chhattisgarh", "bhopal": "Madhya Pradesh & Chhattisgarh", "mp": "Madhya Pradesh & Chhattisgarh", "madhya pradesh": "Madhya Pradesh & Chhattisgarh", "madhya pradesh & chhattisgarh": "Madhya Pradesh & Chhattisgarh", "chhattisgarh": "Madhya Pradesh & Chhattisgarh", "raipur": "Madhya Pradesh & Chhattisgarh", "durg": "Madhya Pradesh & Chhattisgarh",
    "calcutta": "Kolkata & Bengal", "kolkata": "Kolkata & Bengal", "bengal": "Kolkata & Bengal", "west bengal": "Kolkata & Bengal",
    "delhi": "Delhi NCR", "new delhi": "Delhi NCR", "ncr": "Delhi NCR", "gurgaon": "Delhi NCR", "gurugram": "Delhi NCR", "noida": "Delhi NCR",
    "madras": "Tamil Nadu", "chennai": "Tamil Nadu", "tamilnadu": "Tamil Nadu", "tamil nadu": "Tamil Nadu",
    "bangalore": "Karnataka", "bengaluru": "Karnataka", "karnataka": "Karnataka", "udupi": "Karnataka", "udipi": "Karnataka",
    "hyderabad": "Telangana", "secunderabad": "Telangana", "telangana": "Telangana",
    "bihar": "Bihar & Jharkhand", "patna": "Bihar & Jharkhand", "jharkhand": "Bihar & Jharkhand", "jamshedpur": "Jharkhand",
    "up": "Uttar Pradesh", "uttar pradesh": "Uttar Pradesh", "kanpur": "Uttar Pradesh", "lucknow": "Uttar Pradesh", "aligarh": "Uttar Pradesh",
    "gujarat": "Gujarat", "ahmedabad": "Gujarat", "surat": "Gujarat", "rajkot": "Gujarat", "jamnagar": "Gujarat", "vadodara": "Gujarat",
    "punjab": "Punjab", "ludhiana": "Punjab", "amritsar": "Punjab",
    "rajasthan": "Rajasthan", "jaipur": "Rajasthan",
    "kerala": "Kerala", "cochin": "Kerala", "kochi": "Kerala",
    "assam": "Assam", "digboi": "Assam", "margherita": "Assam",
    "goa": "Goa", "odisha": "Odisha", "orissa": "Odisha",
    "global": "Global", "international": "Global", "all india": "All India", "india": "All India",
}

BTYPE_ALIASES = {
    "pharma": "Pharma & Healthcare", "pharma & healthcare": "Pharma & Healthcare", "healthcare": "Pharma & Healthcare", "health": "Pharma & Healthcare",
    "finance": "Banking & Finance", "banking": "Banking & Finance", "banking & finance": "Banking & Finance",
    "finance & markets": "Capital Markets", "capital markets": "Capital Markets", "markets": "Capital Markets",
    "consumer & retail": "Retail & E-commerce", "retail": "Retail & E-commerce",
    "fmcg": "FMCG & Personal Care", "fmcg & personal care": "FMCG & Personal Care",
    "auto & mobility": "Automobiles", "automobiles": "Automobiles", "automobile": "Automobiles",
    "engineering": "Engineering & Machinery", "engineering & machinery": "Engineering & Machinery",
    "textiles": "Textiles & Apparel", "textiles & apparel": "Textiles & Apparel",
    "food & beverage": "Food & Beverage", "food": "Food & Beverage",
    "media": "Media & Publishing", "publishing & media": "Media & Publishing", "media & publishing": "Media & Publishing",
    "tech": "Telecom & IT", "technology": "Telecom & IT", "telecom": "Telecom & IT", "communication": "Telecom & IT",
    "cinema": "Entertainment & Cinema", "entertainment & cinema": "Entertainment & Cinema",
    "advertising": "Advertising & Brands", "advertising & brands": "Advertising & Brands",
    "policy": "Policy & Regulation", "policy & regulation": "Policy & Regulation",
    "energy": "Energy & Oil", "energy & oil": "Energy & Oil",
    "logistics": "Transport & Logistics", "transport & logistics": "Transport & Logistics",
    "steel": "Steel, Metals & Mining", "steel, metals & mining": "Steel, Metals & Mining",
    "aviation": "Aviation", "airlines": "Aviation", "chemicals": "Chemicals & Paints", "chemicals & paints": "Chemicals & Paints",
    "footwear & leather": "Footwear & Leather", "footwear": "Footwear & Leather", "words & ideas": "Words & Ideas",
}


STORY_TAG_ALIASES = {
    "agriculture & plantations": "Agriculture", "army": "Defence",
    "bengal renaissance": "Bengal", "kolkata & bengal": "Bengal",
    "capital markets": "Finance & Markets", "finance": "Finance & Markets",
    "confectionery": "Food & Beverage", "milk": "Food & Beverage", "liquor": "Food & Beverage",
    "consumer durables & electronics": "Consumer & Retail", "crafts & small industry": "Manufacturing",
    "culture": "Culture & History", "circus": "Culture & History", "musical instruments": "Culture & History",
    "delhi ncr": "Delhi", "digboi": "Assam", "east africa": "Global",
    "engineering & machinery": "Engineering", "heavy engineering": "Engineering",
    "fmcg & personal care": "FMCG", "newspapers": "Publishing & Media", "oil": "Energy",
    "tech": "Technology", "textiles & apparel": "Textiles",
    "bihar": "North India", "uttar pradesh": "North India", "udupi": "Karnataka",
}
REMOVED_STORY_TAGS = {"bata", "parsi", "tata", "tagore", "merchant houses", "kota", "indore"}


def slugify(text):
    text = re.sub(r"[^\w\s-]", "", text.lower(), flags=re.UNICODE).encode("ascii", "ignore").decode()
    return re.sub(r"[-\s]+", "-", text).strip("-")


def heading_id(text):
    return re.sub(r"[^a-z0-9 -]", "", text.lower()).replace(" ", "-")


def font(name, size):
    candidates = {
        "serif_bold": ["georgiab.ttf", "Georgia Bold"],
        "serif": ["georgia.ttf", "Georgia"],
        "sans_bold": ["arialbd.ttf", "DejaVuSans-Bold.ttf"],
        "sans": ["arial.ttf", "DejaVuSans.ttf"],
    }[name]
    for cand in candidates:
        p = Path("C:/Windows/Fonts") / cand
        if p.exists():
            return ImageFont.truetype(str(p), size)
        try:
            return ImageFont.truetype(cand, size)
        except OSError:
            pass
    return ImageFont.load_default()


def wrap_px(draw, text, fnt, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=fnt) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_badge(draw, x, y, scale=1.0):
    f = font("serif_bold", int(38 * scale))
    tw = draw.textlength("theBizdom", font=f)
    w, h = int(tw + 68 * scale), int(68 * scale)
    draw.rounded_rectangle([x, y, x + w, y + h], radius=int(4 * scale), fill=CRIMSON)
    draw.text((x + 34 * scale, y + (h - 44 * scale) / 2 - 2 * scale), "theBizdom", font=f, fill=(255, 255, 255))
    return w, h


def dark_background(w=1600, h=900):
    """Black-to-charcoal radial vignette matching the reference cover artwork."""
    small_w, small_h = w // 4, h // 4
    im = Image.new("RGB", (small_w, small_h))
    px = im.load()
    cx, cy = small_w * 0.72, small_h * 0.46
    maxd = math.hypot(max(cx, small_w - cx), max(cy, small_h - cy))
    for yy in range(small_h):
        for xx in range(small_w):
            d = min(1.0, math.hypot(xx - cx, yy - cy) / maxd)
            v = int(64 * (1 - d) ** 1.5 + 8)
            px[xx, yy] = (v, v, min(255, v + 2))
    return im.resize((w, h), Image.Resampling.BICUBIC)


def feather_paste(bg, art, box):
    x, y, w, h = box
    art = ImageOps.fit(art.convert("RGB"), (w, h), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", (w, h), 255)
    md = ImageDraw.Draw(mask)
    edge = int(min(w, h) * 0.22)
    for i in range(edge):
        alpha = int(255 * (i / edge) ** 1.6)
        md.rectangle([i, i, w - 1 - i, h - 1 - i], outline=alpha)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=edge * 0.35))
    bg.paste(art, (x, y), mask)


def build_cover(slug, title, subtitle, cover_path=None, mode="auto", out_path=None):
    W, H = 1600, 900
    bg = dark_background(W, H)
    draw = ImageDraw.Draw(bg)

    if cover_path and mode != "plain":
        art = Image.open(cover_path)
        # Portrait artwork goes on the right; its dark background blends into ours.
        aw = 760 if art.width >= art.height else 700
        ah = 860
        feather_paste(bg, art, (W - aw - 20, (H - ah) // 2, aw, ah))
        # Left-to-right dark gradient so text area stays clean and seams vanish.
        grad = Image.new("L", (1000, H), 0)
        gd = ImageDraw.Draw(grad)
        for x in range(1000):
            a = int(255 * max(0.0, 1 - x / 980) ** 1.3)
            gd.line([(x, 0), (x, H)], fill=a)
        overlay = dark_background(W, H).crop((0, 0, 1000, H))
        bg.paste(overlay, (0, 0), grad)
        draw = ImageDraw.Draw(bg)
    elif not cover_path:
        # Understated archival motif on the right: rising bars and concentric rings in muted gold.
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        for r in (150, 230, 315, 405):
            od.ellipse([1180 - r, 430 - r, 1180 + r, 430 + r], outline=(214, 180, 106, 34), width=2)
        heights = [110, 190, 165, 290, 360, 470]
        for i, bh in enumerate(heights):
            x0 = 960 + i * 78
            col = (190, 22, 29, 210) if i == len(heights) - 1 else (214, 180, 106, 55)
            od.rectangle([x0, 770 - bh, x0 + 48, 770], fill=col)
        bg = Image.alpha_composite(bg.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(bg)

    if mode == "plain" and cover_path:
        img = ImageOps.fit(Image.open(cover_path).convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
        out_path = out_path or UPLOADS / f"{slug}.jpg"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(out_path, "JPEG", quality=90)
        return "/" + str(out_path.relative_to(ROOT)).replace("\\", "/")

    draw_badge(draw, 72, 68, scale=1.0)
    # Fit title between 3 and 5 lines in the left 840px.
    size = 82
    while size >= 48:
        tf = font("serif_bold", size)
        lines = wrap_px(draw, title, tf, 830 if cover_path else 900)
        if len(lines) <= 4 and len(lines) * int(size * 1.14) <= 520:
            break
        size -= 3
    y = 210
    line_h = int(size * 1.14)
    for ln in lines:
        draw.text((72, y), ln, font=tf, fill=CREAM_TEXT)
        y += line_h
    if subtitle:
        sf = font("serif", 29)
        sy = max(y + 26, 640 if len(lines) >= 3 else y + 30)
        for ln in wrap_px(draw, subtitle, sf, 800)[:3]:
            draw.text((72, sy), ln, font=sf, fill=(206, 200, 188))
            sy += 38

    out_path = out_path or UPLOADS / f"{slug}.jpg"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bg.save(out_path, "JPEG", quality=90)
    return "/" + str(out_path.relative_to(ROOT)).replace("\\", "/")


def render_infographic(spec, slug, idx):
    """Render cream/crimson bar or timeline graphic in landscape and tall formats."""
    name = spec.get("name") or f"{slug}-graphic-{idx}"
    heading = spec["heading"]
    subtitle = spec.get("subtitle", "")
    source = spec.get("source", "Source: As given in this story.")
    kind = spec.get("kind", "timeline")
    items = spec.get("items") or spec.get("bars") or []
    callout = spec.get("callout")

    for tall in (False, True):
        W, H = (1080, 1350) if tall else (1600, 900)
        img = Image.new("RGB", (W, H), CREAM_BG)
        d = ImageDraw.Draw(img)
        draw_badge(d, 48 if tall else 56, 46, scale=0.86 if tall else 1.0)

        hy = 152 if tall else 140
        hsize = 50 if tall else 50
        hf = font("serif_bold", hsize)
        hl = wrap_px(d, heading, hf, W - 110)
        for ln in hl[:2]:
            d.text((52, hy), ln, font=hf, fill=INK)
            hy += int(hsize * 1.18)
        if subtitle:
            sf = font("sans", 27 if tall else 26)
            slines = wrap_px(d, subtitle, sf, W - 104)[:2]
            for ln in slines:
                d.text((52, hy + 4), ln, font=sf, fill=MUTED)
                hy += 36
            hy += 10
        top = hy + 24
        d.line([(52, top), (W - 52, top)], fill=(222, 217, 206), width=2)
        top += 34

        bottom_limit = H - 96
        if callout:
            bottom_limit -= 150 if not tall else 170

        if kind == "bars":
            label_w = 330 if not tall else 250
            bar_max_w = (W - 110 - label_w - 210) if not tall else (W - 110 - 40)
            max_val = max(float(it["value"]) for it in items) or 1.0
            n = len(items)
            slot = min(110 if not tall else 110, (bottom_limit - top) // max(1, n))
            y = top + 6
            lf = font("sans_bold", 28 if not tall else 26)
            vf = font("sans_bold", 29 if not tall else 28)
            tall_step = max(112, min(178, (bottom_limit - top - 10) // max(1, n)))
            for it in items:
                val = float(it["value"])
                disp = str(it.get("display", it["value"]))
                if tall:
                    d.text((56, y), it["label"], font=lf, fill=INK)
                    dw = d.textlength(disp, font=vf)
                    d.text((W - 56 - dw, y), disp, font=vf, fill=CRIMSON)
                    by = y + 44
                    bw = int((W - 112) * (val / max_val))
                    d.rounded_rectangle([56, by, 56 + max(8, bw), by + 26], radius=4, fill=CRIMSON)
                    y += tall_step
                else:
                    # wrap long labels up to 2 lines
                    lines = wrap_px(d, it["label"], lf, label_w)[:2]
                    ly = y + (34 - 20 * (len(lines) - 1))
                    for ln in lines:
                        d.text((56, ly), ln, font=lf, fill=INK)
                        ly += 34
                    bx = 56 + label_w + 16
                    bw = int(bar_max_w * (val / max_val))
                    d.rounded_rectangle([bx, y + 10, bx + max(10, bw), y + 62], radius=5, fill=CRIMSON)
                    d.text((bx + max(10, bw) + 18, y + 15), disp, font=vf, fill=CRIMSON)
                    y += slot
        elif kind == "cards":
            cards = items
            n_cards = max(1, len(cards))
            cols = 3 if not tall else 1
            gap = 30
            area_w = W - 104
            cw = (area_w - gap * (cols - 1)) // cols
            if tall:
                vgap = 24
                ch = max(180, min(285, (bottom_limit - top - 16 - vgap * (n_cards - 1)) // n_cards))
            else:
                ch = min(500, bottom_limit - top - 36)
            tf = font("serif_bold", 36 if not tall else 36)
            bf = font("sans", 26 if not tall else 28)
            for i, c in enumerate(cards):
                if cols == 3:
                    x, y = 52 + i * (cw + gap), top + 20
                else:
                    x, y = 52, top + 16 + i * (ch + 24)
                h_card = ch
                d.rounded_rectangle([x, y, x + cw, y + h_card], radius=12, fill=(238, 231, 216))
                d.rounded_rectangle([x, y, x + cw, y + 12], radius=4, fill=CRIMSON)
                by = y + 28 if tall else y + 40
                badge = str(c.get("year") or c.get("badge") or f"Route {i+1}")
                yf = font("sans_bold", 23 if tall else 24)
                bw = d.textlength(badge, font=yf) + 36
                d.rounded_rectangle([x + 28, by, x + 28 + bw, by + 44], radius=5, fill=CRIMSON)
                d.text((x + 46, by + 8), badge, font=yf, fill=(255, 255, 255))
                ty = by + 62
                for ln in wrap_px(d, c["title"], tf, cw - 56)[:2]:
                    d.text((x + 28, ty), ln, font=tf, fill=INK)
                    ty += 42
                ty += 10
                for ln in wrap_px(d, c.get("text", ""), bf, cw - 56)[:6 if not tall else 4]:
                    d.text((x + 28, ty), ln, font=bf, fill=(80, 78, 74))
                    ty += 34
        else:
            # Timeline cards with crimson year badges
            cols = 1 if tall else 2
            col_w = (W - 104 - (0 if cols == 1 else 48)) // cols
            rows = math.ceil(len(items) / cols) if cols == 1 else math.ceil(len(items) / 2)
            row_h = min(132, (bottom_limit - top) // max(1, rows))
            tf = font("sans_bold", 30 if not tall else 28)
            bf = font("sans", 25 if not tall else 24)
            yf = font("sans_bold", 29 if not tall else 27)
            for i, it in enumerate(items):
                if cols == 2:
                    col, row = i % 2, i // 2
                else:
                    col, row = 0, i
                x = 52 + col * (col_w + 48)
                y = top + row * row_h
                badge_w = 132
                d.rounded_rectangle([x, y + 2, x + badge_w, y + 56], radius=6, fill=CRIMSON)
                yr = str(it.get("year", ""))
                tw = d.textlength(yr, font=yf)
                d.text((x + (badge_w - tw) / 2, y + 12), yr, font=yf, fill=(255, 255, 255))
                tx = x + badge_w + 22
                avail = col_w - badge_w - 22
                d.text((tx, y + 4), it["title"], font=tf, fill=INK)
                desc_lines = wrap_px(d, it.get("text", ""), bf, avail)[:2]
                dy = y + 50
                for ln in desc_lines:
                    d.text((tx, dy), ln, font=bf, fill=(96, 94, 90))
                    dy += 33
                if row < rows - 1:
                    d.line([(x, y + row_h - 12), (x + col_w, y + row_h - 12)], fill=(224, 219, 208), width=1)

        if callout:
            cy = H - 242
            d.rounded_rectangle([52, cy, W - 52, cy + 126], radius=8, fill=(238, 231, 216))
            cf = font("serif_bold", 48)
            clf = font("sans", 28 if not tall else 26)
            d.text((78, cy + 20), str(callout["value"]), font=cf, fill=CRIMSON)
            lx = 78 + d.textlength(str(callout["value"]), font=cf) + 28
            clines = wrap_px(d, callout["label"], clf, W - 130 - (lx - 78))[:2]
            yy = cy + (26 if len(clines) == 1 else 14)
            for ln in clines:
                d.text((lx, yy), ln, font=clf, fill=INK)
                yy += 36

        d.line([(52, H - 76), (W - 52, H - 76)], fill=(222, 217, 206), width=2)
        sf = font("sans", 23)
        ftr = "thebizdom.in"
        fw = d.textlength(ftr, font=font("sans_bold", 24))
        max_sw = W - 52 - fw - 52 - 40
        src = source
        if d.textlength(src, font=sf) > max_sw:
            while src and d.textlength(src + "...", font=sf) > max_sw:
                src = src[:-1]
            src = src.rsplit(" ", 1)[0].rstrip(" ,;:") + "..." if " " in src else src.rstrip(" ,;:") + "..."
        d.text((52, H - 58), src, font=sf, fill=MUTED)
        d.text((W - 52 - fw, H - 58), ftr, font=font("sans_bold", 24), fill=CRIMSON)

        suffix = "-tall.jpg" if tall else ".jpg"
        out = UPLOADS / f"{name}{suffix}"
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(out, "JPEG", quality=90)


def load_all_posts():
    posts = []
    for p in sorted((ROOT / "_posts").glob("*.md")):
        raw = p.read_text(encoding="utf-8-sig")
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
        if not m:
            continue
        meta = yaml.safe_load(m.group(1)) or {}
        dval = meta.get("date", p.stem[:10])
        if isinstance(dval, datetime.datetime):
            dstr = dval.strftime("%Y-%m-%d")
        elif isinstance(dval, datetime.date):
            dstr = dval.isoformat()
        else:
            dstr = str(dval)[:10]
        posts.append({
            "slug": p.stem[11:],
            "title": str(meta.get("title", p.stem[11:])),
            "url": f"/{p.stem[11:]}/",
            "date": dstr,
            "tags": meta.get("tags") or [],
            "category": meta.get("category", ""),
            "meta": meta,
            "body": m.group(2),
        })
    return posts


def plain_text(md):
    s = re.sub(r"\{%.*?%\}", " ", md, flags=re.S)
    s = re.sub(r"\{\{.*?\}\}", " ", s, flags=re.S)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"(?m)^#{1,6}\s+", "", s)
    s = s.replace("*", "").replace("`", "")
    return re.sub(r"\s+", " ", s).strip()


def update_responsive_images_incremental():
    """Generate WebP variants only for local cover images missing from _data/responsive_images.json.

    Uses the exact naming and quality rules of scripts/build_responsive_images.py without
    re-encoding thousands of already-committed thumbnails on every new post.
    """
    import hashlib
    out_dir = ROOT / "assets" / "img" / "responsive"
    out_dir.mkdir(parents=True, exist_ok=True)
    data_path = ROOT / "_data" / "responsive_images.json"
    mapping = json.loads(data_path.read_text(encoding="utf-8")) if data_path.exists() else {}
    local_images = set()
    for p in (ROOT / "_posts").glob("*.md"):
        raw = p.read_text(encoding="utf-8-sig")
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n", raw, re.S)
        if not m:
            continue
        meta = yaml.safe_load(m.group(1)) or {}
        for field in ("image", "optimized_image", "cover_plain"):
            v = meta.get(field)
            if v and str(v).startswith("/"):
                local_images.add(str(v))
    added = 0
    for source in sorted(local_images):
        if source in mapping:
            continue
        src_path = ROOT / source.lstrip("/")
        if not src_path.exists():
            continue
        with Image.open(src_path) as orig:
            im = ImageOps.exif_transpose(orig)
            w, h = im.size
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "transparency" in im.info else "RGB")
            digest = hashlib.sha1(source.encode()).hexdigest()[:10]
            variants = []
            for tw in (480, 960, 1600):
                aw = min(w, tw)
                if variants and variants[-1]["width"] == aw:
                    continue
                ah = round(h * aw / w)
                resized = im.resize((aw, ah), Image.Resampling.LANCZOS) if aw != w else im
                name = f"{src_path.stem}-{digest}-{tw}.webp"
                dest = out_dir / name
                cap = 60000 if aw <= 480 else 150000
                for q in (78, 60, 45, 32, 24):
                    resized.save(dest, "WEBP", quality=q, method=2)
                    if dest.stat().st_size <= cap:
                        break
                variants.append({"src": "/assets/img/responsive/" + name, "width": aw, "bytes": dest.stat().st_size})
            mapping[source] = {"width": w, "height": h, "variants": variants}
            added += 1
    data_path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Incremental responsive images: added {added} new cover mappings.")


def rebuild_knowledge(posts=None):
    """Delegate to scripts/build_ask_index.py so full text and the question bank stay consistent."""
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_ask_index.py")], cwd=str(ROOT), check=True)
    data = json.loads((ROOT / "assets" / "js" / "bizdom-knowledge.json").read_text(encoding="utf-8"))
    return len(data)


def parse_date(s, time_str="10:00"):
    s = str(s).strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
        try:
            dt = datetime.datetime.strptime(s, fmt)
            return dt.strftime("%Y-%m-%d") + f" {time_str}:00 +0530", dt.strftime("%Y-%m-%d")
        except ValueError:
            pass
    raise ValueError(f"Unrecognised date: {s}")


def clean_body(raw_body, known_slugs):
    lines = raw_body.replace("\r\n", "\n").split("\n")
    out = []
    for ln in lines:
        st = ln.strip()
        if re.match(r"^\*?\s*(Category|Era|Tags|Date)\s*:\s*[^*]{1,140}\*?$", st, re.I):
            continue
        out.append(ln.rstrip())
    text = "\n".join(out).strip("\n")
    # Drop leading title/subtitle block if present (first 1-2 short non-heading lines).
    paras = re.split(r"\n\s*\n", text)
    while paras and paras[0].strip().startswith("#"):
        if paras[0].strip().startswith("## "):
            break
        paras.pop(0)
    converted = []
    for i, block in enumerate(paras):
        st = block.strip()
        # A bare subheading paragraph: single short line, no terminal period, surrounded by paragraphs.
        if (i > 0 and "\n" not in st and 4 < len(st) <= 64 and not st.endswith((".", "?", "!", ":", ","))
                and not st.startswith(("-", "*", "#", ">", "|", "{")) and len(st.split()) <= 10):
            converted.append("## " + st.replace("**", "").strip())
        else:
            converted.append(st)
    body = "\n\n".join(b for b in converted if b)
    # Normalise H3+ to H2 so TOC and infographic anchors behave predictably.
    body = re.sub(r"(?m)^###\s+", "## ", body)
    body = re.sub(r"(?m)^(##\s+)(.+?)$", lambda m: m.group(1) + m.group(2).strip("*").strip(), body)
    # Replace standalone horizontal rules from exports.
    body = re.sub(r"(?m)^\*\*\*\s*$", "", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return body


def apply_links(body, links):
    for phrase, url in (links or {}).items():
        if f"]({url})" in body:
            continue
        pattern = re.compile(r"(?<!\[)" + re.escape(phrase) + r"(?!\]\()", re.UNICODE)
        body = pattern.sub(f"[{phrase}]({url})", body, count=1)
    return body


def pick_read_next(posts, slug, category, tags, exclude=()):
    tset = set(tags)
    scored = []
    for p in posts:
        if p["slug"] == slug or p["slug"] in exclude:
            continue
        overlap = len(tset & set(p["tags"]))
        score = overlap * 3 + (2 if p["category"] == category else 0)
        scored.append((-score, p["date"], p["slug"]))
    scored.sort()
    return [s[2] for s in scored[:3]]


def canonical_list(values, allowed, aliases):
    result = []
    for v in values or []:
        s = str(v).strip()
        mapped = aliases.get(s.lower(), s)
        for a in allowed:
            if a.lower() == mapped.lower():
                mapped = a
                break
        if mapped and mapped not in result:
            result.append(mapped)
    return result


def infer_eras_covered(body, main_era, era_key):
    years = [int(y) for y in re.findall(r"\b(1[789]\d{2}|20\d{2})\b", body)]
    spans = []
    if main_era:
        spans.append(main_era)
    for label, lo, hi in ERA_ORDER:
        if label not in spans and any(lo <= y <= hi for y in years):
            spans.append(label)
    order = [l for l, _, _ in ERA_ORDER]
    spans.sort(key=lambda x: order.index(x) if x in order else 99)
    return spans


def dump_front_matter(meta):
    txt = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=1000)
    txt = re.sub(r"(?m)^date: '(.*)'$", r"date: \1", txt)
    txt = re.sub(r"(?m)^date: \"(.*)\"$", r"date: \1", txt)
    return "---\n" + txt.strip() + "\n---\n\n"


def main():
    ap = argparse.ArgumentParser(description="Publish a TheBizdom story with full Story Atlas & longform blocks.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--cover")
    ap.add_argument("--cover-mode", choices=["auto", "plain"], default="auto")
    ap.add_argument("--config", help="JSON file with rich metadata/blocks")
    ap.add_argument("--title")
    ap.add_argument("--subtitle")
    ap.add_argument("--description")
    ap.add_argument("--slug")
    ap.add_argument("--category")
    ap.add_argument("--era")
    ap.add_argument("--tags", help="Comma-separated tags")
    ap.add_argument("--date")
    ap.add_argument("--time", default="10:00")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--full-image-build", action="store_true", help="Run full build_responsive_images.py instead of incremental update")
    ap.add_argument("--promo-out")
    args = ap.parse_args()

    cfg = {}
    if args.config:
        cfg = json.loads(Path(args.config).read_text(encoding="utf-8-sig"))

    raw = Path(args.input).read_text(encoding="utf-8-sig")
    fm = {}
    body_src = raw
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
    if m:
        fm = yaml.safe_load(m.group(1)) or {}
        body_src = m.group(2)

    merged = dict(fm)
    merged.update({k: v for k, v in cfg.items() if v is not None})

    title = args.title or merged.get("title")
    if not title:
        first = next((l.strip() for l in body_src.splitlines() if l.strip()), "")
        title = first.lstrip("# ").strip("*").strip()
    title = str(title).strip().strip("*")
    slug = args.slug or merged.get("slug") or slugify(title)
    category = (args.category or merged.get("category") or "founders").lower().strip()
    category = {"market": "markets", "brand": "brands", "founder": "founders", "cluster": "clusters"}.get(category, category)
    era_key = (args.era or merged.get("era") or "").lower().strip().replace(" ", "-").replace("_", "-")

    date_str, iso_date = parse_date(args.date or merged.get("date"), args.time or "10:00")

    tags = list(merged.get("tags") or [])
    if args.tags:
        tags = [t.strip().lstrip("#") for t in args.tags.split(",") if t.strip()]
    era_tag = merged.get("era_tag")
    main_era = merged.get("main_era")
    if era_key in ERA_MAP:
        era_tag = era_tag or ERA_MAP[era_key][0]
        main_era = main_era or ERA_MAP[era_key][1]
    if era_tag and era_tag not in tags:
        tags.insert(0, era_tag)
    # Canonicalise merged story tags and drop retired story tags; never emit duplicates.
    clean_tags = []
    for t in tags:
        tl = t.lower().strip()
        if tl in REMOVED_STORY_TAGS:
            continue
        mapped_t = STORY_TAG_ALIASES.get(tl, t)
        if mapped_t not in clean_tags:
            clean_tags.append(mapped_t)
    tags = clean_tags

    posts = load_all_posts()
    by_slug = {p["slug"]: p for p in posts}

    subtitle = args.subtitle or merged.get("subtitle") or ""
    body = clean_body(body_src, by_slug)
    body = apply_links(body, merged.get("links"))

    # Drop leading bare title/subtitle duplicates if still present at the top of the body.
    for _ in range(2):
        parts = body.split("\n\n", 1)
        fp = parts[0].strip().lstrip("# ").strip("*")
        if fp and (fp == title or (subtitle and fp.rstrip(".") == subtitle.rstrip("."))) and len(parts) == 2:
            body = parts[1].lstrip()
        else:
            break
    if not subtitle:
        cand = [p.strip() for p in body_src.split("\n\n") if p.strip()]
        if len(cand) > 1 and len(cand[1]) < 220 and not cand[1].strip().endswith("."):
            subtitle = cand[1].strip().strip("*")
    description = args.description or merged.get("description") or subtitle or plain_text(body)[:157].rsplit(" ", 1)[0] + "."
    if len(description) > 160:
        description = description[:157].rsplit(" ", 1)[0] + "..."

    # Further reading & pull quotes
    further = merged.get("further_reading") or []
    further_slugs = []
    if further and "## Further reading" not in body:
        lines = ["## Further reading", ""]
        for item in further[:5]:
            s = item.strip("/").split("/")[-1] if isinstance(item, str) else item["slug"]
            if s in by_slug:
                t = by_slug[s]["title"]
                lines.append(f"- [{t}](https://www.thebizdom.in/{s}/)")
                further_slugs.append(s)
            elif isinstance(item, dict) and item.get("url"):
                lines.append(f"- [{item['title']}]({item['url']})")
        body = body.rstrip() + "\n\n" + "\n".join(lines) + "\n"

    for pq in merged.get("pull_quotes") or []:
        target = slugify(pq["before"])
        if pq["text"] in body:
            continue
        for hm in re.finditer(r"(?m)^##\s+(.+?)\s*$", body):
            if heading_id(hm.group(1)) == target:
                pos = hm.start()
                safe_text = pq["text"].replace('"', "'")
                body = body[:pos] + '{% include pull.html text="' + safe_text + '" %}\n\n' + body[pos:]
                break

    # Read next
    read_next = merged.get("read_next")
    if read_next:
        read_next = [r.strip("/").split("/")[-1] for r in read_next][:3]
        bad = [r for r in read_next if r not in by_slug or r == slug]
        if len(read_next) != 3 or bad:
            raise SystemExit(f"Invalid read_next slugs: {bad or read_next}")
    else:
        read_next = pick_read_next(posts, slug, category, tags, exclude=further_slugs)
        # Diversify automatic picks across categories
        pool = pick_read_next(posts, slug, category, tags)
        if len(set(by_slug[s]["category"] for s in pool)) == 1:
            alt = [p for p in posts if p["slug"] != slug and p["category"] != category and set(p["tags"]) & set(tags)]
            if alt:
                pool[-1] = sorted(alt, key=lambda p: p["date"], reverse=True)[0]["slug"]
        read_next = pool

    # Infographics
    info_specs = merged.get("infographics") or []
    info_meta = []
    for i, spec in enumerate(info_specs, 1):
        if not spec.get("image") or not spec.get("tall"):
            render_infographic(spec, slug, i)
            name = spec.get("name") or f"{slug}-graphic-{i}"
            spec = dict(spec)
            spec["image"] = f"/assets/img/uploads/{name}.jpg"
            spec["tall"] = f"/assets/img/uploads/{name}-tall.jpg"
        spec.setdefault("alt", spec.get("heading", title))
        spec.setdefault("caption", spec.get("source", "Details from this story."))
        entry = {"before": spec["before"], "image": spec["image"], "tall": spec["tall"],
                 "alt": spec["alt"], "caption": spec["caption"]}
        info_meta.append(entry)

    # Cover
    cover_url = build_cover(slug, merged.get("cover_title") or title, merged.get("cover_subtitle", subtitle),
                            cover_path=args.cover or merged.get("cover"), mode=args.cover_mode)

    all_regions = []
    all_types = []
    for p in posts:
        for r in p["meta"].get("regions") or []:
            if r not in all_regions:
                all_regions.append(r)
        for t in p["meta"].get("business_types") or []:
            if t not in all_types:
                all_types.append(t)
    regions = canonical_list(merged.get("regions"), all_regions, REGION_ALIASES)
    btypes = canonical_list(merged.get("business_types"), all_types, BTYPE_ALIASES)

    meta = {
        "date": date_str,
        "layout": "post",
        "title": title,
        "subtitle": subtitle or description,
        "description": description,
        "image": cover_url,
        "optimized_image": cover_url,
        "category": category,
        "tags": tags,
        "author": merged.get("author", "sidart"),
        "paginate": False,
    }
    if main_era:
        meta["main_era"] = main_era
    meta["eras_covered"] = merged.get("eras_covered") or infer_eras_covered(body, main_era, era_key)
    for key, val in (
        ("business_houses", merged.get("business_houses")),
        ("communities", merged.get("communities")),
        ("business_types", btypes),
        ("regions", regions),
    ):
        if val:
            meta[key] = val
    meta["cover_alt"] = merged.get("cover_alt") or f"{title}, illustrated for TheBizdom"
    if merged.get("key_facts"):
        meta["key_facts"] = merged["key_facts"]
    if info_meta:
        meta["infographics"] = info_meta
    if merged.get("quiz"):
        meta["quiz"] = merged["quiz"]
    _qhead = title.split(':')[0].strip()
    meta["questions"] = (merged.get("questions") or [
        f"What is the story behind {_qhead}?",
        f"What were the key turning points for {_qhead}?",
        f"What drove the rise of {_qhead}?",
    ])[:3]
    meta["read_next"] = read_next
    if merged.get("sources"):
        meta["sources"] = merged["sources"]

    post_path = ROOT / "_posts" / f"{iso_date}-{slug}.md"
    content = dump_front_matter(meta) + body.rstrip() + "\n"

    full_url = f"https://www.thebizdom.in/{slug}/"
    share_text = f"{title} - {description}"
    whatsapp_url = "https://wa.me/?text=" + urllib.parse.quote(f"{share_text} {full_url}")
    linkedin_url = "https://www.linkedin.com/sharing/share-offsite/?url=" + urllib.parse.quote(full_url, safe="")

    more_on = []
    if main_era:
        more_on.append(("Era", main_era, f"https://www.thebizdom.in/tags/#era-detail-{slugify(main_era)}"))
    for h in meta.get("business_houses", []):
        more_on.append(("House", h, f"https://www.thebizdom.in/tags/#house-{slugify(h)}"))
    for bt in meta.get("business_types", []):
        more_on.append(("Business type", bt, f"https://www.thebizdom.in/tags/#type-{slugify(bt)}"))
    for r in meta.get("regions", []):
        more_on.append(("Region", r, f"https://www.thebizdom.in/tags/#region-{slugify(r)}"))

    promo = f"""# Social promo: {title}

URL: {full_url}
Slug: `{slug}`
Post file: `_posts/{post_path.name}`

## WhatsApp
{title}

{subtitle or description}

Read: {full_url}

## LinkedIn
{title}

{description}

{(('Key numbers from the story: ' + '; '.join(f"{k['label']}: {k['value']}" for k in meta.get('key_facts', [])[:3]) + '.')) if meta.get('key_facts') else ''}

Read the full story on TheBizdom: {full_url}

## Short caption (X / Threads)
{subtitle or description}

{full_url}
"""
    promo_path = Path(args.promo_out) if args.promo_out else Path.cwd() / f"{slug}-promo.md"
    promo_path.write_text(promo, encoding="utf-8")

    if not args.dry_run:
        post_path.write_text(content, encoding="utf-8")
        posts = load_all_posts()
        count = rebuild_knowledge(posts)
        print(f"Wrote {post_path.name}; knowledge index now has {count} articles.")
        if not args.skip_build:
            if args.full_image_build:
                subprocess.run([sys.executable, str(ROOT / "scripts" / "build_responsive_images.py")], cwd=str(ROOT), check=True)
            else:
                update_responsive_images_incremental()
            for script in ("build_related.py", "build_taxonomy.py", "validate_story_data.py"):
                print(f"\n>>> python scripts/{script}")
                subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=str(ROOT), check=True)

    summary = {
        "post_file": str(post_path),
        "url": full_url,
        "title": title,
        "description": description,
        "category": category,
        "tags": tags,
        "main_era": main_era,
        "eras_covered": meta["eras_covered"],
        "image": cover_url,
        "read_next": [{"title": by_slug[s]["title"], "url": f"https://www.thebizdom.in/{s}/"} for s in read_next],
        "share": {"whatsapp": whatsapp_url, "linkedin": linkedin_url, "copy": full_url},
        "questions": meta["questions"],
        "more_on": [{"group": g, "label": l, "url": u} for g, l, u in more_on],
        "promo_file": str(promo_path),
    }
    print("\nPUBLISH_SUMMARY_JSON:")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
