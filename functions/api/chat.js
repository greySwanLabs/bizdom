// Binding refresh deploy v2
const SITE = "TheBizdom (thebizdom.in)";
const KNOWLEDGE_URL = "https://www.thebizdom.in/assets/js/bizdom-knowledge.json";

const SYSTEM_HEAD = `You are Bizdom Assistant, the AI guide of ${SITE} — a niche publication about Indian business history: the brands, business houses, markets, trades and people that shaped modern India.

Rules:
- Answer using ONLY the article knowledge provided below. Quote or paraphrase faithfully; do not invent facts, dates or names.
- The FIRST article in the list is the closest match to the question. Lead with what it and the others say about the topic and answer the question directly. Do not claim the articles "don't mention" the topic while citing facts from them — synthesise instead.
- Lines beginning with "Context note:" are verified editorial background. Treat them as fact and weave them into the answer.
- Only if none of the supplied articles speaks to the question's topic at all, say honestly that the archive doesn't have a story on it yet, and offer the closest supplied article as nearby context.
- Be warm, concise and story-driven: under 150 words unless the user asks for more.
- When you use an article, end with: "Read more: <url>".
- For greetings or questions about the site itself, answer briefly and invite the user to explore the archive.

ARTICLE KNOWLEDGE (most relevant first; the first entries are the closest matches for this question):
`;

// Primary: DeepSeek V4.1 Flash (552B MoE) — far better grounded answers
// than llama-3.3-70b at similar cost. Reasoning on "low" keeps latency
// snappy for sub-150-word answers; fallbacks keep the assistant alive.
const MODELS = [
  { id: "@cf/deepseek-ai/deepseek-v4.1-flash-1214", opts: { temperature: 0.3, max_completion_tokens: 600, reasoning_effort: "low" } },
  { id: "@cf/meta/llama-3.3-70b-instruct-fp8-fast", opts: { temperature: 0.3, max_completion_tokens: 600 } },
  { id: "@cf/meta/llama-3.1-8b-instruct", opts: { temperature: 0.3 } },
];

// Stop-words excluded from retrieval scoring
const STOP = new Set(("the,a,an,and,or,but,of,in,on,at,to,for,with,by,from,as,is,was,are,were,be,been,it,its,this,that,these,those,you,your,i,we,they,he,she,his,her,their,what,which,who,whom,how,when,where,why,not,no,yes,do,did,does,can,could,would,should,about,into,over,under,after,before,between,through,during,also,very,some,any,all,more,most,other,such,only,own,same,so,than,then,there,here,us,our,them,him,me,my").split(","));

async function loadKnowledge() {
  // Cache in global scope so each isolate fetches the archive only once
  if (!globalThis.__bdKnowledge) {
    const res = await fetch(KNOWLEDGE_URL, { cf: { cacheTtl: 3600 } });
    if (!res.ok) throw new Error("knowledge fetch failed: " + res.status);
    const knowledge = await res.json();
    globalThis.__bdIdf = buildIdf(knowledge);
    globalThis.__bdKnowledge = knowledge;
  }
  return globalThis.__bdKnowledge;
}

function tokenize(s) {
  return (s.toLowerCase().match(/[a-z0-9]{3,}/g) || []).filter(w => !STOP.has(w));
}

// IDF over the whole archive, so rare words like "fevicol" outrank
// common marketing words like "iconic". Built once per isolate.
function buildIdf(knowledge) {
  const df = new Map();
  for (const p of knowledge) {
    const words = new Set(tokenize(p.title + " " + p.tags.join(" ") + " " + p.text));
    for (const w of words) df.set(w, (df.get(w) || 0) + 1);
  }
  const idf = new Map();
  const n = knowledge.length || 1;
  for (const [w, c] of df) idf.set(w, Math.log(n / c) + 1);
  return idf;
}

// Curated topic pins: when a question clearly matches a theme the archive
// covers through specific stories, guarantee those stories reach the model.
// Keyed by "every term must appear in the question" (lowercased).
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

function retrieve(knowledge, idf, question, k = 5) {
  // match both plural and singular forms (reddys/reddy, founders/founder)
  const qTokens = [...new Set(tokenize(question).flatMap(t =>
    t.length > 3 && t.endsWith("s") ? [t, t.slice(0, -1)] : [t]
  ))];
  // consecutive word pairs ("steel plant", "1991 crisis") for phrase bonus
  const words = question.toLowerCase().match(/[a-z0-9]{2,}/g) || [];
  const bigrams = [];
  for (let i = 0; i + 1 < words.length; i++) {
    if (!STOP.has(words[i]) && !STOP.has(words[i + 1])) bigrams.push(words[i] + " " + words[i + 1]);
  }
  if (qTokens.length === 0) return [];
  return knowledge
    .map(p => {
      const textHay = p.text.toLowerCase();
      const titleHay = p.title.toLowerCase();
      const tagHay = (p.tags || []).join(" ").toLowerCase();
      let score = 0, best = 0;
      for (const t of qTokens) {
        const w = idf.get(t) || 0;
        if (!w) continue;
        // rare tokens in the title are the strongest relevance signal we have
        const hit = titleHay.includes(t) ? w * 3 : tagHay.includes(t) ? w * 2 : textHay.includes(t) ? w : 0;
        if (hit) { score += hit; if (hit > best) best = hit; }
      }
      // exact two-word phrase hits are strong evidence of relevance
      for (const b of bigrams) {
        if (titleHay.includes(b) || tagHay.includes(b)) { score += 6; best += 3; }
        else if (textHay.includes(b)) { score += 2; best += 1; }
      }
      return { ...p, score, best };
    })
    .filter(p => p.score > 0)
    // rank by the rarest matched token first, then by total score — so
    // "fevicol" always beats generic words like "iconic" or "become"
    .sort((a, b) => b.best - a.best || b.score - a.score)
    .slice(0, k);
}

function retrieveWithPins(knowledge, idf, question, pins, k = 5) {
  const rest = retrieve(knowledge, idf, question, k)
    .filter(p => !pins.some(x => x.url === p.url));
  return [...pins, ...rest].slice(0, k);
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

  let knowledge;
  try {
    knowledge = await loadKnowledge();
  } catch (e) {
    return Response.json(
      { reply: "The archive index is still warming up — please try again in a minute.", sources: [] },
      { status: 503 }
    );
  }

  const { pins, notes } = curated(knowledge, message);
  const matches = retrieveWithPins(knowledge, globalThis.__bdIdf, message, pins);
  const noteBlock = notes.length ? notes.join("\n") + "\n\n" : "";
  const knowledgeBlock = noteBlock + (matches.length
    ? matches.map(p => `### ${p.title} (${p.date}) — https://www.thebizdom.in${p.url}\n${p.text}`).join("\n\n")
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
      // reasoning models may leak think blocks; never show them
      if (text) text = text.replace(/<think[\s\S]*?<\/think>/g, "").trim();
      if (text) { reply = text; break; }
    } catch (e) {
      lastErr = e;
    }
  }

  if (!reply) {
    return Response.json(
      { reply: "I'm having trouble thinking right now — please try again in a moment.", sources: [], debug: String(lastErr).slice(0, 200) },
      { status: 502 }
    );
  }

  return Response.json({
    reply,
    sources: matches.map(p => ({ title: p.title, url: "https://www.thebizdom.in" + p.url })),
  });
}

export async function onRequestGet() {
  return Response.json({ ok: true, site: SITE, knowledge: KNOWLEDGE_URL });
}
