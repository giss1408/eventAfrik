// Keeps the last good copy of event and invitation pages so the programme opens without a signal. Pages only, never form posts or payments.
const CACHE = "eventafrik-pages-v1";
const KEEP = 12;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())));

self.addEventListener("fetch", (e) => {
  const r = e.request;
  const url = new URL(r.url);
  if (r.method !== "GET" || r.mode !== "navigate" || url.origin !== location.origin || !/^\/(e|i)\//.test(url.pathname)) return;
  e.respondWith(
    fetch(r)
      .then(async (res) => {
        if (res.ok) {
          const c = await caches.open(CACHE);
          await c.put(r, res.clone());
          const keys = await c.keys();
          for (const k of keys.slice(0, Math.max(0, keys.length - KEEP))) await c.delete(k);
        }
        return res;
      })
      .catch(async () => (await caches.match(r)) || new Response("Pas de connexion. Rouvrez cette page quand vous aurez du réseau.", { status: 503, headers: { "content-type": "text/plain; charset=utf-8" } })),
  );
});
