// Service worker: caches the app shell so the POS terminal keeps working
// with no internet connection. Sales made offline are queued client-side
// in IndexedDB (see pos-offline.js) and flushed to /api/sales/checkout/
// automatically once connectivity returns (via 'online' event + periodic retry).
//
// IMPORTANT: "/" (the terminal) and other page routes are NOT precached and
// are NOT served cache-first. They're dynamic, per-user, per-role pages —
// product prices, stock levels, and even which fields a role is allowed to
// see (e.g. cost price for Managers vs Cashiers) can change at any time.
// An earlier version of this file precached "/" and served it cache-first,
// which meant a browser that had ever loaded the terminal before would keep
// showing that stale snapshot indefinitely — new features (like the
// real-time profit widget) silently never appeared until the cache was
// manually cleared. Page navigations now always go to the network first;
// cache is only a fallback for genuinely being offline.

const CACHE_NAME = "pos-shell-v6";
const APP_SHELL = [
  "/static/css/pos.css",
  "/static/js/pos-app.js",
  "/static/js/pos-offline.js",
  "/static/js/vendor/chart.umd.js",
  "/static/manifest.json",
  "/offline/",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);

  // Page navigations (terminal, dashboard, admin, login, everything a user
  // actually browses to) — always prefer the network so changes show up
  // immediately. Cache/offline-page is only a fallback for no connectivity.
  if (event.request.mode === "navigate") {
    const cacheKey = new Request(event.request.url);
    event.respondWith(
      fetch(event.request)
        .then((networkResponse) => {
          if (networkResponse.ok) {
            // Chrome throws if you cache.put() a request whose mode is
            // "navigate" directly, hence the plain cacheKey above. This
            // trailing cache write also needs event.waitUntil() — without
            // it, nothing keeps the service worker alive long enough to
            // guarantee the write completes once respondWith()'s own
            // promise has already resolved, and it can get silently
            // dropped. This cached copy is only ever read as an offline
            // fallback below, never served while online.
            const clone = networkResponse.clone();
            event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.put(cacheKey, clone)));
          }
          return networkResponse;
        })
        .catch(() => caches.match(cacheKey).then((cached) => cached || caches.match("/offline/")))
    );
    return;
  }

  // Only genuine static assets get cache-first treatment. Everything else
  // dynamic — /api/, /reports/ (including the today-summary and
  // dashboard-data endpoints the real-time widgets poll), /integrations/,
  // any JSON or partial response — must always go to the network first.
  // An earlier version of this file only special-cased /api/ specifically,
  // which meant /reports/today-summary/ fell through to the cache-first
  // branch below by accident: a stale cached profit/sales figure could get
  // served back and silently overwrite the correct live value the moment
  // any polling reconciliation ran. Static assets are safe to cache-first
  // because they're versioned by CACHE_NAME — a real change always ships
  // under a fresh cache name rather than needing per-request revalidation;
  // dynamic data has no such versioning and must never be assumed fresh.
  if (!url.pathname.startsWith("/static/")) {
    event.respondWith(
      fetch(event.request).catch(() =>
        new Response(JSON.stringify({ offline: true }), {
          headers: { "Content-Type": "application/json" },
        })
      )
    );
    return;
  }

  event.respondWith(
    caches.match(event.request).then((cached) => {
      const fetchPromise = fetch(event.request)
        .then((networkResponse) => {
          if (event.request.method === "GET" && networkResponse.ok) {
            const clone = networkResponse.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
          }
          return networkResponse;
        })
        .catch(() => cached || caches.match("/offline/"));
      return cached || fetchPromise;
    })
  );
});

// Background sync: when the browser regains connectivity, ask the page
// to flush the offline sales queue (registered from pos-offline.js).
self.addEventListener("sync", (event) => {
  if (event.tag === "flush-offline-sales") {
    event.waitUntil(self.clients.matchAll().then((clients) => {
      clients.forEach((c) => c.postMessage({ type: "FLUSH_OFFLINE_SALES" }));
    }));
  }
});
