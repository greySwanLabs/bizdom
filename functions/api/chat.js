// Ask the archive: whole-word retrieval + model-cited sources + curated follow-ups
import askQuestions from "../../_data/ask_questions.json";

const SITE = "theBizdom (thebizdom.in)";
const KNOWLEDGE_URL = "https://www.thebizdom.in/assets/js/bizdom-knowledge.json";

const SYSTEM_HEAD = `You are Bizdom Assistant, the AI guide of ${SITE}, a niche publication about Indian business history: the brands, business houses, markets, trades and people that shaped modern India. Write plainly and never use em-dashes or en-dashes (use commas, colons or full stops instead).

Rules:
- Answer using ONLY the article knowledge and context notes provided below. Quote or paraphrase faithfully; do not invent facts, dates, prices or names.
- The articles below are candidate matches to the question, labelled S1, S2 and so on. For each article the most relevant passages plus key facts are supplied (they can come from any part of the story, not just the beginning). The first article is usually the closest match. Lead with a direct, concrete answer in the first sentence.
- For comparison or list questions ("which brands...", "compare X and Y"), draw from all the relevant supplied articles and name the specific brands, people and dates they give. Use short hyphen bullets ("- ") when listing three or more items.
- Use Markdown sparingly: **bold** for key company names, people and pivotal numbers only. Do not use headings (#). Use blank lines between short paragraphs.
- Lines beginning with "Context note:" are verified editorial background. Treat them as fact and weave them into the answer.
- Only if none of the supplied articles speaks to the question's topic at all, say plainly in your answer that the archive does not yet have a story on that topic (do NOT offer unrelated articles as nearby context, and do not answer from general knowledge).
- Keep the answer warm and story-driven: under 170 words unless the user asks for a list or comparison (then up to 230 words).
- Do NOT output raw URLs and do NOT add a "Read more" line. The interface automatically attaches clickable source cards for the articles you cite.
- For follow-up questions such as "what happened next?" or "why did it fail?", use the conversation history to resolve what "it" or "they" refers to, and answer directly.
- For greetings or questions about the site itself, answer briefly and invite the user to explore the archive.
- Finish EVERY response with exactly one final line of the form:
  SOURCES_USED: S1, S3
  listing ONLY the ids (from S1 to S5) of the supplied articles you actually used to write this answer, in the order you used them. Use "SOURCES_USED: none" if none of the supplied articles supported the answer. Never list an id whose article you did not use. Do not mention S1, S2 etc. anywhere else in the answer.

CANDIDATE ARTICLES (most relevant first):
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
  return (String(s || "").toLowerCase().match(/[a-z0-9]{3,}/g) || []).filter(w => !STOP.has(w));
}

function canonSet(s) {
  return new Set(tokenize(s).map(canon));
}

function padText(s) {
  const inner = String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").replace(/\s+/g, " ").trim();
  return inner ? " " + inner + " " : " ";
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
    const qSetUnion = new Set();
    for (const s of qSets) for (const t of s) qSetUnion.add(t);
    const titleLow = String(p.title || "").toLowerCase();
    const tagHay = tags.toLowerCase();

    return {
      raw: p,
      tf,
      titleLow,
      tagHay,
      metaHay,
      qHay,
      titleSet: canonSet(titleLow),
      tagSet: canonSet(tagHay),
      metaSet: canonSet(metaHay),
      qSetUnion,
      titlePad: padText(titleLow),
      qPad: padText(qHay),
      metaPad: padText(metaHay),
      textPad: padText(text),
      qs,
      qSets,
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
  const qPad = padText(question);
  const pins = [], notes = [];
  for (const rule of CURATED) {
    if (rule.terms.every(t => qPad.includes(" " + t + " "))) {
      for (const u of rule.urls) {
        const post = knowledge.find(p => p.url === u);
        if (post && !pins.some(x => x.url === post.url)) pins.push(post);
      }
      if (rule.note && !notes.includes(rule.note)) notes.push(rule.note);
    }
  }
  return { pins, notes };
}

const INTENT_VERBS = new Set(("chang,change,changed,start,started,grow,grew,grown,build,built,make,made,making,become,became,survive,survived,adapt,impact,affect,drive,drove,turn,turned,go,went,move,moved,work,worked,run,ran,perform,fare,react,respond").split(","));
const GENERIC_TERMS = new Set(("nationalisation,nationalization,nationalised,nationalized,privatisation,privatization,liberalisation,liberalization,company,companies,industry,industries,market,markets,brand,brands,business,businesses,banking,finance,financial,indian,india,indias,economy,economic,policy,history,price,prices,pricing,compete,competes,competition,competitors,competitor,rival,rivals,rivalry,build,built,building,make,making,made,grow,growth,popular,famous,known").split(","));
// Ubiquitous words in titles and prose still help a little, but should not dominate topical names.
const META_WEIGHT = { india: 0.3, indian: 0.3, indias: 0.3, build: 0.35, built: 0.35, building: 0.35, first: 0.45, make: 0.3, making: 0.3, made: 0.3, price: 0.4, prices: 0.4, pricing: 0.4, compete: 0.45, competition: 0.45, rivals: 0.45, rival: 0.45, rivalry: 0.45, market: 0.45, markets: 0.45, brand: 0.45, brands: 0.45, business: 0.45, story: 0.2, stories: 0.2, company: 0.4, companies: 0.4, factory: 0.5, factories: 0.5 };

function queryAnalysis(question) {
  const raw = String(question || "").toLowerCase().match(/[a-z0-9]{2,}/g) || [];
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
  const wordsOrig = String(question || "").split(/[^A-Za-z0-9]+/).filter(Boolean);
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
  if (!needle) return 0;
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
    if (pr.titleSet.has(t)) hit = Math.max(hit, w * 6);
    if (pr.tagSet.has(t)) hit = Math.max(hit, w * 3.5);
    if (pr.metaSet.has(t)) hit = Math.max(hit, w * 3);
    // indexed question bank: direct topic signal from questions this story answers (whole-word sets)
    let qHits = 0;
    for (const qs of pr.qSets) if (qs.has(t)) qHits++;
    if (qHits) hit = Math.max(hit, Math.min(qHits, 2) * w * 1.6);
    const tf = pr.tf.get(t) || 0;
    if (tf) hit += w * (1 + Math.log(tf)) * 1.1;
    score += hit;
    if (hit > best) best = hit;
  }

  for (const b of bigrams) {
    const padded = " " + b + " ";
    const bw = (idf.get(b.split(" ")[0]) || 3) + (idf.get(b.split(" ")[1]) || 3);
    const namedBoost = qa.namedBigrams.has(b) ? 3.5 : 1;
    if (pr.titlePad.includes(padded)) score += bw * 2.5 * namedBoost;
    if (pr.qPad.includes(padded)) score += bw * 1.6 * namedBoost;
    if (pr.metaPad.includes(padded)) score += bw * 1.2 * namedBoost;
    const tc = countOccurrences(pr.textPad, padded);
    if (tc) score += Math.min(tc, 5) * (bw * 0.35) * namedBoost;
  }

  // Specific named entities in the query must actually appear as whole words in the story:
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
      if (pr.titleSet.has(rb.c) || pr.metaSet.has(rb.c) || pr.qSetUnion.has(rb.c) || pr.tf.has(rb.c)) hits++;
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
function buildPostContext(pr, qa, idf, sid, budget = 3700) {
  const p = pr.raw;
  let out = `### ${sid} | ${p.title} (${p.date})\n`;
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
    const pSet = canonSet(text);
    const pPad = padText(text);
    let s = 0;
    for (const [t, mult] of qa.weights) {
      const w = (idf.get(t) || 3) * mult * (META_WEIGHT[t] || 1);
      if (!w || !pSet.has(t)) continue;
      s += w * 2.2;
    }
    for (const b of qa.bigrams) if (pPad.includes(" " + b + " ")) s += 8;
    // boost paragraphs that contain the rarest query tokens (specific names/places/dates)
    let rareBonus = 0;
    for (const [t, mult] of qa.weights) {
      if (pSet.has(t)) rareBonus = Math.max(rareBonus, (idf.get(t) || 3) * mult);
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
const GENERIC_SUBJ_RE = /^(?:Bank|State Bank|Central Bank|Imperial Bank|Union Bank|Hotel|Hotels|Box|Boxes|Out|Internet|Advertising|Stock|Mill|Mills|Gas|Bus|Soap|Iron|Steel|Cotton|Ice|Oil|Salt|Sugar|Tea|Coffee|Paper|Company|Companies|Industry|Business|Businesses|Market|Markets)$/i;
const COMMON_Q_WORDS = new Set(("know,known,start,happen,happened,make,build,grow,face,affect,drive,popular,consumer,consumers,rule,rules,challenges,setback,setbacks,change,changed,turn,turning,point,points,key,role,play,part,get,become,becoming,different,main,major,new").split(","));

function cleanDashes(t) {
  return String(t || "").replace(/\s*[—–]\s*/g, ", ").replace(/,{2,}/g, ",").replace(/,\s*([.,])/g, "$1");
}

export function cleanExcerpt(desc, maxLen = 170) {
  const text = String(desc || "").replace(/\s+/g, " ").trim();
  if (text.length <= maxLen) return text;
  const slice = text.slice(0, maxLen);
  const sentEnd = Math.max(slice.lastIndexOf(". "), slice.lastIndexOf("! "), slice.lastIndexOf("? "));
  if (sentEnd >= maxLen * 0.45) return slice.slice(0, sentEnd + 1);
  const cutMidWord = Boolean(text[maxLen] && !/\s/.test(text[maxLen]));
  const base = cutMidWord ? slice.replace(/\s+\S*$/, "") : slice.trim();
  return (base || slice).replace(/[\s,;:.-]+$/, "").trim();
}

export function poorQuestionReason(s) {
  const q = String(s || "").trim();
  if (!q || !q.endsWith("?")) return "not a question";
  if (q.length > 125) return "too long";
  if (tokenize(q).length < 1) return "no content words";
  if (/^What business lessons does\b/i.test(q)) return "lessons template";
  if (/^What is the story behind\b/i.test(q)) return "story-behind template";
  if (/^Why does .+ matter\?$/i.test(q)) return "why-matter template";
  if (LOW_Q.test(q)) return "low-signal brand template";
  if (TEMPLATE_Q.test(q)) return "generic story template";
  if (/^What did .+ build in Indian business\?$/i.test(q)) return "person-build-in-business filler";
  const mHow = q.match(/^How did ([^?]{2,40}) get started\?$/i);
  if (mHow && GENERIC_SUBJ_RE.test(mHow[1].trim())) return "bare generic subject";
  return null;
}

export function pickSuggestions(usedPreps, message, history, queryTokens) {
  const out = [];
  const push = (q) => {
    if (!q || out.some(x => x.toLowerCase() === q.toLowerCase()) || out.length >= 3) return;
    out.push(q);
  };
  const focus = new Set((queryTokens || []).map(canon).filter(t => t.length >= 3 && !GENERIC_TERMS.has(t) && !STOP.has(t)));
  const msgToks = (queryTokens || []).join(" ");

  const templateKey = (s) => s.toLowerCase()
    .replace(/[a-z0-9&.'-]+(?:\s+[A-Z][a-z0-9&.'-]+)*/g, "X")
    .replace(/\b[a-z]{3,}\b/g, w => (["what", "how", "why", "did", "does", "the", "for", "with", "and", "when", "was", "were", "much", "cost", "grow", "brand", "market", "popular", "consumers", "compete", "started", "impact", "known"].includes(w) ? w : "X"));
  const seenTemplates = new Set();

  for (let mi = 0; mi < Math.min(usedPreps.length, 4); mi++) {
    const m = usedPreps[mi];
    const p = (m && m.raw) || {};
    const qs = Array.isArray(askQuestions[p.url]) ? askQuestions[p.url] : [];
    if (!qs.length) continue;

    const titleToks = tokenize(String(p.title || "").replace(/[^a-zA-Z0-9\s]/g, " "))
      .map(canon).filter(t => t.length >= 3 && !GENERIC_TERMS.has(t) && !STOP.has(t));
    const titleSet = new Set(titleToks);
    const tagSet = new Set((p.tags || []).join(" ").toLowerCase().match(/[a-z0-9]{3,}/g) || []);
    const localFocus = new Set(focus);
    const qFocusToks = tokenize(message).map(canon).filter(t => t.length >= 4 && !GENERIC_TERMS.has(t) && !COMMON_Q_WORDS.has(t));
    for (const t of qFocusToks) localFocus.add(t);

    const allowedCaps = (String(p.title || "") + " " + (p.tags || []).join(" ") + " " + String(message || "") + " " + msgToks).toLowerCase();
    const ctxSet = canonSet(String(p.title || "") + " " + (p.tags || []).join(" ") + " " + String(p.desc || "") + " " + String(message || ""));
    for (const t of localFocus) ctxSet.add(t);

    const ranked = [];
    for (let i = 0; i < qs.length; i++) {
      const s = String(qs[i] || "").trim();
      if (poorQuestionReason(s)) continue;
      const toks = tokenize(s);
      const canonSetQ = new Set(toks.map(canon));
      let focusHits = 0, titleHits = 0;
      for (const c of canonSetQ) {
        if (localFocus.has(c)) focusHits++;
        if (titleSet.has(c)) titleHits++;
      }
      let score = titleHits * 12 + focusHits * 8;
      const capWords = s.slice(1).match(/\b[A-Z][a-zA-Z0-9]{2,}\b/g) || [];
      let offTopicCaps = 0;
      for (const cw of capWords) {
        if (["India", "Indian"].includes(cw)) continue;
        if (!allowedCaps.includes(cw.toLowerCase())) offTopicCaps++;
      }
      score -= offTopicCaps * 40;
      // Penalise specific side-topics that share no distinctive vocabulary with story or question
      const distinctive = [...canonSetQ].filter(t => t.length >= 4 && !GENERIC_TERMS.has(t) && !COMMON_Q_WORDS.has(t) && !STOP.has(t));
      if (distinctive.length && !distinctive.some(t => ctxSet.has(t))) score -= 25;
      ranked.push({ s, score: score - i * 0.2, key: templateKey(s) });
    }
    ranked.sort((a, b) => b.score - a.score);
    for (const r of ranked) {
      if (out.length >= 3) break;
      if (r.score < 6) continue;
      if (seenTemplates.has(r.key)) continue;
      seenTemplates.add(r.key);
      push(r.s);
    }
  }
  return out.slice(0, 3);
}

const DECLARED_MISSING_RE = /(?:archive|collection)[^.\n]{0,60}(?:does not|doesn't|doesnt)[^.\n]{0,40}(?:story|article|topic|cover)|(?:do not|don't|dont)[^.\n]{0,20}(?:have|yet have)[^.\n]{0,25}(?:story|article)|no (?:story|article)[^.\n]{0,30}(?:in|covers?|on) (?:the )?archive/i;

// Parse the final SOURCES_USED line: accept only sent ids, keep order used, max 4, never pad.
export function extractSources(replyText, chosenPreps) {
  const text = String(replyText || "");
  const re = /^[ \t>*-]*(?:\*\*|__)?\s*SOURCES_USED\s*:\s*(?:\*\*|__)?\s*([^\n]*)$/gim;
  let m, last = null;
  while ((m = re.exec(text)) !== null) last = m;

  const idMap = new Map(chosenPreps.map((pr, i) => ["S" + (i + 1), pr]));
  let cleanReply = text;

  if (last) {
    let before = text.slice(0, last.index).replace(/[ \t]+$/gm, "").replace(/\s+$/, "");
    before = before.replace(/(?:^|\n)\s*(?:---|\*\*\*|___)\s*$/, "").replace(/\s+$/, "");
    const after = text.slice(last.index + last[0].length).trim();
    cleanReply = before + (after ? "\n\n" + after : "");

    const rawVal = last[1].replace(/\*\*|__/g, "").trim();
    const preps = [];
    if (!/^none\b/i.test(rawVal)) {
      const found = rawVal.toUpperCase().match(/\bS\d+\b/g) || [];
      const seenIds = new Set();
      for (const id of found) {
        if (idMap.has(id) && !seenIds.has(id)) {
          seenIds.add(id);
          preps.push(idMap.get(id));
          if (preps.length >= 4) break;
        }
      }
    }
    return { cleanReply, preps, lineFound: true };
  }

  // Id line missing: only the best-matching story, unless the answer itself says the archive lacks coverage.
  const preps = (!DECLARED_MISSING_RE.test(text) && chosenPreps.length) ? [chosenPreps[0]] : [];
  return { cleanReply, preps, lineFound: false };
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
  const keyTopics = [...new Set(qaMeta.baseTokens.filter(t => t.length >= 3 && !GENERIC_TERMS.has(t) && !INTENT_VERBS.has(canon(t)) && !["india", "indian", "built", "build", "first"].includes(t)))];
  const hasTopic = (pr) => keyTopics.length === 0 || keyTopics.some(t => {
    const c = canon(t);
    return pr.titleSet.has(c) || pr.tagSet.has(c) || (pr.metaSet.has(c) && (pr.tf.get(c) || 0) >= 3);
  });
  // Keep the context pool focused: drop low-scoring tail posts that only match generic intent words.
  const minScore = Math.max(20, topScore * 0.32);
  const allPool = scored
    .filter(x => x.score >= minScore || x === scored[0])
    .map(x => x.pr)
    .filter(pr => !pinnedPreps.some(x => x.raw.url === pr.raw.url));
  const groundedPool = allPool.filter(hasTopic);
  const poolRest = groundedPool.length >= 2 ? groundedPool : allPool;

  // Multi-entity coverage for comparisons or multi-brand questions: only pull in a story
  // that names the entity as a whole word in its title, tags or metadata, and clears a relevance floor.
  const qa0 = queryAnalysis(retrievalQuery);
  const acronyms = (message.match(/[A-Z]{3,}/g) || []).map(w => w.toLowerCase()).filter(w => !STOP.has(w) && !GENERIC_TERMS.has(w));
  const strongEnts = [...new Set([...qa0.baseTokens.filter(t => t.length >= 4 && (prep.idf.get(canon(t)) || 0) >= 4.2), ...acronyms])].map(t => ({ raw: t, c: canon(t) }));
  const chosenPreps = [...pinnedPreps];
  const usedUrls = new Set(chosenPreps.map(pr => pr.raw.url));
  const coversMeta = (pr, e) => pr.titleSet.has(e.c) || pr.tagSet.has(e.c) || (pr.metaSet.has(e.c) && pr.tf.has(e.c)) || (pr.tf.get(e.c) || 0) >= 2;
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
    ? chosenPreps.map((pr, i) => buildPostContext(pr, qa, prep.idf, "S" + (i + 1))).join("\n\n---\n\n")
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

  const extracted = extractSources(reply, chosenPreps);
  reply = cleanDashes(extracted.cleanReply)
    .replace(/\s*\[S\d+(?:\s*,\s*S\d+)*\]/gi, "")
    .replace(/\s*Read\s*more\s*:\s*(?:https?:\/\/\S+|\[[^\]]*\]\([^)]*\))/gi, "")
    .replace(/\s*https?:\/\/(?:www\.)?thebizdom\.in\/[^\s)]*/gi, "")
    .replace(/[ \t]{2,}/g, " ")
    .trim();

  const sourcePreps = extracted.preps.slice(0, 4);
  const sources = sourcePreps.map(pr => {
    const p = pr.raw;
    return {
      title: p.title,
      url: "https://www.thebizdom.in" + p.url,
      cat: p.cat || "",
      date: p.date || "",
      excerpt: cleanExcerpt(p.desc || "", 170),
    };
  });
  const queryTokens = qa0.baseTokens.filter(t => t.length >= 4);

  return jsonRes({
    reply,
    sources,
    suggestions: pickSuggestions(sourcePreps, message, history, queryTokens),
  });
}

export async function onRequestGet() {
  return jsonRes({ ok: true, site: SITE, knowledge: KNOWLEDGE_URL });
}
