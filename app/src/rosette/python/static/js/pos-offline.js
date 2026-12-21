/**
 * Offline-first sales queue for the POS terminal.
 *
 * When the device has no internet connection, checkout() stores the sale in
 * IndexedDB instead of failing. Every sale gets a client-generated UUID
 * (client_uuid) so that when it's later replayed to the server, duplicate
 * submissions (e.g. from retries) are safely ignored — see sales/services.py
 * checkout(), which treats client_uuid as an idempotency key.
 *
 * Sync triggers:
 *   - immediately if navigator.onLine is true
 *   - on the browser's 'online' event
 *   - every 30s as a fallback poll (covers flaky connections that don't fire 'online')
 *   - when the service worker posts FLUSH_OFFLINE_SALES (Background Sync API)
 */

const DB_NAME = "pos_offline_db";
const DB_VERSION = 1;
const STORE = "pending_sales";

function openDB() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE)) {
        db.createObjectStore(STORE, { keyPath: "client_uuid" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function uuidv4() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

async function queueSaleOffline(saleData) {
  const db = await openDB();
  saleData.client_uuid = saleData.client_uuid || uuidv4();
  saleData.queued_at = new Date().toISOString();
  await new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).put(saleData);
    tx.oncomplete = () => resolve(saleData);
    tx.onerror = () => reject(tx.error);
  });

  // Fire-and-forget — deliberately NOT awaited. This used to `await
  // navigator.serviceWorker.ready` here, which can hang indefinitely if the
  // service worker is slow to activate (or never does, in some browser/
  // test conditions). That meant an offline sale could get stuck in limbo
  // forever: no receipt, no error, nothing — the worst possible failure
  // mode for a till. Background Sync is a nice-to-have retry mechanism on
  // top of the online/poll/focus triggers below, not something checkout
  // should ever be blocked on.
  registerBackgroundSyncBestEffort();

  return saleData;
}

function registerBackgroundSyncBestEffort() {
  if (!("serviceWorker" in navigator) || !("SyncManager" in window)) return;
  navigator.serviceWorker.ready
    .then((reg) => reg.sync.register("flush-offline-sales"))
    .catch(() => { /* unsupported or blocked — the other triggers still cover it */ });
}

async function getQueuedSales() {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, "readonly");
    const req = tx.objectStore(STORE).getAll();
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function removeQueuedSale(clientUuid) {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).delete(clientUuid);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

function getCookie(name) {
  const match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
  return match ? match[2] : null;
}

/**
 * Attempts an online checkout. Two very different failure modes are handled
 * differently, on purpose:
 *  - A genuine network-level failure (offline, DNS failure, connection
 *    refused/timeout) throws before we ever get a response — that's the
 *    only case that should queue the sale for later sync.
 *  - A response that DOES come back but with an error status (400/403/500
 *    etc) means we reached the server and it rejected the sale for a real
 *    reason (bad data, permission, a bug). That is NOT an offline
 *    situation, and silently queuing it would just retry a sale that will
 *    never succeed while hiding the actual problem from the cashier.
 */
async function checkoutSale(saleData) {
  saleData.client_uuid = saleData.client_uuid || uuidv4();
  let response;
  try {
    response = await fetch("/api/sales/checkout/", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": getCookie("csrftoken"),
      },
      body: JSON.stringify(saleData),
    });
  } catch (networkErr) {
    // fetch() only throws for network-level failures — this is the one
    // legitimate "we're offline" case.
    await queueSaleOffline(saleData);
    document.dispatchEvent(new CustomEvent("pos:sale-completed", { detail: { saleData, synced: false } }));
    setTimeout(flushOfflineSales, 1500);
    return { synced: false, queued: true, offline: true, client_uuid: saleData.client_uuid };
  }

  if (response.ok) {
    const json = await response.json();
    document.dispatchEvent(new CustomEvent("pos:sale-completed", { detail: { sale: json, synced: true } }));
    return { synced: true, response: json };
  }

  // Reached the server; it said no. Surface the real reason instead of
  // pretending we're offline.
  let detail = `Server error (${response.status})`;
  try {
    const errJson = await response.json();
    detail = errJson.detail || JSON.stringify(errJson);
  } catch (e) { /* response wasn't JSON — keep the generic status message */ }
  return { synced: false, queued: false, error: true, detail, status: response.status };
}

/** Replays every queued sale. Safe to call repeatedly — server dedupes by client_uuid. */
async function flushOfflineSales() {
  const queued = await getQueuedSales();
  if (!queued.length) return 0;
  let successCount = 0;
  let failedCount = 0;
  for (const sale of queued) {
    let resp;
    try {
      resp = await fetch("/api/sales/checkout/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCookie("csrftoken"),
        },
        body: JSON.stringify(sale),
      });
    } catch (err) {
      // Still genuinely offline — stop here, we'll retry on the next trigger.
      break;
    }

    if (resp.ok) {
      await removeQueuedSale(sale.client_uuid);
      successCount++;
    } else if (resp.status >= 400 && resp.status < 500) {
      // The server is reachable and has definitively rejected this sale
      // (bad data, permission, etc). Retrying it unchanged will never
      // succeed, so pull it out of the queue and surface the failure
      // instead of silently retrying forever.
      let detail = `Sync failed (${resp.status})`;
      try {
        const errJson = await resp.json();
        detail = errJson.detail || detail;
      } catch (e) { /* not JSON */ }
      await removeQueuedSale(sale.client_uuid);
      failedCount++;
      document.dispatchEvent(new CustomEvent("pos:sale-sync-failed", {
        detail: { client_uuid: sale.client_uuid, reason: detail },
      }));
    }
    // 5xx: leave it queued and try again next cycle — could be transient.
  }
  if (successCount > 0) {
    // This is the signal the rest of the app (stock levels, dashboard,
    // sales history) listens for to refresh — see pos-app.js.
    document.dispatchEvent(new CustomEvent("pos:sales-synced", { detail: { count: successCount } }));
  }
  return successCount;
}

window.addEventListener("online", flushOfflineSales);
// A short poll as a safety net for connectivity changes the browser doesn't
// cleanly signal (flaky wifi, captive portals) — kept snappy rather than
// the original 30s so a returning connection is picked up within seconds.
setInterval(flushOfflineSales, 5000);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") flushOfflineSales();
});
navigator.serviceWorker?.addEventListener("message", (event) => {
  if (event.data?.type === "FLUSH_OFFLINE_SALES") flushOfflineSales();
});
document.addEventListener("DOMContentLoaded", flushOfflineSales);

window.POSOffline = { checkoutSale, flushOfflineSales, getQueuedSales, uuidv4, getCookie };
