/* Offline reading. Always asks the network first, so readers never see an old page while online. */
const PAGES = "bd-pages-1";
const FILES = "bd-files-1";

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(FILES).then((cache) => cache.add("/offline/")).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

async function keep(name, limit, request, response) {
  const cache = await caches.open(name);
  await cache.put(request, response);
  const keys = (await cache.keys()).filter((key) => new URL(key.url).pathname !== "/offline/");
  for (const key of keys.slice(0, Math.max(0, keys.length - limit))) await cache.delete(key);
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== location.origin) return;
  if (/^\/(api|admin|pagefind|ask)\//.test(url.pathname)) return;
  const page = request.mode === "navigate";
  if (!page && !["style", "script", "image", "font"].includes(request.destination)) return;

  event.respondWith((async () => {
    try {
      const response = await fetch(request);
      if (response.status === 200 && !response.redirected && response.type === "basic") {
        event.waitUntil(keep(page ? PAGES : FILES, page ? 30 : 200, request, response.clone()));
      }
      return response;
    } catch (error) {
      const saved = await caches.match(request, { ignoreSearch: true });
      if (saved) return saved;
      if (page) return (await caches.match("/offline/")) || Response.error();
      return Response.error();
    }
  })());
});
