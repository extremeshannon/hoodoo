/* Shell only. API responses are never stored. */
const SHELL = [
  "/forge/monitor",
  "/forge/monitor/app.css",
  "/forge/monitor/app.js",
  "/forge/monitor/manifest.webmanifest",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open("forge-monitor-shell").then((cache) => cache.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return;
  if (!SHELL.includes(url.pathname)) return;
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        const copy = response.clone();
        caches.open("forge-monitor-shell").then((cache) => cache.put(event.request, copy));
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});
