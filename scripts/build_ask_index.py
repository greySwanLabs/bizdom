"""Build the Ask the Archive index and question bank from all posts at build time.

Outputs:
1. assets/js/bizdom-knowledge.json  - full plain text (paragraphs preserved, not truncated
   at 2400 chars), tags, category, description, key facts and indexed questions per post.
2. _data/ask_questions.json        - URL -> top 3 specific questions for story Ask buttons.
3. assets/js/ask-questions.json    - small client file for rotating starter chips and
   typeahead question suggestions across the whole archive.
"""
from pathlib import Path
from collections import Counter
import json
import math
import re

import yaml

ROOT = Path(__file__).resolve().parents[1]

STOP = set("""The This That These Those It Its In On At For From With By As To And Or But Of A An When After Before During While Under Over Between Within Without Against Among Through Into Upon About According However Meanwhile Later Today Now First Second Third Fourth One Two Three Four Five Six Seven Eight Nine Ten New Many Most Some Other Another Same Such More Also Even Only Very Just Not All Both Each Every What Which Who Whom How Why Where Is Are Was Were Be Been Being Have Has Had Having Do Does Did Done Can Could Would Should May Might Must Will Shall India Indian Indians British English Global World War Company Companies Limited Ltd Private Corporation Corp Group Group's House Houses Business Businesses Industry Industries Market Markets Brand Brands Story Story's History Founder Founders Year Years Century Decade He His She Her Hers They Their Them Itself Himself Herself Themselves If Then There Here So Because Since Although Though Despite Instead Still Yet Already Just Again Once Finally Eventually Recently Initially Originally Mr Mrs Dr St No Vs Per Etc Made Making Before After Their Fall Rise Origins Origin Forgotten Commercial Man Men Women Person Rival Rivals Fruit Paperback Engineering Pharma Footwear Master Computer Computing Banyan Tower Index Statistics Association Hosiery Germany Lancashire Sea Bubble""".split())
MONTHS_DAYS = set("January February March April May June July August September October November December Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split())
BAD = {w.lower() for w in STOP} | {w.lower() for w in MONTHS_DAYS}
BAD.update("rupees rupee crore crores lakh lakhs million millions billion billions percent rs usd dollar dollars north south east west central northern southern eastern western old".split())
SURNAMES_SKIP = {"singh", "kumar", "lal", "chand", "das"}
LOWER_FIRST = {
    "The", "A", "An", "Before", "After", "From", "Making", "Rise", "Fall",
    "Story", "Origins", "Origin", "How", "Why", "What", "When", "Inside", "Behind",
    "Forgotten", "New", "Old", "India's", "Indian",
}

TOK_RE = re.compile(r"[A-Z][A-Za-z0-9&-]{1,}(?:['’]s)?\b")
PHR_RE = re.compile(r"\b([A-Z][A-Za-z0-9'&-]{1,}(?: [A-Z][A-Za-z0-9'&-]{1,}){1,3})\b")


def strip_poss(t):
    return re.sub(r"['’]s$", "", t)


def plain_paras(body):
    """Return list of clean plain-text paragraphs (Liquid tags, images and markup removed)."""
    out = []
    for block in re.split(r"\n\s*\n", body.replace("\r\n", "\n")):
        t = re.sub(r"\{%.*?%\}|\{\{.*?\}\}", " ", block, flags=re.S)
        t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
        t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
        t = re.sub(r"<[^>]+>", " ", t)
        t = re.sub(r"(?m)^#{1,6}\s+", "", t)
        t = t.replace("*", "").replace("`", "").replace("_", " ")
        t = re.sub(r"\s+", " ", t).strip()
        # drop pure link/marketing footers and empty fragments
        if not t or len(t) < 12:
            continue
        if re.match(r"^(Read more|Share this|Subscribe|Follow us|Also read)\b", t, re.I) and len(t) < 180:
            continue
        out.append(t)
    return out


def head_of(title):
    t = re.sub(r"\s+", " ", str(title)).strip()
    if ":" in t:
        p = t.split(":")[0].strip()
        if re.match(r"^(behind\b|the story of\b)", p, re.I):
            suf = t.split(":", 1)[1].strip()
            if 3 <= len(suf) <= 50:
                return suf
        if 3 <= len(p) <= 45:
            return p
    h = re.split(r"\s+[—–]\s+|\s+-\s+", t)[0]
    if 3 <= len(h) <= 55:
        return h
    return t if len(t) <= 70 else t[:65].rsplit(" ", 1)[0]


def mid_case(p):
    p = p.strip()
    first = p.split(" ", 1)[0]
    if first in LOWER_FIRST and len(p.split()) > 1:
        return first.lower() + p[len(first):]
    return p


def near(text, entity, pattern, window=160):
    if not entity:
        return False
    for m in re.finditer(r"\b" + re.escape(entity) + r"\b", text, re.I):
        seg = text[max(0, m.start() - window): m.end() + window]
        if re.search(pattern, seg, re.I):
            return True
    return False


def looks_person(name):
    ws = name.split()
    if len(ws) not in (2, 3):
        return False
    corp = {
        "bank", "steels", "steel", "motors", "chemicals", "pharma", "industries", "international",
        "enterprises", "textiles", "mills", "oil", "foods", "electronics", "publishers", "books",
        "group", "company", "india", "bharat", "hindustan", "bombay", "madras", "calcutta", "delhi",
        "british", "indian", "movement", "association", "committee", "board", "exchange", "trust", "babies", "talkies", "war", "dream", "families", "brothers", "sons",
        "press", "papers", "news", "times", "corporation", "labs", "laboratories",
    }
    if ws[-1].lower() in corp or any(w.isupper() and len(w) > 2 for w in ws):
        return False
    return True


def build_posts():
    rows = []
    for f in sorted((ROOT / "_posts").glob("*.md")):
        raw = f.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
        if not m:
            continue
        try:
            fm = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError:
            continue
        if fm.get("is_generated") or fm.get("published") is False or fm.get("draft"):
            continue
        fname = f.stem
        dm = re.match(r"^(\d{4}-\d{2}-\d{2})-(.+)$", fname)
        if dm:
            iso_date, slug = dm.group(1), dm.group(2)
        else:
            d = fm.get("date")
            iso_date = d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d or "")[:10]
            slug = fname
        body = m.group(2)
        paras = plain_paras(body)
        bp = " ".join(paras)
        rows.append({
            "file": fname,
            "slug": slug,
            "url": f"/{slug}/",
            "date": iso_date,
            "title": str(fm.get("title") or slug).strip(),
            "cat": str(fm.get("category") or ""),
            "tags": [str(t) for t in (fm.get("tags") or [])],
            "desc": plain_paras(str(fm.get("description") or ""))[0][:500] if fm.get("description") else "",
            "kf": "; ".join(
                f"{k.get('label')}: {k.get('value')}" for k in (fm.get("key_facts") or []) if isinstance(k, dict)
            )[:500],
            "fm": fm,
            "body": body,
            "paras": paras,
            "bp": bp,
        })
    return rows


def compute_df(rows):
    df = Counter()
    for r in rows:
        for w in set(x.lower() for x in re.findall(r"[A-Za-z][A-Za-z'&-]{2,}", r["bp"])):
            df[w] += 1
    # Surname-like tokens: frequent final word of 2-word capitalized person phrases
    sur = Counter()
    for r in rows:
        for m in PHR_RE.finditer(r["bp"]):
            ws = m.group(1).split()
            if len(ws) == 2 and ws[1].lower() not in BAD:
                sur[ws[1].lower()] += 1
    surname_like = {w for w, c in sur.items() if c >= 3}
    return df, surname_like


N_POSTS = 0
DF = Counter()


def clean_entity_list(title, bp, surname_like, topn=10):
    scores = Counter()
    tl_text = title.lower()
    for m in TOK_RE.finditer(bp):
        t = strip_poss(m.group(0))
        tl = t.lower()
        if tl in BAD or tl in SURNAMES_SKIP or len(t) < 3 or re.match(r"^[A-Za-z]-\d", t):
            continue
        idf = math.log((N_POSTS + 1) / (DF.get(tl, 0) + 1)) + 1
        w = idf / 6.0
        if t.isupper() and len(t) >= 3:
            w *= 2.0
        if tl in tl_text:
            w *= 2.5
        scores[t] += w
    for m in PHR_RE.finditer(bp):
        ph = strip_poss(m.group(1).strip())
        ws = ph.split()
        if ws[0].lower() in BAD or ws[-1].lower() in ("road", "street", "avenue", "bank", "market", "in", "on", "at", "to", "for", "by", "with", "from", "as", "and", "or", "of", "the", "is", "was", "were"):
            continue
        if ws[-1] in ("Company", "Limited", "Ltd") and len(ws) > 2:
            ph = " ".join(ws[:-1])
            ws = ph.split()
        idf = math.log((N_POSTS + 1) / (DF.get(ws[-1].lower(), 0) + 1)) + 1
        scores[ph] += idf / 4.0 * 1.6
    ranked = [k for k, v in scores.most_common(120) if v >= 2.5]
    out = []
    for r in ranked:
        rl = r.lower()
        if any(rl in o.lower() for o in out):
            continue
        replaced = False
        for i, o in enumerate(out):
            if len(o.split()) == 1 and o.lower() in [w.lower() for w in r.split()]:
                out[i] = r
                replaced = True
                break
        if replaced:
            continue
        if any(r.split()[0].lower() == o.split()[0].lower() and len(o.split()) > 1 for o in out):
            continue
        out.append(r)
        if len(out) >= topn:
            break
    return out


def cooccur_rival(bp, main_e, candidates, surname_like):
    for c in candidates:
        if not c or c.lower() == main_e.lower():
            continue
        if main_e.lower() in c.lower() or c.lower() in main_e.lower():
            continue
        if c.lower().split()[0] == main_e.lower().split()[0]:
            continue
        # filter surnames standing alone as fake rivals (e.g. 'Keith' from 'Max Keith')
        if len(c.split()) == 1 and c.lower() in surname_like and c not in re.findall(r"\b[A-Z][a-z]+\b", main_e):
            # allow well-known short brand surnames only if they appear >= 6 times
            if len(re.findall(r"\b" + re.escape(c) + r"\b", bp)) < 6:
                continue
        for m in re.finditer(r"\b" + re.escape(c) + r"\b", bp):
            seg = bp[max(0, m.start() - 180): m.end() + 180]
            if not re.search(r"\brival(?:ry|s)?\b|\bcompetitor|\bcompetition|\bcompeting\b|\bcompete[ds]?\b|\bversus\b|\bvs\.?\b", seg, re.I):
                continue
            wide = bp[max(0, m.start() - 450): m.end() + 450]
            if re.search(r"\b" + re.escape(main_e) + r"\b", wide, re.I):
                return c
    return None


def _freq_word(text, phrase):
    if not phrase:
        return 0
    return len(re.findall(r"\b" + re.escape(phrase) + r"\b", text, re.I))


def gen_questions(r, surname_like):
    title, cat, tags, fm, body, bp = r["title"], r["cat"], r["tags"], r["fm"], r["body"], r["bp"]
    head = head_of(title)
    ents = clean_entity_list(title, bp, surname_like, 10)
    qs, uqs = [], []

    for q in (fm.get("questions") or []):
        q = str(q).strip()
        if q and q not in qs:
            qs.append(q)
            uqs.append(q)
    qz = fm.get("quiz")
    if qz and qz.get("question"):
        q0 = qz["question"].strip()
        if q0 not in qs:
            qs.append(q0)
            uqs.append(q0)
    if title.strip().endswith("?") and title.strip() not in qs:
        qs.append(title.strip())
        uqs.append(title.strip())

    is_simple_head = (
        len(head) <= 34 and re.match(r"^[A-Z0-9]", head)
        and not head.lower().startswith(("the ", "how ", "what ", "why ", "before ", "from ", "when ", "a ", "an "))
        and len(head.split()) <= 3
    )
    GENERIC_SUBJ = {"steel", "iron", "coal", "salt", "sugar", "cotton", "cloth", "textile", "textiles", "paper", "soap", "oil"}
    BAD_SUBJ = {"nizam", "licence raj", "license raj", "maharaja", "raja", "delhi", "bombay", "madras", "calcutta", "mumbai", "kolkata", "bengal", "gujarat", "punjab", "kerala", "london"}
    title_ents = [e for e in ents if e.lower() in title.lower() and e.lower() not in BAD_SUBJ and "factory" not in e.lower() and not (len(e.split()) == 1 and e.lower() in GENERIC_SUBJ)]
    clean_h0 = re.sub(r"^The Story of\s+", "", head, flags=re.I).strip()
    stripped_head = re.sub(r"^(?:Before|After|Inside|Behind)\s+", "", clean_h0, flags=re.I).strip()
    stripped_ok = 1 <= len(stripped_head.split()) <= 4 and len(stripped_head) <= 42 and stripped_head.split()[0].lower() not in BAD and stripped_head.lower() not in BAD_SUBJ and "factory" not in stripped_head.lower() and not (len(stripped_head.split()) == 1 and stripped_head.lower() in GENERIC_SUBJ)
    if is_simple_head:
        subj = head
    elif title_ents:
        subj = title_ents[0]
    elif stripped_ok:
        subj = stripped_head
    else:
        subj = ents[0] if ents else head
    # if title itself contains a known person full-name phrase, use it for person prompts
    person_in_title = None
    for e in ents:
        if e.lower() in title.lower() and looks_person(e):
            person_in_title = e
            break
    if person_in_title and not is_simple_head:
        subj = person_in_title
    subj_person = looks_person(subj) or bool(person_in_title and subj == person_in_title)

    clean_head = re.sub(r"^The Story of\s+", "", head, flags=re.I).strip()
    title_toks = []
    for m in re.finditer(r"\b([A-Z][A-Za-z0-9&-]{2,}(?: [A-Z][A-Za-z0-9&-]{1,}){0,2})\b", title):
        tok = m.group(1).strip()
        if tok.lower() in BAD or tok.split()[0].lower() in BAD:
            continue
        if tok not in title_toks and tok.lower() != subj.lower():
            title_toks.append(tok)

    found_by = near(bp, subj, r"(?:founded|established|started|incorporated|set up)\s+by\s+[A-Z]", 200)
    if found_by and not subj_person:
        qs.extend([f"Who founded {subj}?", f"How did {subj} get started?"])
    elif found_by and subj_person:
        qs.append(f"How did {subj} get started?")
    else:
        if near(bp, subj, r"found|establish|start|began|launch|origin|history|brought", 200):
            qs.append(f"How did {subj} get started?")

    yr_pat1 = re.escape(subj) + r"[^.]{0,45}(?:was|were)\s+(?:founded|established|incorporated|set up)\s+in\s+(?:18|19|20)\d{2}"
    yr_pat2 = r"(?:founded|established|incorporated)\s+in\s+(?:18|19|20)\d{2}[^.]{0,40}" + re.escape(subj)
    if not subj_person and (re.search(yr_pat1, bp, re.I) or re.search(yr_pat2, bp, re.I)):
        qs.append(f"When was {subj} founded?")
    elif subj_person and re.search(re.escape(subj) + r"[^.]{0,30}(?:was born|born)\s+in\s+(?:18|19|20)\d{2}", bp, re.I):
        qs.append(f"When was {subj} born?")

    rivals = []
    for c in title_toks + ents:
        rc = cooccur_rival(bp, subj, [c], surname_like)
        if rc and rc not in rivals:
            rivals.append(rc)
        if len(rivals) >= 2:
            break
    if rivals:
        r0 = rivals[0]
        qs.extend([f"How did {subj} compete with {r0}?", f"What was the rivalry between {subj} and {r0}?"])

    if cat == "brands" and not subj_person:
        qs.append(f"How did {subj} build and grow its brand?")
        if near(bp, subj, r"price|pricing|marketing|advertis|distribution|kirana|retail|sales", 220):
            qs.append(f"What made {subj} popular with consumers?")
    elif cat == "clusters":
        qs.append(f"What industries and businesses drive {subj}?")
        qs.append(f"How did {subj} develop as an industrial cluster?")
    elif cat in ("markets", "tech") and not subj_person:
        qs.append(f"What impact did {subj} have on its market?")
    elif cat == "founders" and subj_person:
        qs.append(f"What were the most important business ventures of {subj}?")

    if near(bp, subj, r"decline|losses|sick|bankrupt|wound up|shut down|closed|collapse|struggl", 260) or re.search(r"fall of|decline|collapse|sick|shut|trouble", title, re.I):
        qs.append(f"What challenges and setbacks did {subj} face?")

    tl_tags = " ".join(tags).lower()
    if "licence raj" in tl_tags and near(bp, subj, r"licen[cs]e|FERA|import control|tariff|quota|government|permit", 260):
        qs.append(f"How did Licence Raj rules affect {subj}?")

    bad_head_starts = {"before", "after", "when", "inside", "the", "a", "an", "from", "during", "against"}
    first_head = clean_head.split()[0].lower() if clean_head.split() else ""
    if clean_head.lower() != subj.lower() and not head.lower().startswith(("how ", "why ", "what ")) and first_head not in bad_head_starts:
        qs.append(f"What is the origin of {clean_head}?" if re.search(r"origin|began|started|history", bp[:2500], re.I) else f"What is the story of {clean_head}?")
    qs.append(f"What were the key turning points for {subj}?")

    sec_qs = []
    for e in ents[:5]:
        if e.lower() != subj.lower() and not looks_person(e) and _freq_word(bp, e) >= 3:
            sec_qs.append(f"What is the story of {e}?")

    out, seen = [], set()
    for q in qs + sec_qs:
        q = re.sub(r"\s+", " ", q).strip()
        k = q.lower().rstrip("?.")
        if k not in seen and 10 <= len(q) < 130 and not re.search(r"\b(\w+)\s+\1\b", q, re.I):
            seen.add(k)
            out.append(q)

    uout, useen = [], set()
    for q in out:
        if q in [x for x in qs if x in out] and len(q) < 125 and q.lower() not in useen:
            useen.add(q.lower())
            uout.append(q)

    generic_q = re.compile(r"^(What is the story behind|What were the key turning points for|What drove the rise of)\s", re.I)
    specific_u = [q for q in uout if not generic_q.match(q)]
    generic_u = [q for q in uout if generic_q.match(q)]

    # Enrich posts that otherwise only have generic title questions with recurring named entities from the description
    extra = []
    if len(specific_u) < 3:
        BAD_GEO_LANG = {"england", "britain", "london", "europe", "america", "world", "china", "japan", "france", "germany", "latin", "sanskrit", "greek"}
        desc_pool = []
        for m in PHR_RE.finditer(r["desc"] or ""):
            ph = strip_poss(m.group(1).strip())
            if ph.split()[0].lower() not in BAD and ph.lower() not in BAD_GEO_LANG:
                desc_pool.append(ph)
        for m in TOK_RE.finditer(r["desc"] or ""):
            t = strip_poss(m.group(0))
            if t.lower() not in BAD and t.lower() not in BAD_GEO_LANG and t.lower() not in SURNAMES_SKIP and t.lower() not in surname_like and len(t) >= 3:
                desc_pool.append(t)
        seen_e, ranked_e = set(), []
        for e in desc_pool:
            el = e.lower()
            if el in seen_e:
                continue
            seen_e.add(el)
            cnt = _freq_word(bp, e)
            if cnt >= (4 if len(bp) > 2500 else 2):
                # require a business context near the entity so language/historical concepts don't get 'company' questions
                is_biz = near(bp, e, r"brand|company|business|firm|product|market|founded|established|factory|sold|manufactur", 260)
                if not is_biz:
                    continue
                ranked_e.append((cnt, e, looks_person(e)))
        ranked_e.sort(key=lambda x: -x[0])
        extra = []
        for cnt, e, is_p in ranked_e:
            # Single-word tokens in descriptions are often surname fragments (e.g. "Heath") or common nouns;
            # keep single-word subjects only when they read as a real brand/company name.
            if len(e.split()) == 1 and e.lower() not in title.lower() and not any(e.lower() in tg.lower() for tg in tags):
                continue
            cand_q = (f"What were the most important business ventures of {e}?" if is_p else f"How did {e} get started?")
            if cand_q.lower() not in {x.lower() for x in specific_u + extra}:
                extra.append(cand_q)
            cand_q2 = f"What drove the growth of {e}?" if not is_p else f"What is {e} best known for?"
            if len(specific_u) + len(extra) < 4 and cand_q2.lower() not in {x.lower() for x in specific_u + extra}:
                extra.append(cand_q2)
            if len(specific_u) + len(extra) >= 4:
                break
        specific_u = specific_u + extra

    uout_merged = specific_u + generic_u
    for q in (f"What drove the growth of {subj}?", f"What challenges did {subj} face?"):
        if len(uout_merged) >= 4:
            break
        if q.lower() not in {x.lower() for x in uout_merged}:
            uout_merged.append(q)

    out_merged = [q for q in uqs if q in out] + extra + [q for q in out if q not in uqs and q not in extra]
    uout_final = list(uout_merged)
    extra_fallback = (f"What were the key decisions of {subj}?", f"How did {subj} grow and change over time?")
    for fallback_q in (f"What is the business story of {subj}?", extra_fallback[0] if subj_person else extra_fallback[1]):
        if len(uout_final) >= 4:
            break
        if fallback_q.lower() not in {x.lower() for x in uout_final} and fallback_q not in extra:
            uout_final.append(fallback_q)
    return out_merged[:12], uout_final[:5]


def cap_text(paras, limit=18000):
    full = "\n".join(paras)
    if len(full) <= limit:
        return full
    head_part = full[: int(limit * 0.72)].rsplit(" ", 1)[0]
    tail_part = full[-int(limit * 0.25):].rsplit(" ", 1)[-1]
    tail_clean = full[-int(limit * 0.25):]
    # keep whole last paragraphs rather than mid-word tail
    tail_paras = full[-int(limit * 0.25):].split("\n")
    tail = "\n".join(tail_paras[1:]) if len(tail_paras) > 1 else tail_clean
    return head_part + "\n\n" + tail


def main():
    global N_POSTS, DF
    rows = build_posts()
    N_POSTS = len(rows)
    DF, surname_like = compute_df(rows)

    items = []
    data_map = {}
    for r in rows:
        qs, uqs = gen_questions(r, surname_like)
        items.append({
            "title": r["title"],
            "url": r["url"],
            "date": r["date"],
            "cat": r["cat"],
            "tags": r["tags"],
            "desc": r["desc"],
            "kf": r["kf"],
            "qs": qs,
            "text": cap_text(r["paras"]),
        })
        top3 = [q for q in uqs if q.endswith("?")][:3]
        for q in [x for x in qs if x.endswith("?") and x not in top3]:
            if len(top3) >= 3:
                break
            top3.append(q)
        data_map[r["url"]] = top3[:3]

    items.sort(key=lambda x: (x["date"], x["title"]), reverse=True)

    # Client suggestion bank: all posts get at least one slot in 'pool', so all 545 stories
    # are discoverable. Newest posts also carry specific questions for starter chips.
    pool = []
    seen_q = set()
    # round 1: first question of every post (oldest/newest mixed by interleaving halves so variety is high)
    ordered = sorted(rows, key=lambda x: x["date"], reverse=True)
    per_post_uq = {}
    for r in ordered:
        _, uqs = gen_questions(r, surname_like)
        per_post_uq[r["url"]] = uqs
    for uqs_round in range(3):
        for r in ordered:
            uqs = per_post_uq[r["url"]]
            if uqs_round >= len(uqs):
                continue
            q = uqs[uqs_round]
            k = q.lower()
            if k not in seen_q and q.endswith("?"):
                seen_q.add(k)
                pool.append({"q": q, "u": r["url"], "t": r["title"], "c": r["cat"]})
    # guarantee every single post appears in the suggestion pool at least once
    pool_urls = {x["u"] for x in pool}
    for r in ordered:
        if r["url"] not in pool_urls:
            uqs = per_post_uq[r["url"]]
            q = uqs[0] if uqs else f"What is the story behind {head_of(r['title'])}?"
            pool.append({"q": q, "u": r["url"], "t": r["title"], "c": r["cat"]})

    newest = []
    for r in items[:15]:
        qs = [q for q in r["qs"] if q.endswith("?")]
        newest.append({
            "t": r["title"],
            "u": r["url"],
            "c": r["cat"],
            "q": qs[0] if qs else f"What is the story behind {head_of(r['title'])}?",
            "qs": qs[:3],
        })

    knowledge_path = ROOT / "assets" / "js" / "bizdom-knowledge.json"
    knowledge_path.write_text(
        json.dumps(items, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    data_path = ROOT / "_data" / "ask_questions.json"
    data_path.write_text(
        json.dumps(data_map, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    bank_path = ROOT / "assets" / "js" / "ask-questions.json"
    bank_path.write_text(
        json.dumps({"newest": newest, "pool": pool}, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    total_chars = sum(len(x["text"]) for x in items)
    print(f"Ask index built: {len(items)} stories, {sum(len(x['qs']) for x in items)} indexed questions, "
          f"{len(pool)} UI pool questions, {total_chars:,} text chars (was capped at {2400 * len(items):,}).")


if __name__ == "__main__":
    main()
