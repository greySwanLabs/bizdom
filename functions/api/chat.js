// Binding refresh deploy v3 — full-archive text + indexed question bank retrieval
const SITE = "TheBizdom (thebizdom.in)";
const KNOWLEDGE_URL = "https://www.thebizdom.in/assets/js/bizdom-knowledge.json";

const SYSTEM_HEAD = `You are Bizdom Assistant, the AI guide of ${SITE}, a niche publication about Indian business history: the brands, business houses, markets, trades and people that shaped modern India. Write plainly and avoid em-dashes (use commas, colons or full stops instead).

Rules:
- Answer using ONLY the article knowledge provided below. Quote or paraphrase faithfully; do not invent facts, dates or names.
- The articles below are the closest matches to the question, and for each article the most relevant passages plus key facts are supplied (they can come from any part of the story, not just the beginning). The first article is usually the closest match. Lead with what the articles say and answer the question directly. Do not claim the articles "don't mention" something while citing facts from them — synthesise instead.
- For comparison or list questions ("which brands...", "compare X and Y"), draw from all the relevant supplied articles and name the specific brands, people and dates they give.
- Lines beginning with "Context note:" are verified editorial background. Treat them as fact and weave them into the answer.
- Only if none of the supplied articles speaks to the question's topic at all, say honestly that the archive doesn't have a story on it yet, and offer the closest supplied article as nearby context.
- Be warm, concise and story-driven: under 170 words unless the user asks for a list or comparison (then up to 230 words).
- When you use an article, end with: "Read more: <url>".
- For greetings or questions about the site itself, answer briefly and invite the user to explore the archive.

ARTICLE KNOWLEDGE (most relevant first):
`;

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
    urls: ["/before-tata-steel/", "/the-geologist-who-helped-build-jamshedpur/"],
    note: "Context note: India's first integrated steel plant was the Tata Iron and Steel Company (TISCO), incorporated in 1907 and built at Sakchi, the site the geologist Pramatha Nath Bose helped identify, with the first ingot poured in 1911. Sakchi was later renamed Jamshedpur. The archive stories below cover the iron ventures that came before the Tatas and Bose's role in the founding.",
  },
  {
    terms: ["steel", "plant"],
    urls: ["/before-tata-steel/", "/the-geologist-who-helped-build-jamshedpur/"],
    note: "Context note: India's first integrated steel plant was the Tata Iron and Steel Company (TISCO), incorporated in 1907 and built at Sakchi, the site the geologist Pramatha Nath Bose helped identify, with the first ingot poured in 1911. Sakchi was later renamed Jamshedpur. The archive stories below cover the iron ventures that came before the Tatas and Bose's role in the founding.",
  },
  {
    terms: ["tata", "steel"],
    urls: ["/before-tata-steel/", "/the-steel-company-gandhi-helped-save/"],
    note: "Context note: The Tata Iron and Steel Company (TISCO) was incorporated in 1907 and built at Sakchi, later renamed Jamshedpur, with the first ingot poured in 1911. The geologist Pramatha Nath Bose helped Tata's team identify the Sakchi site.",
  },
  {
    terms: ["jamshedpur"],
    urls: ["/before-tata-steel/", "/the-geologist-who-helped-build-jamshedpur/"],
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

const GENERIC_TERMS = new Set(("nationalisation,nationalization,nationalised,nationalized,privatisation,privatization,liberalisation,liberalization,company,companies,industry,industries,market,markets,brand,brands,business,businesses,banking,finance,financial,indian,india,factory,factories,plant,steel,textile,textiles,economy,economic,policy,history").split(","));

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
    const w = (idf.get(t) || 3) * mult;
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
      const w = (idf.get(t) || 3) * mult;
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

function pickSuggestions(matches, message, history) {
  const recentRaw = new Set();
  const recentCanon = new Set();
  for (const h of (history || [])) {
    if (h && h.role === "user") for (const t of tokenize(String(h.content || ""))) { recentRaw.add(t); recentCanon.add(canon(t)); }
  }
  for (const t of tokenize(message)) { recentRaw.add(t); recentCanon.add(canon(t)); }

  const genericQ = /^(What is the story behind|What were the key turning points for|What drove the rise of)\s/i;
  const rankForStory = (m) => {
    const scored = [];
    const qs = Array.isArray(m.qs) ? m.qs : [];
    for (let i = 0; i < qs.length; i++) {
      const s = String(qs[i]).trim();
      if (!s.endsWith("?")) continue;
      const toks = tokenize(s);
      if (toks.length < 2) continue;
      let shared = 0, sharedC = 0;
      for (const t of toks) {
        if (recentRaw.has(t)) shared++;
        if (recentCanon.has(canon(t))) sharedC++;
      }
      // avoid repeating the question the user essentially just asked
      if (sharedC / toks.length > 0.78) continue;
      let score = sharedC * 4 - i * 0.25;
      if (genericQ.test(s)) score -= 25;
      scored.push({ s, score, generic: genericQ.test(s) });
    }
    scored.sort((a, b) => b.score - a.score);
    const nonGen = scored.filter(x => !x.generic).map(x => x.s);
    return nonGen.length >= 2 ? nonGen : scored.map(x => x.s);
  };

  const out = [];
  const push = (q) => { if (q && !out.includes(q) && out.length < 3) out.push(q); };
  const lists = matches.slice(0, 3).map(rankForStory);

  // Prefer up to three specific follow-ups from the top-matched story, then the next closest
  if (lists[0]) for (const q of lists[0]) push(q);
  if (out.length < 3 && lists[1]) for (const q of lists[1]) push(q);
  if (out.length < 3 && lists[2]) for (const q of lists[2]) push(q);
  return out.slice(0, 3);
}

export async function onRequestPost(context) {
  const { request, env } = context;

  if (!env.AI) {
    return Response.json(
      { reply: "The assistant isn't configured yet (missing AI binding).", sources: [] },
      { status: 503 }
    );
  }

  let body;
  try {
    body = await request.json();
  } catch {
    return Response.json({ error: "Invalid JSON" }, { status: 400 });
  }

  const message = String(body.message || "").trim().slice(0, 1000);
  const history = Array.isArray(body.history) ? body.history.slice(-6) : [];
  if (!message) return Response.json({ error: "Empty message" }, { status: 400 });

  let prep;
  try {
    prep = await loadKnowledge();
  } catch (e) {
    return Response.json(
      { reply: "The archive index is still warming up. Please try again in a minute.", sources: [] },
      { status: 503 }
    );
  }

  const { pins, notes } = curated(prep.knowledge, message);
  const scored = retrieveScored(prep, message, 10);
  const pinnedPreps = pins.map(p => prep.preps.find(x => x.raw.url === p.url)).filter(Boolean);
  const poolRest = scored.map(x => x.pr).filter(pr => !pinnedPreps.some(x => x.raw.url === pr.raw.url));
  // Multi-entity coverage: make sure each distinct rare entity in the question is
  // represented by a story that actually covers it in its title/tags/description.
  const qa0 = queryAnalysis(message);
  const strongEnts = [...new Set(qa0.baseTokens.filter(t => t.length >= 4 && (prep.idf.get(canon(t)) || 0) >= 4.2))].map(t => ({ raw: t, c: canon(t) }));
  const chosenPreps = [...pinnedPreps];
  const usedUrls = new Set(chosenPreps.map(pr => pr.raw.url));
  const coversEnt = (pr, e) => pr.titleLow.includes(e.raw) || pr.metaHay.includes(e.raw) || pr.qHay.includes(e.raw) || pr.tf.has(e.c);
  for (const e of strongEnts) {
    if (chosenPreps.some(pr => coversEnt(pr, e))) continue;
    const bestForT = poolRest.find(pr => !usedUrls.has(pr.raw.url) && coversEnt(pr, e));
    if (bestForT) { chosenPreps.push(bestForT); usedUrls.add(bestForT.raw.url); }
  }
  for (const pr of poolRest) {
    if (chosenPreps.length >= 6) break;
    if (!usedUrls.has(pr.raw.url)) { chosenPreps.push(pr); usedUrls.add(pr.raw.url); }
  }

  const qa = queryAnalysis(message);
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
    return Response.json(
      { reply: "I'm having trouble thinking right now. Please try again in a moment.", sources: [], debug: String(lastErr).slice(0, 200) },
      { status: 502 }
    );
  }

  const matchesRaw = chosenPreps.map(pr => pr.raw);
  return Response.json({
    reply,
    sources: matchesRaw.map(p => ({ title: p.title, url: "https://www.thebizdom.in" + p.url })),
    suggestions: pickSuggestions(matchesRaw, message, history),
  });
}

export async function onRequestGet() {
  return Response.json({ ok: true, site: SITE, knowledge: KNOWLEDGE_URL });
}
