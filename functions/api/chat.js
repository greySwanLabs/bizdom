// Binding refresh deploy v3 — full-archive text + indexed question bank retrieval
const SITE = "TheBizdom (thebizdom.in)";
const KNOWLEDGE_URL = "https://www.thebizdom.in/assets/js/bizdom-knowledge.json";

const SYSTEM_HEAD = `You are Bizdom Assistant, the AI guide of ${SITE}, a niche publication about Indian business history: the brands, business houses, markets, trades and people that shaped modern India. Write plainly and never use em-dashes or en-dashes (use commas, colons or full stops instead).

Rules:
- Answer using ONLY the article knowledge and context notes provided below. Quote or paraphrase faithfully; do not invent facts, dates, prices or names.
- The articles below are the closest matches to the question, and for each article the most relevant passages plus key facts are supplied (they can come from any part of the story, not just the beginning). The first article is usually the closest match. Lead with a direct, concrete answer in the first sentence.
- For comparison or list questions ("which brands...", "compare X and Y"), draw from all the relevant supplied articles and name the specific brands, people and dates they give. Use short hyphen bullets ("- ") when listing three or more items.
- Use Markdown sparingly: **bold** for key company names, people and pivotal numbers only. Do not use headings (#). Use blank lines between short paragraphs.
- Lines beginning with "Context note:" are verified editorial background. Treat them as fact and weave them into the answer.
- Only if none of the supplied articles speaks to the question's topic at all, say honestly that the archive doesn't have a story on it yet, and offer the closest supplied article as nearby context.
- Keep the answer warm and story-driven: under 170 words unless the user asks for a list or comparison (then up to 230 words).
- Do NOT output raw URLs and do NOT add a "Read more" line. The interface automatically attaches clickable source cards for the articles used.
- For follow-up questions such as "what happened next?" or "why did it fail?", use the conversation history to resolve what "it" or "they" refers to, and answer directly.
- For greetings or questions about the site itself, answer briefly and invite the user to explore the archive.

ARTICLE KNOWLEDGE (most relevant first):
`;

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};

function jsonRes(payload, status = 200) {
  return Response.json(payload, { status, headers: CORS_HEADERS });
}

export async function onRequestOptions() {
  return new Response(null, { status: 204, headers: { ...CORS_HEADERS, "Access-Control-Max-Age": "86400" } });
}

const MODELS = [
  { id: "@cf/deepseek-ai/deepseek-v4.1-flash-1214", opts: { temperature: 0.3, max_completion_tokens: 700, reasoning_effort: "low" } },
  { id: "@cf/meta/llama-3.3-70b-instruct-fp8-fast", opts: { temperature: 0.3, max_completion_tokens: 700 } },
  { id: "@cf/meta/llama-3.1-8b-instruct", opts: { temperature: 0.3 } },
];

const STOP = new Set(("the,a,an,and,or,but,of,in,on,at,to,for,with,by,from,as,is,was,are,were,be,been,it,its,this,that,these,those,you,your,i,we,they,he,she,his,her,their,what,which,who,whom,how,when,where,why,not,no,yes,do,did,does,can,could,would,should,about,into,over,under,after,before,between,through,during,also,very,some,any,all,more,most,other,such,only,own,same,so,than,then,there,here,us,our,them,him,me,my,tell,me,please,give,giveme,show,explain,say,does,this,that,have,has,had,will,shall,make,made,become,became,story,stories,article,articles,read,know,archive").split(","));

// Domain intent families: helps "who founded X" match "X was established by Y".
const EXPAND = {
  founded: ["founder", "established", "started", "incorporated"],
  founder: ["founded", "established", "started"],
  founders: ["founder", "founded", "established"],
  establish: ["established", "founded", "started"],
  established: ["founded", "started", "incorporated"],
  started: ["began", "launched", "founded"],
  launch: ["launched", "introduced", "started"],
  launched: ["introduced", "started", "debuted"],
  origin: ["started", "founded", "history", "began"],
  origins: ["origin", "started", "founded", "history"],
  rival: ["rivals", "rivalry", "competitor", "competitors"],
  rivals: ["rival", "rivalry", "competitor", "competitors"],
  rivalry: ["rival", "competitor", "competition"],
  competitor: ["competitors", "rival", "competition"],
  competitors: ["competitor", "rival", "competition"],
  competition: ["competitor", "rival", "compete"],
  nationalisation: ["nationalization", "nationalised", "nationalized", "government"],
  nationalization: ["nationalisation", "nationalised", "nationalized"],
  nationalised: ["nationalisation", "nationalization", "acquired"],
  bankrupt: ["bankruptcy", "insolvency", "liquidation", "sick"],
  bankruptcy: ["bankrupt", "insolvency", "liquidation"],
  price: ["prices", "pricing", "rate"],
  prices: ["price", "pricing"],
  share: ["shares", "stake", "equity"],
  ipo: ["listing", "listed", "public"],
  shut: ["closed", "closure", "wound", "closedown"],
  closed: ["shut", "closure", "wound", "closedown"],
  failed: ["failure", "fail", "collapse", "losses"],
  failure: ["failed", "collapse", "losses"],
  first: ["earliest", "pioneer", "inaugural"],
};

function canon(w) {
  const v = stemVariants(w).filter(x => x.length >= 3);
  if (!v.length) return w;
  return v.reduce((a, b) => (b.length < a.length ? b : a), v[0]);
}

function tokenize(s) {
  return (s.toLowerCase().match(/[a-z0-9]{3,}/g) || []).filter(w => !STOP.has(w));
}

function stemVariants(t) {
  const out = [t];
  if (t.length > 4 && t.endsWith("ies")) out.push(t.slice(0, -3) + "y");
  if (t.length > 3 && t.endsWith("s") && !t.endsWith("ss")) out.push(t.slice(0, -1));
  if (t.length > 5 && t.endsWith("ing")) out.push(t.slice(0, -3));
  if (t.length > 4 && t.endsWith("ed")) out.push(t.slice(0, -2));
  return [...new Set(out)];
}

async function loadKnowledge() {
  if (!globalThis.__bdPrepared) {
    const res = await fetch(KNOWLEDGE_URL, { cf: { cacheTtl: 3600 } });
    if (!res.ok) throw new Error("knowledge fetch failed: " + res.status);
    const knowledge = await res.json();
    globalThis.__bdPrepared = prepare(knowledge);
  }
  return globalThis.__bdPrepared;
}

function prepare(knowledge) {
  const df = new Map();
  const preps = knowledge.map(p => {
    const text = String(p.text || "");
    const tf = new Map();
    for (const tok of tokenize(text)) { const c = canon(tok); tf.set(c, (tf.get(c) || 0) + 1); }
    for (const k of tf.keys()) df.set(k, (df.get(k) || 0) + 1);

    const tags = (p.tags || []).join(" ");
    const cat = p.cat || "";
    const metaHay = (tags + " " + cat + " " + (p.desc || "") + " " + (p.kf || "")).toLowerCase();
    const qs = Array.isArray(p.qs) ? p.qs.map(String) : [];
    const qHay = qs.join(" ").toLowerCase();
    const qSets = qs.map(q => new Set(tokenize(q).map(canon)));
    const titleLow = String(p.title || "").toLowerCase();
    const tagHay = tags.toLowerCase();
    const textLow = text.toLowerCase();

    return {
      raw: p,
      tf,
      titleLow,
      tagHay,
      metaHay,
      qHay,
      qs,
      qSets,
      textLow,
      paras: text.split("\n").map(s => s.trim()).filter(Boolean),
    };
  });

  const n = preps.length || 1;
  const idf = new Map();
  for (const [w, c] of df) idf.set(w, Math.log(n / c) + 1);
  // also index question words that never occur verbatim in body text
  for (const pr of preps) {
    for (const s of pr.qSets) for (const w of s) if (!idf.has(w)) idf.set(w, Math.log(n / 2) + 1);
  }

  return { knowledge, preps, idf };
}

// Curated topic pins: verified editorial context + must-include stories.
const CURATED = [
  {
    terms: ["1991"],
    urls: [
      "/from-ideology-to-modernity-the-30th-anniversary-of-lpg/",
      "/the-57-year-pendulum-bank-nationalisation-and-the-return-of-foreign-capital/",
    ],
  },
  {
    terms: ["steel", "first"],
    urls: ["/before-tata-steel/", "/the-steel-company-gandhi-helped-save/", "/the-geologist-who-helped-build-jamshedpur/"],
    note: "Context note: India's first integrated steel plant was the Tata Iron and Steel Company (TISCO), incorporated in 1907 and built at Sakchi, the site the geologist Pramatha Nath Bose helped identify, with the first ingot poured in 1911. Sakchi was later renamed Jamshedpur. The archive stories below cover the iron ventures that came before the Tatas and Bose's role in the founding.",
  },
  {
    terms: ["steel", "plant"],
    urls: ["/before-tata-steel/", "/the-steel-company-gandhi-helped-save/", "/the-geologist-who-helped-build-jamshedpur/"],
    note: "Context note: India's first integrated steel plant was the Tata Iron and Steel Company (TISCO), incorporated in 1907 and built at Sakchi, the site the geologist Pramatha Nath Bose helped identify, with the first ingot poured in 1911. Sakchi was later renamed Jamshedpur. The archive stories below cover the iron ventures that came before the Tatas and Bose's role in the founding.",
  },
  {
    terms: ["tata", "steel"],
    urls: ["/before-tata-steel/", "/the-steel-company-gandhi-helped-save/"],
    note: "Context note: The Tata Iron and Steel Company (TISCO) was incorporated in 1907 and built at Sakchi, later renamed Jamshedpur, with the first ingot poured in 1911. The geologist Pramatha Nath Bose helped Tata's team identify the Sakchi site.",
  },
  {
    terms: ["jamshedpur"],
    urls: ["/before-tata-steel/", "/the-steel-company-gandhi-helped-save/", "/the-geologist-who-helped-build-jamshedpur/"],
    note: "Context note: Jamshedpur, originally called Sakchi, was the site of the Tata Iron and Steel Company works, incorporated in 1907; the first ingot was poured in 1911. The geologist Pramatha Nath Bose helped Tata's team identify the site.",
  },
];

function curated(knowledge, question) {
  const q = " " + question.toLowerCase() + " ";
  const pins = [], notes = [];
  for (const rule of CURATED) {
    if (rule.terms.every(t => q.includes(t))) {
      for (const u of rule.urls) {
        const post = knowledge.find(p => p.url === u);
        if (post && !pins.some(x => x.url === post.url)) pins.push(post);
      }
      if (rule.note && !notes.includes(rule.note)) notes.push(rule.note);
    }
  }
  return { pins, notes };
}

const GENERIC_TERMS = new Set(("nationalisation,nationalization,nationalised,nationalized,privatisation,privatization,liberalisation,liberalization,company,companies,industry,industries,market,markets,brand,brands,business,businesses,banking,finance,financial,indian,india,indias,economy,economic,policy,history,price,prices,pricing,compete,competes,competition,competitors,competitor,rival,rivals,rivalry,build,built,building,make,making,made,grow,growth,popular,famous,known").split(","));
// Ubiquitous words in titles and prose still help a little, but should not dominate topical names.
const META_WEIGHT = { india: 0.3, indian: 0.3, indias: 0.3, build: 0.35, built: 0.35, building: 0.35, first: 0.45, make: 0.3, making: 0.3, made: 0.3, price: 0.4, prices: 0.4, pricing: 0.4, compete: 0.45, competition: 0.45, rivals: 0.45, rival: 0.45, rivalry: 0.45, market: 0.45, markets: 0.45, brand: 0.45, brands: 0.45, business: 0.45, business: 0.45, story: 0.2, stories: 0.2, company: 0.4, companies: 0.4, factory: 0.5, factories: 0.5 };

function queryAnalysis(question) {
  const raw = question.toLowerCase().match(/[a-z0-9]{2,}/g) || [];
  const weights = new Map(); // canonical token -> max weight
  for (const t of tokenize(question)) {
    for (const v of stemVariants(t)) {
      const w = v === t ? 1.0 : 0.8;
      weights.set(canon(v), Math.max(weights.get(canon(v)) || 0, w));
      for (const syn of (EXPAND[v] || [])) {
        for (const sv of stemVariants(syn)) {
          weights.set(canon(sv), Math.max(weights.get(canon(sv)) || 0, 0.6));
        }
      }
    }
  }
  const baseTokens = [...new Set(tokenize(question))];
  const bigrams = [];
  for (let i = 0; i + 1 < raw.length; i++) {
    if (!STOP.has(raw[i]) && !STOP.has(raw[i + 1])) bigrams.push(raw[i] + " " + raw[i + 1]);
  }
  const namedBigrams = new Set();
  const wordsOrig = question.split(/[^A-Za-z0-9]+/).filter(Boolean);
  for (let i = 0; i + 1 < wordsOrig.length; i++) {
    const w1 = wordsOrig[i], w2 = wordsOrig[i + 1];
    if (i === 0 && /^(Who|What|How|Why|When|Where|Which)$/.test(w1)) {
      if (!/^[A-Z]/.test(w2) || STOP.has(w2.toLowerCase())) continue;
    }
    if (/^[A-Z]/.test(w1) && /^[A-Z]/.test(w2) && !STOP.has(w1.toLowerCase()) && !STOP.has(w2.toLowerCase())) {
      namedBigrams.add(w1.toLowerCase() + " " + w2.toLowerCase());
    }
  }
  return { weights, baseTokens, bigrams, namedBigrams };
}

function countOccurrences(hay, needle) {
  let count = 0, pos = 0;
  while ((pos = hay.indexOf(needle, pos)) !== -1) {
    count++;
    pos += needle.length;
    if (count > 25) break;
  }
  return count;
}

function scorePrep(pr, qa, idf) {
  const { weights, baseTokens, bigrams } = qa;
  if (weights.size === 0) return { score: 0, best: 0 };
  let score = 0, best = 0;

  for (const [t, mult] of weights) {
    const w = (idf.get(t) || 3) * mult * (META_WEIGHT[t] || 1);
    if (!w) continue;
    let hit = 0;
    if (pr.titleLow.includes(t)) hit = Math.max(hit, w * 6);
    if (pr.tagHay.includes(t)) hit = Math.max(hit, w * 3.5);
    if (pr.metaHay.includes(t)) hit = Math.max(hit, w * 3);
    // indexed question bank: direct topic signal from questions this story answers
    let qHits = 0;
    for (const qs of pr.qSets) if (qs.has(t)) qHits++;
    if (qHits) hit = Math.max(hit, Math.min(qHits, 2) * w * 1.6);
    const tf = pr.tf.get(t) || 0;
    if (tf) hit += w * (1 + Math.log(tf)) * 1.1;
    score += hit;
    if (hit > best) best = hit;
  }

  for (const b of bigrams) {
    const bw = (idf.get(b.split(" ")[0]) || 3) + (idf.get(b.split(" ")[1]) || 3);
    const namedBoost = qa.namedBigrams.has(b) ? 3.5 : 1;
    if (pr.titleLow.includes(b)) score += bw * 2.5 * namedBoost;
    if (pr.qHay.includes(b)) score += bw * 1.6 * namedBoost;
    if (pr.metaHay.includes(b)) score += bw * 1.2 * namedBoost;
    const tc = countOccurrences(pr.textLow, b);
    if (tc) score += Math.min(tc, 5) * (bw * 0.35) * namedBoost;
  }

  // Specific named entities in the query must actually appear in the story:
  // generic intent words like "founded" or "fail" should not outrank them.
  const rareBase = [];
  for (const rt0 of baseTokens) {
    if (rt0.length < 4) continue;
    const rc = canon(rt0);
    if ((idf.get(rc) || 3) >= 4.8 && !GENERIC_TERMS.has(rt0) && !rareBase.some(x => x.raw === rt0)) rareBase.push({ raw: rt0, c: rc });
  }
  if (rareBase.length) {
    let hits = 0;
    for (const rb of rareBase) {
      if (pr.titleLow.includes(rb.raw) || pr.metaHay.includes(rb.raw) || pr.qHay.includes(rb.raw) || pr.tf.has(rb.c)) hits++;
    }
    if (hits === 0) score *= 0.12;
    else if (hits < rareBase.length) score *= 0.65;
    else score += 30 * hits;
  }

  // Strong bonus when a user question closely resembles a question indexed for this post
  const qBase = new Set(baseTokens.map(canon));
  if (qBase.size) {
    for (const qs of pr.qSets) {
      if (!qs.size) continue;
      let inter = 0;
      for (const t of qBase) if (qs.has(t)) inter++;
      const overlap = inter / Math.min(qBase.size, qs.size);
      if (overlap >= 0.6 && inter >= 2) score += 55 * overlap;
    }
  }

  return { score, best };
}

function retrieveScored(prep, question, k = 8) {
  const qa = queryAnalysis(question);
  if (qa.weights.size === 0) return [];
  return prep.preps
    .map(pr => ({ pr, ...scorePrep(pr, qa, prep.idf) }))
    .filter(x => x.score > 0)
    .sort((a, b) => b.score - a.score || b.best - a.best)
    .slice(0, k);
}

// Pick the most question-relevant passages from anywhere in a story, in reading order.
function buildPostContext(pr, qa, idf, budget = 3700) {
  const p = pr.raw;
  let out = `### ${p.title} (${p.date}) | https://www.thebizdom.in${p.url}\n`;
  if (p.tags && p.tags.length) out += `Tags: ${p.tags.join(", ")}\n`;
  if (p.kf) out += `Key facts: ${p.kf}\n`;
  out += "\n";

  const paras = pr.paras.length ? pr.paras : [String(p.text || "")];
  const lead = paras[0].slice(0, 850);
  const chosen = new Map(); // index -> paragraph text
  chosen.set(0, lead);
  let used = lead.length;

  const scored = paras.map((text, idx) => {
    if (idx === 0) return { idx, score: -1 };
    const low = text.toLowerCase();
    let s = 0;
    for (const [t, mult] of qa.weights) {
      const w = (idf.get(t) || 3) * mult * (META_WEIGHT[t] || 1);
      if (!w || !low.includes(t)) continue;
      const occ = countOccurrences(low, t);
      s += w * (1 + Math.log(occ));
    }
    for (const b of qa.bigrams) if (low.includes(b)) s += 8;
    // boost paragraphs that contain the rarest query tokens (specific names/places/dates)
    let rareBonus = 0;
    for (const [t, mult] of qa.weights) {
      if (low.includes(t)) rareBonus = Math.max(rareBonus, (idf.get(t) || 3) * mult);
    }
    s += rareBonus * 3;
    return { idx, score: s };
  }).filter(x => x.score > 0).sort((a, b) => b.score - a.score);

  for (const item of scored) {
    if (used >= budget) break;
    const text = paras[item.idx];
    if (used + text.length > budget && used > budget * 0.75) continue;
    chosen.set(item.idx, text);
    used += text.length;
  }

  const ordered = [...chosen.keys()].sort((a, b) => a - b).map(i => chosen.get(i));
  out += ordered.join("\n\n");
  return out;
}

const LOW_Q = /^(What (is the origin of|were the most important business ventures of|drove the growth of)|How did .+ (build and grow its brand|grow its brand))\s*/i;
const TEMPLATE_Q = /^(What is the story of|What is the origin of|Tell me about|What were the key turning points for|What drove the rise of)/i;

function cleanDashes(t) {
  return String(t || "").replace(/\s*[—–]\s*/g, ", ").replace(/,{2,}/g, ",").replace(/,\s*([.,])/g, "$1");
}

function pickSuggestions(matches, message, history, queryTokens) {
  const out = [];
  const push = (q) => {
    if (!q || out.includes(q) || out.length >= 3) return;
    out.push(q);
  };
  const first = matches[0];
  const firstTitle = String((first && first.title) || "");
  const titleToks = tokenize(firstTitle.replace(/[^a-zA-Z0-9\s]/g, " "))
    .map(canon).filter(t => t.length >= 3 && !GENERIC_TERMS.has(t) && !STOP.has(t));
  const titleSet = new Set(titleToks);
  const focus = new Set((queryTokens || []).map(canon).filter(t => t.length >= 4 && !GENERIC_TERMS.has(t) && !STOP.has(t)));
  for (const t of titleSet) focus.add(t);

  // Subject label for clean fallback chips: only extract a subject verified in the matched story's own question bank
  let subject = "";
  const firstQs = Array.isArray(first && first.qs) ? first.qs : [];
  for (const fq0 of firstQs) {
    const mSubj = String(fq0 || "").match(/^How did ([^?]{2,40}) get started\?$/);
    if (mSubj) {
      const cand = mSubj[1].trim();
      const badSingle = /^(Bank|State Bank|Central Bank|Imperial Bank|Union Bank|Hotel|Box|Boxes|Out|Internet|Advertising|Stock|Mill|Mills|Gas|Bus|Soap|Iron|Steel|Cotton|Ice|Oil|Salt|Sugar|Tea|Coffee|Paper)$/i.test(cand);
      if (!badSingle && !/^(Central|State|Imperial) Bank$/i.test(cand)) { subject = cand; break; }
    }
  }

  const templateKey = (s) => s.toLowerCase()
    .replace(/[a-z0-9&.'-]+(?:\s+[A-Z][a-z0-9&.'-]+)*/g, "X")
    .replace(/\b[a-z]{3,}\b/g, w => (["what", "how", "why", "did", "does", "the", "for", "with", "and", "when", "was", "were", "much", "cost", "grow", "build", "brand", "market", "popular", "consumers", "compete", "started", "impact", "known", "story"].includes(w) ? w : "X"));

  const seenTemplates = new Set();
  const scoreQuestion = (s, m) => {
    if (!s.endsWith("?") || s.length > 125) return null;
    const toks = tokenize(s);
    if (toks.length < 3) return null;
    const canonSet = new Set(toks.map(canon));
    let focusHits = 0, titleHits = 0;
    for (const c of canonSet) {
      if (focus.has(c)) focusHits++;
      if (titleSet.has(c)) titleHits++;
    }
    let score = titleHits * 12 + focusHits * 8;
    const capWords = s.slice(1).match(/\b[A-Z][a-zA-Z0-9]{2,}\b/g) || [];
    const allowedCaps = (firstTitle + " " + Array.from(focus).join(" ") + " " + message).toLowerCase();
    let offTopicCaps = 0;
    for (const cw of capWords) {
      if (["India", "Indian"].includes(cw)) continue;
      if (!allowedCaps.includes(cw.toLowerCase())) offTopicCaps++;
    }
    if (offTopicCaps > 0) score -= offTopicCaps * 40;
    if (LOW_Q.test(s) || TEMPLATE_Q.test(s)) score -= 10;
    if (/^What is the story of /i.test(s)) score -= 12;
    return { s, score, focusHits, key: templateKey(s) };
  };

  for (let mi = 0; mi < Math.min(matches.length, 3); mi++) {
    const m = matches[mi];
    const qs = Array.isArray(m.qs) ? m.qs : [];
    const ranked = [];
    for (let i = 0; i < qs.length; i++) {
      const r = scoreQuestion(String(qs[i] || "").trim(), m);
      if (r) { r.score -= i * 0.2; ranked.push(r); }
    }
    ranked.sort((a, b) => b.score - a.score);
    for (const r of ranked) {
      if (out.length >= 3) break;
      const minScore = mi === 0 ? 5 : 20;
      if (r.score < minScore) continue;
      if (mi === 0 && seenTemplates.has(r.key) && out.length < 3 && ranked.length > 4) continue;
      seenTemplates.add(r.key);
      push(r.s);
    }
  }

  // Second pass: prefer clean brand questions from the top matched story before generic title-quote fallbacks
  if (out.length < 3 && matches[0]) {
    const qs0 = Array.isArray(matches[0].qs) ? matches[0].qs : [];
    for (const qRaw of qs0) {
      if (out.length >= 3) break;
      const q = String(qRaw || "").trim();
      if (!/^How did [^?]{2,40} get started\?$/.test(q) || out.includes(q)) continue;
      if (/^How did (?:Bank|State Bank|Central Bank|Imperial Bank|Hotel|Boxes?|Out|Internet|Advertising) get started\?$/.test(q)) continue;
      const capWords = q.slice(1).match(/\b[A-Z][a-zA-Z0-9]{2,}\b/g) || [];
      const allowedCaps = (firstTitle + " " + Array.from(focus).join(" ") + " " + message).toLowerCase();
      const offCaps = capWords.filter(cw => !["India", "Indian"].includes(cw) && !allowedCaps.includes(cw.toLowerCase()));
      if (offCaps.length > 1) continue;
      push(q);
    }
  }

  // Clean on-subject fallbacks so chips never drift to unrelated stories or invent partial subjects
  const shortTitle = firstTitle.length > 72 ? firstTitle.slice(0, 72).replace(/\s+\S*$/, "").replace(/[,:\s]+$/, "") : firstTitle.replace(/[?]+$/, "");
  const fallbackQs = [];
  if (subject) {
    fallbackQs.push(`What made ${subject} successful?`, `What challenges did ${subject} face?`);
  }
  fallbackQs.push(`What is the story behind "${shortTitle}"?`, `What business lessons does "${shortTitle}" offer?`);
  for (const fq of fallbackQs) {
    if (out.length >= 3) break;
    const msgToks = new Set(tokenize(message).map(canon));
    const fqToks = tokenize(fq).map(canon).filter(t => !["how", "did", "the", "what", "made", "is", "story", "behind"].includes(t));
    const overlap = fqToks.length ? fqToks.filter(t => msgToks.has(t)).length / Math.max(1, fqToks.length) : 0;
    if (overlap < 0.8 && !out.some(x => x.toLowerCase().replace(/["']/g, "") === fq.toLowerCase().replace(/["']/g, ""))) push(fq);
  }
  return out.slice(0, 3);
}

// Build a retrieval query that resolves short or anaphoric follow-ups using recent user turns.
function buildRetrievalQuery(message, history, idf) {
  const msgTokens = tokenize(message);
  const rareCount = msgTokens.filter(t => (idf.get(canon(t)) || 0) >= 4.2).length;
  const pronounCue = /\b(it|its|they|them|their|that|this|those|he|she|the company|the brand|what happened next|and then|what next)\b/i.test(message);
  if (rareCount >= 2 && !pronounCue) return message;
  const prevUser = (history || []).filter(h => h && h.role === "user").slice(-2).map(h => String(h.content || "")).join(" ");
  return prevUser ? prevUser + " " + message : message;
}

export async function onRequestPost(context) {
  const { request, env } = context;

  if (!env.AI) {
    return jsonRes({ reply: "The assistant isn't configured yet (missing AI binding).", sources: [] }, 503);
  }

  let body;
  try {
    body = await request.json();
  } catch {
    return jsonRes({ error: "Invalid JSON" }, 400);
  }

  const message = String(body.message || "").trim().slice(0, 1000);
  const history = Array.isArray(body.history) ? body.history.slice(-6) : [];
  if (!message) return jsonRes({ error: "Empty message" }, 400);

  let prep;
  try {
    prep = await loadKnowledge();
  } catch (e) {
    return jsonRes({ reply: "The archive index is still warming up. Please try again in a minute.", sources: [] }, 503);
  }

  const retrievalQuery = buildRetrievalQuery(message, history, prep.idf);
  const { pins, notes } = curated(prep.knowledge, retrievalQuery);
  const scored = retrieveScored(prep, retrievalQuery, 12);
  const pinnedPreps = pins.map(p => prep.preps.find(x => x.raw.url === p.url)).filter(Boolean);
  const topScore = scored.length ? scored[0].score : 0;
  const qaMeta = queryAnalysis(retrievalQuery);
  const keyTopics = [...new Set(qaMeta.baseTokens.filter(t => t.length >= 3 && !GENERIC_TERMS.has(t) && !["india", "indian", "built", "build", "first"].includes(t)))];
  const hasTopic = (pr) => keyTopics.length === 0 || keyTopics.some(t => pr.titleLow.includes(t) || pr.tagHay.includes(t) || (pr.metaHay.includes(t) && (pr.tf.get(canon(t)) || 0) >= 3));
  // Keep the context pool focused: drop low-scoring tail posts that only match generic intent words.
  const minScore = Math.max(20, topScore * 0.32);
  const allPool = scored
    .filter(x => x.score >= minScore || x === scored[0])
    .map(x => x.pr)
    .filter(pr => !pinnedPreps.some(x => x.raw.url === pr.raw.url));
  const groundedPool = allPool.filter(hasTopic);
  const poolRest = groundedPool.length >= 2 ? groundedPool : allPool;

  // Multi-entity coverage for comparisons or multi-brand questions: only pull in a story
  // that names the entity in its title, tags or description and clears a relevance floor.
  const qa0 = queryAnalysis(retrievalQuery);
  const strongEnts = [...new Set(qa0.baseTokens.filter(t => t.length >= 4 && (prep.idf.get(canon(t)) || 0) >= 4.2))].map(t => ({ raw: t, c: canon(t) }));
  const chosenPreps = [...pinnedPreps];
  const usedUrls = new Set(chosenPreps.map(pr => pr.raw.url));
  const coversMeta = (pr, e) => pr.titleLow.includes(e.raw) || pr.tagHay.includes(e.raw) || (pr.metaHay.includes(e.raw) && pr.tf.has(e.c));
  for (const e of strongEnts) {
    if (chosenPreps.some(pr => coversMeta(pr, e))) continue;
    const bestForT = poolRest.find(pr => !usedUrls.has(pr.raw.url) && coversMeta(pr, e));
    if (bestForT) { chosenPreps.push(bestForT); usedUrls.add(bestForT.raw.url); }
  }
  for (const pr of poolRest) {
    if (chosenPreps.length >= 5) break;
    if (!usedUrls.has(pr.raw.url)) { chosenPreps.push(pr); usedUrls.add(pr.raw.url); }
  }

  const qa = queryAnalysis(retrievalQuery);
  const noteBlock = notes.length ? notes.join("\n") + "\n\n" : "";
  const knowledgeBlock = noteBlock + (chosenPreps.length
    ? chosenPreps.map(pr => buildPostContext(pr, qa, prep.idf)).join("\n\n---\n\n")
    : "(no article matched this question)");

  const messages = [
    { role: "system", content: SYSTEM_HEAD + knowledgeBlock },
    ...history.map(h => ({ role: h.role === "assistant" ? "assistant" : "user", content: String(h.content).slice(0, 2000) })),
    { role: "user", content: message },
  ];

  let reply = null;
  let lastErr = null;
  for (const model of MODELS) {
    try {
      const result = await env.AI.run(model.id, { messages, ...model.opts });
      let text = result && (result.response || (result.result && result.result.response));
      if (text) text = text.replace(/<think[\s\S]*?<\/think>/g, "").trim();
      if (text) { reply = text; break; }
    } catch (e) {
      lastErr = e;
    }
  }

  if (!reply) {
    return jsonRes(
      { reply: "I'm having trouble thinking right now. Please try again in a moment.", sources: [], debug: String(lastErr).slice(0, 200) },
      502
    );
  }

  reply = cleanDashes(reply)
    .replace(/\s*Read\s*more\s*:\s*(?:https?:\/\/\S+|\[[^\]]*\]\([^)]*\))/gi, "")
    .replace(/\s*https?:\/\/(?:www\.)?thebizdom\.in\/[^\s)]*/gi, "")
    .replace(/[ \t]{2,}/g, " ")
    .trim();

  const orderedPreps = [
    ...chosenPreps.filter(pr => pins.some(p => p.url === pr.raw.url)),
    ...chosenPreps.filter(pr => !pins.some(p => p.url === pr.raw.url)),
  ];
  const groundedForSources = orderedPreps.filter(pr => hasTopic(pr));
  const sourcePreps = (groundedForSources.length ? groundedForSources : orderedPreps).slice(0, 4);
  const matchesRaw = chosenPreps.map(pr => pr.raw);
  const sources = sourcePreps.map(pr => {
    const p = pr.raw;
    return {
      title: p.title,
      url: "https://www.thebizdom.in" + p.url,
      cat: p.cat || "",
      date: p.date || "",
      excerpt: String(p.desc || "").replace(/\s+/g, " ").slice(0, 170),
    };
  });
  const queryTokens = qa0.baseTokens.filter(t => t.length >= 4);

  return jsonRes({
    reply,
    sources,
    suggestions: pickSuggestions(matchesRaw, message, history, queryTokens),
  });
}

export async function onRequestGet() {
  return jsonRes({ ok: true, site: SITE, knowledge: KNOWLEDGE_URL });
}
