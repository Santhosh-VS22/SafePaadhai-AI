// SafePaadhai AI service worker — offline mode (PWA).
// Floods knock out networks exactly when people need this app, so the
// app shell and last-seen data are cached on-device. Honesty rules:
//  - Only GET requests are ever cached. POST/PATCH (SOS, reports, auth)
//    always go to the network and are never stored or replayed here;
//    the page queues them visibly in localStorage instead.
//  - Cached API data is last-saved demo data; the UI labels it with the
//    time it was saved and never calls it live while offline.
const CACHE_VERSION = "safepaadhai-v2";
const SHELL_CACHE = CACHE_VERSION + "-shell";
const RUNTIME_CACHE = CACHE_VERSION + "-runtime";

// Precache what exists in each deployment. GitHub Pages serves the
// standalone build at the root; the Python backend serves static/ at
// the root. Missing entries are skipped individually so one 404 never
// blocks installation.
const PRECACHE = [
  "./", "./index.html", "./OPEN-THIS-APP.html",
  "./manifest.webmanifest", "./icon.svg",
  "./icons/icon-192.png", "./icons/icon-512.png",
  "./static/index.html", "./static/app.js", "./static/styles.css",
  "./static/offline.js", "./static/voice.js",
  "./app.js", "./styles.css", "./offline.js", "./voice.js",
  // Map libraries, so the geo map can still open offline (tiles that
  // were viewed before come from the runtime cache; unviewed areas
  // show the in-app location-list fallback, never a blank screen).
  "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
  "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
  "https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css",
  "https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE)
      .then((cache) => Promise.allSettled(PRECACHE.map((url) => cache.add(url))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((k) => !k.startsWith(CACHE_VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function isApiGet(url) {
  return url.pathname.includes("/api/") && !url.pathname.includes("/api/auth");
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  // Never cache mutations: SOS / reports / auth must reach the server
  // (or fail visibly so the page can queue them), never be replayed.
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  const sameOrigin = url.origin === self.location.origin;

  // Page navigations: network-first so judges always get the newest
  // build online, cache fallback so the app still opens offline.
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((res) => {
          const copy = res.clone();
          caches.open(SHELL_CACHE).then((c) => c.put("./index.html", copy));
          return res;
        })
        .catch(() => caches.match("./index.html", { ignoreSearch: true })
          .then((hit) => hit || caches.match("./OPEN-THIS-APP.html", { ignoreSearch: true })))
    );
    return;
  }

  // API reads: network-first, last-saved copy as offline fallback.
  if (sameOrigin && isApiGet(url)) {
    event.respondWith(
      fetch(request)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(RUNTIME_CACHE).then((c) => c.put(request, copy));
          }
          return res;
        })
        .catch(() => caches.match(request, { ignoreSearch: false })
          .then((hit) => hit || new Response(
            JSON.stringify({ ok: false, error: { code: "offline",
              message: "Offline and no saved copy of this data yet." } }),
            { status: 503, headers: { "Content-Type": "application/json" } })))
    );
    return;
  }

  // Static assets + CDN libraries + map tiles: stale-while-revalidate.
  // A failed tile/library fetch offline resolves to a 504 so the page's
  // own fallbacks (location list, Google Maps link) take over cleanly.
  event.respondWith(
    caches.match(request, { ignoreSearch: sameOrigin }).then((hit) => {
      const network = fetch(request)
        .then((res) => {
          if (res && (res.ok || res.type === "opaque")) {
            const copy = res.clone();
            caches.open(sameOrigin ? SHELL_CACHE : RUNTIME_CACHE)
              .then((c) => c.put(request, copy));
          }
          return res;
        })
        .catch(() => hit || new Response("", { status: 504, statusText: "Offline" }));
      return hit || network;
    })
  );
});
