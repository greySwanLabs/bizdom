/* theBizdom reader memories and story suggestions.
 * Runs on https://readers.thebizdom.in (Cloudflare Workers free plan).
 * Never logs reader text or secrets. Never stores IP addresses.
 */

const SITE_ORIGIN = "https://www.thebizdom.in";
const ADMIN_ORIGIN = "https://readers.thebizdom.in";
const TURNSTILE_URL_DEFAULT = "https://challenges.cloudflare.com/turnstile/v0/siteverify";
const STORIES_URL_DEFAULT = "https://www.thebizdom.in/reader-stories.json";
const MAX_BODY = 10240; // 10 KB
const THANKS_MEMORY = "Thank you. We will read it before it appears here.";
const THANKS_IMPROVE = "Thank you. The editor will read this.";
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

let storiesCache = { at: 0, list: null };
let jwksCache = { url: "", at: 0, keys: [] };

function jsonRes(obj, status, extraHeaders) {
  const headers = Object.assign(
    { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
    extraHeaders || {}
  );
  return new Response(JSON.stringify(obj), { status: status || 200, headers });
}

function corsHeaders(request) {
  const origin = request.headers.get("Origin");
  if (origin === SITE_ORIGIN) {
    return {
      "Access-Control-Allow-Origin": SITE_ORIGIN,
      "Vary": "Origin"
    };
  }
  return {};
}

function adminHeaders(contentType) {
  return {
    "Content-Type": contentType || "text/html; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex",
    "X-Frame-Options": "DENY"
  };
}

function esc(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function b64urlToBytes(str) {
  let s = String(str).replace(/-/g, "+").replace(/_/g, "/");
  while (s.length % 4) s += "=";
  const bin = atob(s);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function bytesToB64url(buf) {
  const bytes = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function hmacHex(keyText, message) {
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw",
    enc.encode(keyText),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const sig = await crypto.subtle.sign("HMAC", key, enc.encode(message));
  return Array.from(new Uint8Array(sig)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

function monthLabel(isoText) {
  const d = new Date(isoText || "");
  if (isNaN(d.getTime())) return "";
  // India Standard Time for month label shown to readers
  const ist = new Date(d.getTime() + 5.5 * 3600 * 1000);
  return MONTHS[ist.getUTCMonth()] + " " + ist.getUTCFullYear();
}

function fmtDate(isoText) {
  const d = new Date(isoText || "");
  if (isNaN(d.getTime())) return "";
  const ist = new Date(d.getTime() + 5.5 * 3600 * 1000);
  const hh = String(ist.getUTCHours()).padStart(2, "0");
  const mm = String(ist.getUTCMinutes()).padStart(2, "0");
  return ist.getUTCDate() + " " + MONTHS[ist.getUTCMonth()] + " " + ist.getUTCFullYear() + ", " + hh + ":" + mm + " IST";
}

function normalThanks(kind) {
  return kind === "improve" ? THANKS_IMPROVE : THANKS_MEMORY;
}

function isValidHttpUrl(text) {
  if (typeof text !== "string" || text.length > 500) return false;
  if (!/^https?:\/\//i.test(text)) return false;
  try {
    const u = new URL(text);
    return u.protocol === "http:" || u.protocol === "https:";
  } catch (e) {
    return false;
  }
}

async function getStories(env) {
  const now = Date.now();
  if (storiesCache.list && now - storiesCache.at < 3600 * 1000) return storiesCache.list;
  const url = env.STORIES_URL || STORIES_URL_DEFAULT;
  const res = await fetch(url, { headers: { Accept: "application/json" }, cf: { cacheTtl: 3600 } });
  if (!res || !res.ok) throw new Error("STORIES_FETCH_FAILED");
  const data = await res.json();
  const list = Array.isArray(data) ? data : data && Array.isArray(data.stories) ? data.stories : [];
  const clean = list
    .filter((s) => s && typeof s.slug === "string")
    .map((s) => ({ slug: s.slug, title: String(s.title || s.slug), memories: s.memories === true }));
  storiesCache = { at: now, list: clean };
  return clean;
}

async function verifyTurnstile(env, request, token) {
  if (!token || typeof token !== "string" || token.length > 4096) return { ok: false };
  const params = new URLSearchParams();
  params.set("secret", env.TURNSTILE_SECRET || "");
  params.set("response", token);
  const ip = request.headers.get("CF-Connecting-IP");
  if (ip) params.set("remoteip", ip);
  let res;
  try {
    res = await fetch(env.TURNSTILE_VERIFY_URL || TURNSTILE_URL_DEFAULT, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: params.toString(),
      signal: AbortSignal.timeout(10000)
    });
  } catch (e) {
    return { ok: false, unreachable: true };
  }
  if (!res.ok) return { ok: false, unreachable: true };
  let data;
  try {
    data = await res.json();
  } catch (e) {
    return { ok: false, unreachable: true };
  }
  const expectedHost = env.TURNSTILE_HOSTNAME || "www.thebizdom.in";
  const ok =
    data &&
    data.success === true &&
    data.hostname === expectedHost &&
    data.action === "reader-form";
  return { ok: !!ok };
}

function computeFlags(kind, msg, name, place, linkVal, hasRepeatElsewhere) {
  const flags = [];
  const urlRe = /(?:https?:\/\/|www\.)[^\s<>"')]+/i;
  const fieldsText = [msg, name || "", place || ""].join(" ");
  const hasLinkInFields = urlRe.test(fieldsText) || (kind === "memory" && !!linkVal && urlRe.test(linkVal));
  if (hasLinkInFields) flags.push("link");

  if (kind === "memory") {
    const hasEmail = /[^\s@]+@[^\s@]+\.[^\s@]+/.test(fieldsText);
    let hasPhone = false;
    const phoneMatches = fieldsText.match(/(?:\+?\d[\d\s().-]{8,}\d)/g) || [];
    for (const m of phoneMatches) {
      const digits = m.replace(/\D/g, "");
      if (digits.length >= 10 && digits.length <= 15) hasPhone = true;
    }
    if (hasEmail || hasPhone) flags.push("contact");
  }
  if (hasRepeatElsewhere) flags.push("repeat");
  return flags.join(",");
}

async function handleSubmit(request, env) {
  const cors = corsHeaders(request);
  const origin = request.headers.get("Origin") || "";
  const contentLength = Number(request.headers.get("Content-Length") || 0);

  // Check 1: must come from https://www.thebizdom.in and be under 10 KB.
  if (origin !== SITE_ORIGIN) {
    return jsonRes({ ok: false, error: "This form can only be sent from theBizdom." }, 403, cors);
  }
  if (contentLength >= MAX_BODY) {
    return jsonRes({ ok: false, error: "This message is too large to send." }, 413, cors);
  }
  let buf;
  try {
    buf = await request.arrayBuffer();
  } catch (e) {
    return jsonRes({ ok: false, error: "Please try again." }, 400, cors);
  }
  if (buf.byteLength >= MAX_BODY) {
    return jsonRes({ ok: false, error: "This message is too large to send." }, 413, cors);
  }

  let body;
  try {
    const text = new TextDecoder().decode(buf);
    body = JSON.parse(text);
  } catch (e) {
    return jsonRes({ ok: false, field: "body", error: "Please check the form and try again." }, 400, cors);
  }
  if (!body || typeof body !== "object") {
    return jsonRes({ ok: false, field: "body", error: "Please check the form and try again." }, 400, cors);
  }

  // Check 2: hidden honeypot field must be empty.
  if (String(body.website == null ? "" : body.website).trim() !== "") {
    return jsonRes({ ok: true, message: normalThanks(body.kind === "improve" ? "improve" : "memory") }, 200, cors);
  }

  // Check 3: field validation, reporting the field to fix.
  const kind = body.kind;
  if (kind !== "memory" && kind !== "improve") {
    return jsonRes({ ok: false, field: "kind", error: "Please choose a valid form." }, 400, cors);
  }
  const msgRaw = typeof body.message === "string" ? body.message : "";
  const message = msgRaw.trim();
  if (message.length < 20 || message.length > 1500) {
    return jsonRes({ ok: false, field: "message", error: "Please write between 20 and 1500 characters." }, 400, cors);
  }
  const name = typeof body.name === "string" ? body.name.trim() : "";
  const place = typeof body.place === "string" ? body.place.trim() : "";
  const email = typeof body.email === "string" ? body.email.trim() : "";
  const link = typeof body.link === "string" ? body.link.trim() : "";
  if (kind === "memory" && !name) {
    return jsonRes({ ok: false, field: "name", error: "Please add a name to show. A first name is fine." }, 400, cors);
  }
  if (name.length > 60) {
    return jsonRes({ ok: false, field: "name", error: "Please keep the name to 60 characters or fewer." }, 400, cors);
  }
  if (place.length > 60) {
    return jsonRes({ ok: false, field: "place", error: "Please keep the town or city to 60 characters or fewer." }, 400, cors);
  }
  if (email.length > 200 || (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email))) {
    return jsonRes({ ok: false, field: "email", error: "Please check the email address." }, 400, cors);
  }
  if (link.length > 500 || (link && !isValidHttpUrl(link))) {
    return jsonRes({ ok: false, field: "link", error: "Please start the link with http:// or https:// and keep it under 500 characters." }, 400, cors);
  }
  let reason = null;
  if (kind === "improve") {
    reason = body.reason;
    if (!["wrong", "source", "missing"].includes(reason)) {
      return jsonRes({ ok: false, field: "reason", error: "Please choose one of the three options." }, 400, cors);
    }
  }
  const story = typeof body.story === "string" ? body.story.trim() : "";

  // Check 4: Turnstile server check (success, hostname, action).
  const token = body.token || body["cf-turnstile-response"] || "";
  const ts = await verifyTurnstile(env, request, token);
  if (!ts.ok) {
    const status = ts.unreachable ? 503 : 403;
    return jsonRes(
      { ok: false, error: "We could not confirm the security check. Please try again. Your text is still in the boxes." },
      status,
      cors
    );
  }

  // Check 5: story in site story list, and memory on one of the 20 memory stories.
  let stories;
  try {
    stories = await getStories(env);
  } catch (e) {
    return jsonRes({ ok: false, error: "We could not check the story just now. Please try again." }, 503, cors);
  }
  const storyEntry = stories.find((s) => s.slug === story);
  if (!storyEntry || (kind === "memory" && !storyEntry.memories)) {
    return jsonRes({ ok: false, error: "This story is not open for these messages." }, 403, cors);
  }

  // Check 6: sender rate limit (fewer than 3 in the last hour, fewer than 10 in the last day).
  if (!env.HASH_KEY) {
    return jsonRes({ ok: false, error: "We cannot accept messages right now. Please try again later." }, 503, cors);
  }
  const ipForHash = request.headers.get("CF-Connecting-IP") || request.headers.get("X-Forwarded-For") || "0.0.0.0";
  const nowMs = Date.now();
  const dayMs = 86400 * 1000;
  const dayStr = new Date(nowMs).toISOString().slice(0, 10);
  const prevDayStr = new Date(nowMs - dayMs).toISOString().slice(0, 10);
  const hashToday = await hmacHex(env.HASH_KEY, ipForHash + ":" + dayStr);
  const hashPrev = await hmacHex(env.HASH_KEY, ipForHash + ":" + prevDayStr);

  const sRows = await env.DB.prepare("SELECT sender, created_at FROM senders WHERE sender IN (?, ?)")
    .bind(hashToday, hashPrev)
    .all();
  const sList = (sRows && sRows.results) || [];
  const hourAgo = nowMs - 3600 * 1000;
  const dayAgo = nowMs - dayMs;
  let lastHour = 0;
  let lastDay = 0;
  for (const r of sList) {
    const t = Date.parse(r.created_at);
    if (isNaN(t)) continue;
    if (t >= hourAgo) lastHour++;
    if (t >= dayAgo) lastDay++;
  }
  if (lastHour >= 3 || lastDay >= 10) {
    return jsonRes({ ok: false, error: "You have sent a few already. Please try again later." }, 429, cors);
  }

  // Check 7: fewer than 200 forms saved today across all senders.
  const todayStart = new Date(nowMs);
  todayStart.setUTCHours(0, 0, 0, 0);
  const dayCountRow = await env.DB.prepare("SELECT COUNT(*) AS c FROM submissions WHERE created_at >= ?")
    .bind(todayStart.toISOString())
    .first();
  if (dayCountRow && Number(dayCountRow.c) >= 200) {
    return jsonRes({ ok: false, error: "We have had a lot of messages today. Please try again tomorrow." }, 429, cors);
  }

  // Check 8: same message not already saved for this story.
  const dupRow = await env.DB.prepare("SELECT id FROM submissions WHERE story = ? AND kind = ? AND message = ? LIMIT 1")
    .bind(story, kind, message)
    .first();
  if (dupRow) {
    return jsonRes({ ok: true, message: normalThanks(kind) }, 200, cors);
  }

  // Flags (saved, but marked for the editor).
  const repRow = await env.DB.prepare("SELECT id FROM submissions WHERE message = ? AND story != ? LIMIT 1")
    .bind(message, story)
    .first();
  const flags = computeFlags(kind, message, name, place, link, !!repRow);
  const nowIso = new Date(nowMs).toISOString();

  const insSubmission = env.DB.prepare(
    "INSERT INTO submissions (kind, reason, story, message, public_text, name, place, email, link, flags, status, created_at, decided_at) VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, 'waiting', ?, NULL)"
  ).bind(kind, reason, story, message, name || null, place || null, email || null, link || null, flags, nowIso);
  const insSender = env.DB.prepare("INSERT INTO senders (sender, created_at) VALUES (?, ?)").bind(hashToday, nowIso);

  if (typeof env.DB.batch === "function") {
    await env.DB.batch([insSubmission, insSender]);
  } else {
    await insSubmission.run();
    await insSender.run();
  }

  return jsonRes({ ok: true, message: normalThanks(kind) }, 200, cors);
}

async function handleMemories(request, env) {
  const url = new URL(request.url);
  const slug = url.searchParams.get("story") || "";
  const cors = corsHeaders(request);
  if (!/^[a-zA-Z0-9_-]{1,200}$/.test(slug)) {
    return jsonRes([], 200, Object.assign(cors, { "Cache-Control": "public, max-age=300" }));
  }
  const result = await env.DB.prepare(
    "SELECT COALESCE(public_text, message) AS text, name, place, COALESCE(decided_at, created_at) AS at FROM submissions WHERE story = ? AND kind = ? AND status = ? ORDER BY COALESCE(decided_at, created_at) DESC, id DESC LIMIT 500"
  )
    .bind(slug, "memory", "approved")
    .all();
  const rows = (result && result.results) || [];
  const items = rows.map((r) => ({
    text: String(r.text || ""),
    name: r.name ? String(r.name) : "",
    place: r.place ? String(r.place) : "",
    month: monthLabel(r.at)
  }));
  return jsonRes(items, 200, Object.assign({ "Cache-Control": "public, max-age=300" }, cors));
}

function teamIssuer(env) {
  const raw = String(env.ACCESS_TEAM_DOMAIN || "").trim().replace(/\/+$/, "");
  if (!raw) return "";
  return raw.startsWith("https://") ? raw : "https://" + raw;
}

async function verifyAdminJwt(request, env) {
  try {
    const token = request.headers.get("Cf-Access-Jwt-Assertion");
    if (!token || !env.ACCESS_TEAM_DOMAIN || !env.ACCESS_AUD) return null;
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const header = JSON.parse(new TextDecoder().decode(b64urlToBytes(parts[0])));
    if (header.alg !== "RS256" || !header.kid) return null;

    const issuer = teamIssuer(env);
    const jwksUrl = env.ACCESS_JWKS_URL || issuer + "/cdn-cgi/access/certs";
    let keys = [];
    if (jwksCache.url === jwksUrl && Date.now() - jwksCache.at < 3600 * 1000) {
      keys = jwksCache.keys;
    } else {
      const r = await fetch(jwksUrl, { cf: { cacheTtl: 3600 } });
      if (!r.ok) return null;
      const j = await r.json();
      keys = Array.isArray(j.keys) ? j.keys : [];
      jwksCache = { url: jwksUrl, at: Date.now(), keys };
    }
    let jwk = keys.find((k) => k.kid === header.kid && k.kty === "RSA");
    if (!jwk) {
      const r = await fetch(jwksUrl, { cf: { cacheTtl: 0 } });
      if (!r.ok) return null;
      const j = await r.json();
      keys = Array.isArray(j.keys) ? j.keys : [];
      jwksCache = { url: jwksUrl, at: Date.now(), keys };
      jwk = keys.find((k) => k.kid === header.kid && k.kty === "RSA");
    }
    if (!jwk) return null;

    const pubKey = await crypto.subtle.importKey(
      "jwk",
      { kty: jwk.kty, n: jwk.n, e: jwk.e, alg: "RS256" },
      { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
      false,
      ["verify"]
    );
    const signedData = new TextEncoder().encode(parts[0] + "." + parts[1]);
    const valid = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", pubKey, b64urlToBytes(parts[2]), signedData);
    if (!valid) return null;

    const payload = JSON.parse(new TextDecoder().decode(b64urlToBytes(parts[1])));
    const nowSec = Math.floor(Date.now() / 1000);
    if (payload.iss !== issuer) return null;
    const audOk = Array.isArray(payload.aud) ? payload.aud.includes(env.ACCESS_AUD) : payload.aud === env.ACCESS_AUD;
    if (!audOk) return null;
    if (typeof payload.exp !== "number" || nowSec >= payload.exp) return null;
    if (typeof payload.nbf === "number" && nowSec + 30 < payload.nbf) return null;
    if (String(payload.email || "").toLowerCase() !== "sid@enrichdata.in") return null;
    return payload;
  } catch (e) {
    return null;
  }
}

function reasonLabel(r) {
  if (r === "source") return "I have a source or photo";
  if (r === "missing") return "Something is missing";
  return "Something is wrong";
}

function adminItemHtml(row, storyMap, opts) {
  const isMem = row.kind === "memory";
  const title = storyMap.get(row.story) || row.story;
  const slugHref = "https://www.thebizdom.in/" + encodeURIComponent(row.story) + "/";
  const back = opts.back;
  const id = Number(row.id);
  const parts = [];

  parts.push('<article class="card">');
  parts.push('<p class="story-line"><a class="story-link" href="' + esc(slugHref) + '" target="_blank" rel="noopener noreferrer">' + esc(title) + "</a></p>");
  const metaBits = [];
  metaBits.push(isMem ? "Memory" : "Improvement: " + reasonLabel(row.reason));
  metaBits.push(fmtDate(row.created_at));
  parts.push('<p class="meta">' + esc(metaBits.join(" · ")) + "</p>");
  parts.push(
    '<p class="who">Name: <strong>' + esc(row.name || "Not given") + "</strong>" +
      ' &nbsp; Place: <strong>' + esc(row.place || "Not given") + "</strong></p>"
  );
  parts.push('<p class="msg">' + esc(row.message) + "</p>");
  if (row.public_text) {
    parts.push('<div class="edited"><p class="meta">Public text shown on the story:</p><p class="msg">' + esc(row.public_text) + "</p></div>");
  }
  if (row.link) {
    parts.push('<p class="linkline">Source link (plain text): ' + esc(row.link) + "</p>");
  }
  if (row.flags) {
    parts.push('<p class="flags">Flags: ' + esc(row.flags) + "</p>");
  }
  if (row.email) {
    parts.push('<p class="emailline">Email: ' + esc(row.email) + "</p>");
  }

  parts.push('<div class="actions">');
  const hidden = function () {
    return '<input type="hidden" name="id" value="' + id + '"><input type="hidden" name="back" value="' + esc(back) + '">';
  };

  if (isMem) {
    if (row.status === "waiting") {
      parts.push('<form method="post" action="/admin/action" class="inline">' + hidden() + '<button type="submit" name="action" value="approve" class="btn primary">Approve</button></form>');
    }
    if (row.status === "approved") {
      parts.push('<form method="post" action="/admin/action" class="inline">' + hidden() + '<button type="submit" name="action" value="unapprove" class="btn">Remove from story</button></form>');
    }
    parts.push('<form method="post" action="/admin/action" class="inline">' + hidden() + '<button type="submit" name="action" value="delete" class="btn danger-outline">Delete</button></form>');
    parts.push("</div>");
    parts.push('<details class="edit-box"><summary>Edit</summary>');
    parts.push('<form method="post" action="/admin/action">');
    parts.push(hidden());
    parts.push('<label for="ed-' + id + '">Public text (message as sent is kept unchanged)</label>');
    parts.push('<textarea id="ed-' + id + '" name="public_text" rows="5" maxlength="1500" required>' + esc(row.public_text || row.message) + "</textarea>");
    parts.push('<button type="submit" name="action" value="edit" class="btn primary">Save edit</button>');
    parts.push("</form></details>");
  } else {
    if (row.status === "waiting") {
      parts.push('<form method="post" action="/admin/action" class="inline">' + hidden() + '<button type="submit" name="action" value="done" class="btn primary">Done</button></form>');
    }
    parts.push('<form method="post" action="/admin/action" class="inline">' + hidden() + '<button type="submit" name="action" value="delete" class="btn danger-outline">Delete</button></form>');
    if (row.email) {
      const subj = encodeURIComponent("Your note to theBizdom");
      parts.push('<a class="btn linkbtn" href="mailto:' + encodeURIComponent(row.email) + "?subject=" + subj + '">Reply by email</a>');
    }
    parts.push("</div>");
  }

  parts.push("</article>");
  return parts.join("");
}

async function renderAdmin(env, url) {
  const tab = url.searchParams.get("tab") === "improvements" ? "improvements" : "memories";
  const backUrl = tab === "improvements" ? "/admin?tab=improvements" : "/admin?tab=memories";

  let storiesList = [];
  try {
    storiesList = await getStories(env);
  } catch (e) {
    storiesList = [];
  }
  const storyMap = new Map(storiesList.map((s) => [s.slug, s.title]));

  const qAll = async function (sql, binds) {
    let stmt = env.DB.prepare(sql);
    if (binds && binds.length) stmt = stmt.bind(...binds);
    const r = await stmt.all();
    return (r && r.results) || [];
  };

  const memWaiting = await qAll("SELECT * FROM submissions WHERE kind = ? AND status = ? AND flags = ? ORDER BY created_at DESC", ["memory", "waiting", ""]);
  const impWaiting = await qAll("SELECT * FROM submissions WHERE kind = ? AND status = ? AND flags = ? ORDER BY created_at DESC", ["improve", "waiting", ""]);
  const flagged = await qAll("SELECT * FROM submissions WHERE status = ? AND flags != ? ORDER BY created_at DESC", ["waiting", ""]);
  const memApproved = await qAll("SELECT * FROM submissions WHERE kind = ? AND status = ? ORDER BY COALESCE(decided_at, created_at) DESC, id DESC LIMIT 200", ["memory", "approved"]);
  const impDone = await qAll("SELECT * FROM submissions WHERE kind = ? AND status = ? ORDER BY COALESCE(decided_at, created_at) DESC, id DESC LIMIT 50", ["improve", "done"]);

  const h = [];
  h.push("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">");
  h.push('<meta name="viewport" content="width=device-width, initial-scale=1">');
  h.push('<meta name="robots" content="noindex, nofollow">');
  h.push("<title>Reader messages · theBizdom</title>");
  h.push(`<style>
*,*::before,*::after{box-sizing:border-box}
body{margin:0;background:#f5f4f0;color:#163936;font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:880px;margin:0 auto;padding:20px 16px 60px}
h1{font-size:26px;margin:0 0 4px}
h2{font-size:21px;margin:28px 0 12px}
p{margin:6px 0}
.sub{color:#4a6b67;margin:0 0 18px}
.tabs{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.tabs a{display:inline-flex;align-items:center;min-height:48px;padding:10px 18px;border-radius:8px;border:1px solid #c7d3d0;background:#fff;color:#0b6f66;font-weight:700;text-decoration:none;font-size:16px}
.tabs a[aria-current="page"]{background:#0b6f66;color:#fff;border-color:#0b6f66}
a:focus-visible,button:focus-visible,summary:focus-visible,textarea:focus-visible{outline:3px solid #0b6f66;outline-offset:2px}
details.flagbox,article.card{background:#fff;border:1px solid #d5dedb;border-radius:10px;padding:16px;margin:0 0 14px}
details.flagbox{border-color:#c98b2e;background:#fffaf0}
details.flagbox>summary{font-weight:700;font-size:17px;cursor:pointer;min-height:32px}
article.card p{overflow-wrap:anywhere}
.story-line{font-size:17px;margin-top:0}
.story-link{color:#0b6f66;font-weight:700;text-decoration:underline}
.meta{color:#4a6b67;font-size:14px}
.who{font-size:15px}
.msg{font-size:17px;white-space:pre-wrap;overflow-wrap:anywhere;margin:10px 0;padding:10px 12px;background:#f7f8f7;border-radius:6px}
.edited{border-left:3px solid #0b6f66;padding-left:10px;margin:8px 0}
.flags{display:inline-block;background:#fff1d6;color:#6b4400;font-weight:700;font-size:13px;padding:2px 8px;border-radius:4px}
.emailline,.linkline{font-size:14px;color:#334}
.actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:12px}
.inline{margin:0}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:8px 16px;border-radius:7px;border:1px solid #0b6f66;background:#fff;color:#0b6f66;font-size:16px;font-weight:700;text-decoration:none;cursor:pointer;line-height:1.2}
.btn.primary{background:#0b6f66;color:#fff}
.btn.danger-outline{border-color:#a3332c;color:#a3332c}
.btn.danger{background:#a3332c;color:#fff;border-color:#a3332c}
.btn.linkbtn{background:#eef5f3}
.edit-box{margin-top:10px}
.edit-box summary{display:inline-flex;align-items:center;min-height:44px;padding:0 6px;font-weight:700;color:#0b6f66;cursor:pointer}
.edit-box form{margin-top:6px}
.edit-box label{display:block;font-size:14px;margin-bottom:4px}
textarea{display:block;width:100%;max-width:100%;font-size:16px;padding:10px;border:1px solid #8fa8a2;border-radius:6px;margin-bottom:10px;font-family:inherit}
details.confirm{margin-top:16px;padding:12px;border:1px solid #d99;border-radius:8px;background:#fff}
details.confirm summary{display:inline-flex;align-items:center;min-height:44px;font-weight:700;color:#a3332c;cursor:pointer}
.empty{padding:24px;background:#fff;border:1px dashed #b7c7c2;border-radius:8px;color:#4a6b67}
</style></head><body><div class="wrap">`);
  h.push('<h1>Reader messages</h1><p class="sub">Only messages you approve appear on a story.</p>');
  h.push('<nav class="tabs" aria-label="Message types">');
  h.push('<a href="/admin?tab=memories"' + (tab === "memories" ? ' aria-current="page"' : "") + ">Memories (" + memWaiting.length + ")</a>");
  h.push('<a href="/admin?tab=improvements"' + (tab === "improvements" ? ' aria-current="page"' : "") + ">Improvements (" + impWaiting.length + ")</a>");
  h.push("</nav>");

  // Flagged items sit in a closed section so spam does not hide real messages.
  h.push('<details class="flagbox"><summary>Check these first (' + flagged.length + ")</summary>");
  if (flagged.length === 0) {
    h.push('<p class="meta">No flagged messages waiting.</p>');
  } else {
    for (const r of flagged) {
      h.push(adminItemHtml(r, storyMap, { back: backUrl }));
    }
    h.push('<details class="confirm"><summary>Delete all flagged (' + flagged.length + ")</summary>");
    h.push("<div><p>Delete all " + flagged.length + " flagged items permanently? This cannot be undone.</p>");
    h.push('<form method="post" action="/admin/action">' + '<input type="hidden" name="action" value="delete_flagged"><input type="hidden" name="back" value="' + esc(backUrl) + '">');
    h.push('<button type="submit" class="btn danger">Yes, delete all ' + flagged.length + " flagged items</button></form></div></details>");
  }
  h.push("</details>");

  if (tab === "memories") {
    h.push("<h2>Waiting memories</h2>");
    h.push(memWaiting.length ? memWaiting.map((r) => adminItemHtml(r, storyMap, { back: backUrl })).join("") : '<p class="empty">No memories waiting.</p>');
    h.push("<h2>Approved (" + memApproved.length + ")</h2>");
    h.push(memApproved.length ? memApproved.map((r) => adminItemHtml(r, storyMap, { back: backUrl })).join("") : '<p class="empty">No approved memories yet.</p>');
  } else {
    h.push("<h2>Waiting improvements</h2>");
    h.push(impWaiting.length ? impWaiting.map((r) => adminItemHtml(r, storyMap, { back: backUrl })).join("") : '<p class="empty">No improvements waiting.</p>');
    if (impDone.length) {
      h.push("<h2>Marked done</h2>");
      h.push(impDone.map((r) => adminItemHtml(r, storyMap, { back: backUrl })).join(""));
    }
  }

  h.push("</div></body></html>");
  return new Response(h.join("\n"), { status: 200, headers: adminHeaders() });
}

async function handleAdminAction(request, env, url) {
  const origin = request.headers.get("Origin") || "";
  const referer = request.headers.get("Referer") || "";
  let originOk = origin === ADMIN_ORIGIN;
  if (!origin && referer) {
    try {
      originOk = new URL(referer).origin === ADMIN_ORIGIN;
    } catch (e) {
      originOk = false;
    }
  }
  if (!originOk) {
    return new Response("Forbidden", { status: 403, headers: adminHeaders("text/plain; charset=utf-8") });
  }

  let fd;
  try {
    fd = await request.formData();
  } catch (e) {
    return new Response("Bad form", { status: 400, headers: adminHeaders("text/plain; charset=utf-8") });
  }
  const get = function (k) {
    const v = fd.get(k);
    return typeof v === "string" ? v : "";
  };
  let back = get("back") || "/admin";
  if (!/^\/admin(\?tab=(memories|improvements))?$/.test(back)) back = "/admin";

  const action = get("action");
  const idStr = get("id");
  const id = /^\d+$/.test(idStr) ? Number(idStr) : 0;
  const nowIso = new Date().toISOString();

  if (action === "delete_flagged") {
    await env.DB.prepare("DELETE FROM submissions WHERE status = ? AND flags != ?").bind("waiting", "").run();
  } else if (id > 0) {
    if (action === "approve") {
      const pub = get("public_text").trim();
      await env.DB.prepare(
        "UPDATE submissions SET status = ?, public_text = COALESCE(?, public_text, message), decided_at = ? WHERE id = ? AND kind = ?"
      ).bind("approved", pub || null, nowIso, id, "memory").run();
    } else if (action === "edit") {
      const pub = get("public_text").trim();
      if (pub.length < 1 || pub.length > 1500) {
        return new Response("Please keep public text between 1 and 1500 characters.", { status: 400, headers: adminHeaders("text/plain; charset=utf-8") });
      }
      await env.DB.prepare("UPDATE submissions SET public_text = ? WHERE id = ? AND kind = ?")
        .bind(pub, id, "memory")
        .run();
    } else if (action === "unapprove") {
      await env.DB.prepare("UPDATE submissions SET status = ?, decided_at = NULL WHERE id = ? AND kind = ?")
        .bind("waiting", id, "memory")
        .run();
    } else if (action === "done") {
      await env.DB.prepare("UPDATE submissions SET status = ?, decided_at = ? WHERE id = ? AND kind = ?")
        .bind("done", nowIso, id, "improve")
        .run();
    } else if (action === "delete") {
      await env.DB.prepare("DELETE FROM submissions WHERE id = ?").bind(id).run();
    } else {
      return new Response("Unknown action", { status: 400, headers: adminHeaders("text/plain; charset=utf-8") });
    }
  } else {
    return new Response("Missing id", { status: 400, headers: adminHeaders("text/plain; charset=utf-8") });
  }

  const headers = adminHeaders("text/plain; charset=utf-8");
  headers.Location = back;
  return new Response("Done", { status: 303, headers });
}

async function runDaily(env, event) {
  const cutoff = new Date(Date.now() - 48 * 3600 * 1000).toISOString();
  await env.DB.prepare("DELETE FROM senders WHERE created_at < ?").bind(cutoff).run();

  const countQ = async function (kind) {
    const r = await env.DB.prepare("SELECT COUNT(*) AS c FROM submissions WHERE kind = ? AND status = ? AND flags = ?")
      .bind(kind, "waiting", "")
      .first();
    return r ? Number(r.c) : 0;
  };
  const m = await countQ("memory");
  const i = await countQ("improve");
  const fRow = await env.DB.prepare("SELECT COUNT(*) AS c FROM submissions WHERE status = ? AND flags != ?")
    .bind("waiting", "")
    .first();
  const f = fRow ? Number(fRow.c) : 0;

  const unflaggedTotal = m + i;
  if (unflaggedTotal + f === 0) return;

  const when = new Date((event && event.scheduledTime) || Date.now());
  const istDay = new Date(when.getTime() + 5.5 * 3600 * 1000).getUTCDay();
  if (unflaggedTotal === 0 && istDay !== 1) return;

  const itemsRes = await env.DB.prepare(
    "SELECT kind, story, name, place, message FROM submissions WHERE status = ? AND flags = ? ORDER BY created_at ASC LIMIT ?"
  ).bind("waiting", "", 10).all();
  const items = (itemsRes && itemsRes.results) || [];

  let storyMap = new Map();
  try {
    const list = await getStories(env);
    storyMap = new Map(list.map((s) => [s.slug, s.title]));
  } catch (e) {
    storyMap = new Map();
  }

  const subCount = unflaggedTotal > 0 ? unflaggedTotal : f;
  const subject = "theBizdom: " + subCount + " reader messages waiting";

  const lines = [];
  const mWord = m === 1 ? "memory" : "memories";
  const iWord = i === 1 ? "improvement" : "improvements";
  const verb = unflaggedTotal === 1 ? "is" : "are";
  let firstLine = m + " " + mWord + " and " + i + " " + iWord + " " + verb + " waiting.";
  if (f === 1) firstLine += " 1 more was flagged as possible spam."; else if (f > 1) firstLine += " " + f + " more were flagged as possible spam.";
  lines.push(firstLine);
  lines.push("");

  for (const r of items) {
    const rawTitle = storyMap.get(r.story) || r.story;
    const title = String(rawTitle).replace(/[\r\n]+/g, " ").trim();
    const kindWord = r.kind === "memory" ? "memory" : "improvement";
    const nm = String(r.name || "no name").replace(/[\r\n]+/g, " ");
    const pl = String(r.place || "no place").replace(/[\r\n]+/g, " ");
    const snippet = String(r.message || "").replace(/\s+/g, " ").slice(0, 150);
    lines.push(title + " (" + kindWord + ", " + nm + ", " + pl + ")");
    lines.push('"' + snippet + '"');
    lines.push("");
  }
  lines.push("Review them: https://readers.thebizdom.in/admin");

  try {
    await env.EMAIL.send({
      from: "alerts@thebizdom.in",
      to: env.ALERT_TO,
      subject: subject,
      text: lines.join("\n")
    });
  } catch (e) {
    const code = (e && (e.code || e.name)) || "EMAIL_SEND_ERROR";
    console.error(String(code));
  }
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const path = url.pathname;

    if (path === "/admin" || path.startsWith("/admin/")) {
      const method = request.method;
      if (method === "OPTIONS") {
        return new Response("Forbidden", { status: 403, headers: adminHeaders("text/plain; charset=utf-8") });
      }
      const payload = await verifyAdminJwt(request, env);
      if (!payload) {
        return new Response("Sign-in required.", { status: 401, headers: adminHeaders("text/plain; charset=utf-8") });
      }
      if (method === "GET") {
        return renderAdmin(env, url);
      }
      if (method === "POST") {
        return handleAdminAction(request, env, url);
      }
      return new Response("Method not allowed", { status: 405, headers: adminHeaders("text/plain; charset=utf-8") });
    }

    if (path === "/submit") {
      if (request.method === "OPTIONS") {
        const h = corsHeaders(request);
        if (!h["Access-Control-Allow-Origin"]) return new Response(null, { status: 403 });
        h["Access-Control-Allow-Methods"] = "POST, OPTIONS";
        h["Access-Control-Allow-Headers"] = "Content-Type";
        h["Access-Control-Max-Age"] = "86400";
        h["Cache-Control"] = "no-store";
        return new Response(null, { status: 204, headers: h });
      }
      if (request.method !== "POST") {
        return jsonRes({ ok: false, error: "Use POST." }, 405, corsHeaders(request));
      }
      return handleSubmit(request, env);
    }

    if (path === "/memories") {
      if (request.method === "OPTIONS") {
        const h = corsHeaders(request);
        if (!h["Access-Control-Allow-Origin"]) return new Response(null, { status: 403 });
        h["Access-Control-Allow-Methods"] = "GET, OPTIONS";
        h["Access-Control-Max-Age"] = "86400";
        return new Response(null, { status: 204, headers: h });
      }
      if (request.method !== "GET") {
        return jsonRes([], 405, corsHeaders(request));
      }
      return handleMemories(request, env);
    }

    return new Response("Not found", { status: 404, headers: { "Cache-Control": "no-store" } });
  },

  async scheduled(event, env, ctx) {
    if (ctx && typeof ctx.waitUntil === "function") {
      ctx.waitUntil(runDaily(env, event));
    } else {
      await runDaily(env, event);
    }
  }
};
