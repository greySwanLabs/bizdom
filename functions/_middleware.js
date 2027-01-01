// Serves the dedicated Ask the Archive app at https://ask.thebizdom.in/
// while keeping the same Cloudflare Pages deployment and Functions bindings.
export async function onRequest(context) {
  const { request, env } = context;
  const url = new URL(request.url);
  const host = url.hostname.toLowerCase();
  const isAskHost =
    host === "ask.thebizdom.in" ||
    host.startsWith("ask.localhost") ||
    host.startsWith("ask.127.0.0.1");

  if (!isAskHost) {
    return context.next();
  }

  const path = url.pathname;

  // Keep API routes and static assets on the same origin.
  if (
    path.startsWith("/api/") ||
    path.startsWith("/assets/") ||
    path === "/favicon.ico" ||
    path.startsWith("/cdn-cgi/")
  ) {
    return context.next();
  }

  // Root of the subdomain (and /ask) serves the standalone Ask app.
  // Fetch the canonical directory URL /ask/ so Pages serves it with 200
  // instead of redirecting /ask/index.html to /ask/.
  if (path === "/" || path === "/index.html" || path === "/ask" || path === "/ask/") {
    const assetUrl = new URL("/ask/", url.origin);
    const assetRes = await env.ASSETS.fetch(new Request(assetUrl.toString(), request));
    return new Response(assetRes.body, assetRes);
  }

  // Any blog page, feed or sitemap URL on the ask subdomain redirects to the
  // canonical main site so story URLs never compete with the main domain.
  const canonical = new URL(path + url.search, "https://www.thebizdom.in");
  return Response.redirect(canonical.toString(), 301);
}
