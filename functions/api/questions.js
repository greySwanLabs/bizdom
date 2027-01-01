// Serves the build-time question bank with caching and permissive CORS
// so ask.thebizdom.in (and embedded widgets) can load starter questions
// and type-ahead suggestions from the same origin or cross-origin.
const BANK_URL = "https://www.thebizdom.in/assets/js/ask-questions.json";

const BASE_HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "Access-Control-Allow-Origin": "*",
  "Cache-Control": "public, max-age=1800, s-maxage=3600",
};

export async function onRequestGet() {
  try {
    const res = await fetch(BANK_URL, { cf: { cacheTtl: 3600, cacheEverything: true } });
    if (!res.ok) {
      return Response.json({ newest: [], pool: [] }, { status: 502, headers: BASE_HEADERS });
    }
    const text = await res.text();
    return new Response(text, { status: 200, headers: BASE_HEADERS });
  } catch (e) {
    return Response.json({ newest: [], pool: [], error: String(e).slice(0, 120) }, { status: 502, headers: BASE_HEADERS });
  }
}

export async function onRequestOptions() {
  return new Response(null, {
    status: 204,
    headers: {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
      "Access-Control-Max-Age": "86400",
    },
  });
}
