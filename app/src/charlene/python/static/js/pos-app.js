/**
 * POS Terminal application logic.
 * Cart state lives client-side; catalogue is preloaded from the server-rendered
 * JSON (works fully offline). Checkout goes through window.POSOffline.checkoutSale
 * which transparently queues the sale in IndexedDB if there's no connection.
 */

const PRODUCTS = JSON.parse(document.getElementById("products-data").textContent);
const CUSTOMERS = JSON.parse(document.getElementById("customers-data").textContent);

let cart = []; // { product, quantity, unit_price, discount_amount }
let activeCategory = "";
let barcodeBuffer = "";
let barcodeTimer = null;

const el = (id) => document.getElementById(id);

function findProduct(id) {
  return PRODUCTS.find((p) => p.id === id);
}

function priceFor(product, qty) {
  if (product.wholesale_price && product.wholesale_min_qty && qty >= product.wholesale_min_qty) {
    return product.wholesale_price;
  }
  return product.retail_price;
}

function renderProductGrid() {
  const query = el("searchInput").value.trim().toLowerCase();
  const grid = el("productGrid");
  grid.innerHTML = "";

  const filtered = PRODUCTS.filter((p) => {
    const matchesCategory = !activeCategory || String(p.category_id) === activeCategory;
    const matchesQuery = !query || p.name.toLowerCase().includes(query) ||
      p.sku.toLowerCase().includes(query) || (p.barcode && p.barcode === query);
    return matchesCategory && matchesQuery;
  });

  filtered.forEach((p) => {
    const tile = document.createElement("div");
    const available = availableStock(p);
    const outOfStock = available !== null && available <= 0;
    tile.className = "product-tile" + (outOfStock ? " out-of-stock" : "");
    const lowStock = !outOfStock && available !== null && available <= 5;
    const imageHtml = p.image_url
      ? `<img src="${p.image_url}" alt="${p.name}" class="product-thumb" loading="lazy">`
      : `<div class="product-thumb product-thumb-placeholder">${p.name.charAt(0)}</div>`;
    tile.innerHTML = `
      ${imageHtml}
      <div class="name">${p.name}</div>
      <div class="price">${p.retail_price.toFixed(2)}</div>
      ${outOfStock ? `<div class="stock-warn out">Out of stock</div>` : ""}
      ${lowStock ? `<div class="stock-warn">Only ${available} left</div>` : ""}
    `;
    tile.addEventListener("click", () => addToCart(p.id));
    grid.appendChild(tile);
  });

  // Exact barcode match → auto-add (scanner workflow) and clear search
  if (query && filtered.length === 1 && filtered[0].barcode === query) {
    addToCart(filtered[0].id);
    el("searchInput").value = "";
    renderProductGrid();
  }
}

/**
 * Stock enforcement — this is the fix for "checkout doesn't verify stock":
 * previously nothing stopped a cashier from adding more of an item than was
 * actually on hand, and offline sales skipped stock checking entirely
 * (there's no server to ask while offline), so a receipt could print for
 * a sale that was never actually valid.
 *
 * We can't reach the server while offline, so this uses the last-known
 * stock_qty cached on each product (kept fresh by refreshStockFromServer()
 * below) as the best available source of truth. That's not a perfect
 * substitute for a live server check, but it's what makes "offline" POS
 * possible at all, and it catches the overwhelming majority of real
 * oversell attempts instead of none at all.
 */
function availableStock(product) {
  // null/undefined means "we don't have a stock record for this branch" —
  // treated as unknown rather than zero, so untracked items aren't blocked.
  return product.stock_qty === null || product.stock_qty === undefined ? null : product.stock_qty;
}

function quantityAlreadyInCart(productId, excludeLine) {
  const line = cart.find((l) => l.product.id === productId && l !== excludeLine);
  return line ? line.quantity : 0;
}

function addToCart(productId, qty = 1) {
  const product = findProduct(productId);
  if (!product) return;
  const existing = cart.find((line) => line.product.id === productId);
  const currentQty = existing ? existing.quantity : 0;
  const requestedQty = currentQty + qty;

  const available = availableStock(product);
  if (available !== null && requestedQty > available) {
    showSaleError(`Only ${available} ${product.name} in stock — can't add more.`);
    return;
  }

  if (existing) {
    existing.quantity = requestedQty;
    existing.unit_price = priceFor(product, existing.quantity);
  } else {
    cart.push({ product, quantity: requestedQty, unit_price: priceFor(product, requestedQty), discount_amount: 0 });
  }
  renderCart();
}

function updateQty(productId, delta) {
  const line = cart.find((l) => l.product.id === productId);
  if (!line) return;

  if (delta > 0) {
    const available = availableStock(line.product);
    if (available !== null && line.quantity + delta > available) {
      showSaleError(`Only ${available} ${line.product.name} in stock — can't add more.`);
      return;
    }
  }

  line.quantity = Math.max(0, line.quantity + delta);
  line.unit_price = priceFor(line.product, line.quantity);
  if (line.quantity === 0) cart = cart.filter((l) => l.product.id !== productId);
  renderCart();
}

/**
 * Final gate immediately before checkout — re-validates every cart line
 * against the most current known stock (re-checked here rather than relying
 * only on the add-time checks, since stock_qty can change via
 * refreshStockFromServer() while items already sat in the cart). Returns
 * a list of problems; empty list means the cart is safe to submit.
 */
function validateCartAgainstStock() {
  const problems = [];
  cart.forEach((line) => {
    const available = availableStock(line.product);
    if (available !== null && line.quantity > available) {
      problems.push(`${line.product.name}: only ${available} in stock (cart has ${line.quantity})`);
    }
  });
  return problems;
}

function cartTotals() {
  let subtotal = 0, tax = 0, discount = 0;
  cart.forEach((line) => {
    const lineSubtotal = line.quantity * line.unit_price - line.discount_amount;
    subtotal += lineSubtotal;
    discount += line.discount_amount;
    if (line.product.is_taxable) tax += lineSubtotal * (line.product.tax_rate / 100);
  });
  return { subtotal, tax, discount, grand: subtotal + tax };
}

function renderCart() {
  const container = el("cartItems");
  container.innerHTML = "";

  if (!cart.length) {
    container.innerHTML = `<div class="cart-empty">Tap a product to start a sale</div>`;
  }

  cart.forEach((line) => {
    const row = document.createElement("div");
    row.className = "cart-line";
    row.innerHTML = `
      <div>
        <div class="name">${line.product.name}</div>
        <div class="unit-price">@ ${line.unit_price.toFixed(2)}</div>
      </div>
      <div class="qty-controls">
        <button data-action="minus">−</button>
        <span>${line.quantity}</span>
        <button data-action="plus">+</button>
      </div>
    `;
    row.querySelector('[data-action="minus"]').addEventListener("click", () => updateQty(line.product.id, -1));
    row.querySelector('[data-action="plus"]').addEventListener("click", () => updateQty(line.product.id, 1));
    container.appendChild(row);
  });

  const t = cartTotals();
  el("totalSubtotal").textContent = t.subtotal.toFixed(2);
  el("totalTax").textContent = t.tax.toFixed(2);
  el("totalDiscount").textContent = t.discount.toFixed(2);
  el("totalGrand").textContent = t.grand.toFixed(2);
  el("cartCount").textContent = cart.length ? `${cart.length} item(s)` : "";
  el("amountReceived").value = t.grand.toFixed(2);
}

// ---- Real-time "Today's Sales" widget ----
// Updates the instant a sale completes locally — whether it synced to the
// server or was queued offline — so the cashier always sees accurate,
// immediate feedback instead of waiting on a network round-trip.
function todayKey() {
  const d = new Date();
  return `ontpos_today_${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

function loadTodayStats() {
  try {
    const raw = localStorage.getItem(todayKey());
    return raw ? JSON.parse(raw) : { count: 0, total: 0, profit: 0 };
  } catch (e) { return { count: 0, total: 0, profit: 0 }; }
}

function saveTodayStats(stats) {
  try { localStorage.setItem(todayKey(), JSON.stringify(stats)); } catch (e) { /* ignore */ }
}

function renderTodayWidget() {
  const stats = loadTodayStats();
  const countEl = document.getElementById("todayCount");
  const totalEl = document.getElementById("todayTotal");
  const profitEl = document.getElementById("todayProfit");
  if (countEl) countEl.textContent = stats.count;
  if (totalEl) totalEl.textContent = stats.total.toFixed(2);
  if (profitEl) profitEl.textContent = (stats.profit || 0).toFixed(2);
}

/**
 * Profit for the lines just sold, using each product's cost_price — which
 * the server only sends to Manager/Admin sessions in the first place (see
 * pos_terminal/views.py), so this naturally computes to 0/skipped for any
 * role that shouldn't see margin data. Uses the pre-tax line subtotal, not
 * the tax-inclusive total, since VAT collected isn't profit — same formula
 * the analytics dashboard uses, so the two numbers agree.
 */
function computeCartProfit(cartLines) {
  let profit = 0;
  for (const line of cartLines) {
    const cost = line.product.cost_price;
    if (cost === null || cost === undefined) continue; // cashier session — no cost data available
    const lineSubtotal = line.quantity * line.unit_price - line.discount_amount;
    profit += lineSubtotal - (cost * line.quantity);
  }
  return profit;
}

function recordLocalSale(grandTotal, profitDelta = 0) {
  const stats = loadTodayStats();
  stats.count += 1;
  stats.total += grandTotal;
  stats.profit = (stats.profit || 0) + profitDelta;
  saveTodayStats(stats);
  renderTodayWidget();
}

/**
 * Reconciles the locally-tracked "Today's Sales" (and profit) widget
 * against the server's authoritative numbers. The widget is intentionally
 * localStorage-based so it updates instantly even offline (see
 * recordLocalSale above) — but that means it has no way to notice when the
 * underlying data changes from something else, e.g. an admin running
 * `clear_sales_data` on the server. Without this, the widget would show a
 * stale, too-high number forever until someone manually cleared their
 * browser storage. Only runs for roles that see the widget at all (it's
 * hidden for Cashiers), and only has any effect when online — offline, the
 * last-known local value stands.
 */
async function syncTodayWidgetWithServer() {
  if (!el("todayWidget") || !navigator.onLine) return;
  try {
    const resp = await fetch("/reports/today-summary/");
    if (!resp.ok) return;
    const server = await resp.json();
    if (server.profit === undefined) {
      // The endpoint responded but with no "profit" key at all — this means
      // the server is running an older reports/views.py that predates the
      // profit feature (deployed out of sync with the frontend files that
      // display it), NOT a bug in the widget itself. Surfacing this clearly
      // instead of silently rendering 0.00 forever, which is indistinguishable
      // from "profit is genuinely zero" otherwise.
      console.warn("ONTPoS: /reports/today-summary/ has no 'profit' field — " +
        "the server's reports/views.py is out of date. Redeploy it alongside " +
        "pos_terminal/views.py (which sends cost_price) for the profit widget to work.");
    }
    saveTodayStats({ count: server.count, total: server.total, profit: server.profit });
    renderTodayWidget();
  } catch (e) { /* offline or request failed — keep last known local value */ }
}

// ---- Real-time stock reflection ----
// Two layers: (1) an instant optimistic decrement on THIS terminal the
// moment a sale completes — synced or queued, it doesn't matter, the stock
// is committed either way — so the cashier never sees a stale count; and
// (2) a background refresh from the server so this terminal also picks up
// sales made on OTHER terminals sharing the same branch's stock.
function applyLocalStockDelta(cartLines) {
  cartLines.forEach((line) => {
    const product = findProduct(line.product.id);
    if (product && product.stock_qty !== null && product.stock_qty !== undefined) {
      product.stock_qty = Math.max(0, product.stock_qty - line.quantity);
    }
  });
  renderProductGrid();
}

async function refreshStockFromServer() {
  if (!navigator.onLine || !window.CURRENT_BRANCH_ID) return;
  try {
    const resp = await fetch(`/api/stock/for_branch/?branch=${window.CURRENT_BRANCH_ID}`);
    if (!resp.ok) return;
    const rows = await resp.json();
    const byProduct = {};
    rows.forEach((r) => { byProduct[r.product] = r.quantity; });
    PRODUCTS.forEach((p) => {
      if (byProduct[p.id] !== undefined) p.stock_qty = parseFloat(byProduct[p.id]);
    });
    renderProductGrid();
  } catch (e) { /* offline — keep last known values */ }
}

// Refresh whenever queued sales sync (this or another terminal), whenever
// the tab regains focus, and periodically while online as a safety net.
document.addEventListener("pos:sales-synced", refreshStockFromServer);
window.addEventListener("focus", refreshStockFromServer);
window.addEventListener("online", refreshStockFromServer);
setInterval(refreshStockFromServer, 20000);

// ---- Nav menu toggle ----
const navToggle = document.getElementById("navToggle");
const navMenu = document.getElementById("navMenu");
if (navToggle && navMenu) {
  navToggle.addEventListener("click", (e) => {
    e.stopPropagation();
    const isOpen = navMenu.classList.toggle("show");
    navToggle.setAttribute("aria-expanded", isOpen);
  });
  document.addEventListener("click", (e) => {
    if (!navMenu.contains(e.target) && e.target !== navToggle) {
      navMenu.classList.remove("show");
      navToggle.setAttribute("aria-expanded", "false");
    }
  });
}

// ---- Category filter ----
el("categoryScroller").addEventListener("click", (e) => {
  const chip = e.target.closest(".category-chip");
  if (!chip) return;
  document.querySelectorAll(".category-chip").forEach((c) => c.classList.remove("active"));
  chip.classList.add("active");
  activeCategory = chip.dataset.category;
  renderProductGrid();
});

el("searchInput").addEventListener("input", renderProductGrid);

// Barcode scanners act as fast keyboard input ending in Enter — detect burst typing
el("searchInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    renderProductGrid();
  }
});

el("clearCartBtn").addEventListener("click", () => { cart = []; renderCart(); });

// ---- Checkout / payment modal ----
el("checkoutBtn").addEventListener("click", () => {
  if (!cart.length) return;
  const problems = validateCartAgainstStock();
  if (problems.length) {
    showSaleError("Can't checkout — " + problems.join("; "));
    return;
  }
  resetMpesaState();
  el("paymentModal").classList.add("show");
});
el("cancelPaymentBtn").addEventListener("click", () => {
  resetMpesaState();
  el("paymentModal").classList.remove("show");
});

// ---- M-Pesa STK push: send, wait for the customer to approve, only then
// let the cashier complete the sale. This is the fix for "the app should
// initiate an STK push to pay" — previously a push was fired but the sale
// completed immediately regardless of whether the customer ever approved
// it on their phone, because there was nowhere to record the async
// callback's result against yet at that point in the flow.
let mpesaConfirmation = null; // { checkout_request_id, mpesa_receipt_number, phone } once confirmed
let mpesaPollTimer = null;

function resetMpesaState() {
  mpesaConfirmation = null;
  if (mpesaPollTimer) { clearInterval(mpesaPollTimer); mpesaPollTimer = null; }
  const statusEl = el("mpesaStatus");
  statusEl.className = "mpesa-status";
  statusEl.innerHTML = "";
  el("sendStkPushBtn").disabled = false;
  el("sendStkPushBtn").textContent = "📲 Send STK Push";
  el("mpesaManualRow").style.display = "none";
  el("mpesaManualCode").value = "";
}

function setMpesaStatus(kind, html) {
  const statusEl = el("mpesaStatus");
  statusEl.className = "mpesa-status show " + kind;
  statusEl.innerHTML = html;
}

// Manual confirmation code entry — the fix for "if STK push isn't available,
// let the cashier complete the sale with the M-Pesa confirmation code
// instead". Many shops don't have STK push configured at all and just take
// payments directly to their Till, with the customer reading out the SMS
// code (e.g. "QGR7XXXX1") they received. This works identically whether
// STK is unconfigured, failed, timed out, or the device is offline — it
// never depends on the network, since it's just recording what the cashier
// was told, the same way a manual till slip would.
el("showManualCodeLink").addEventListener("click", (e) => {
  e.preventDefault();
  el("mpesaManualRow").style.display = "block";
  el("mpesaManualCode").focus();
});

el("useManualCodeBtn").addEventListener("click", () => {
  const code = el("mpesaManualCode").value.trim().toUpperCase();
  const phone = el("mpesaPhone").value.trim();
  if (!code || code.length < 6) {
    setMpesaStatus("failed", "Enter the M-Pesa confirmation code from the customer's SMS (usually 10 characters).");
    return;
  }
  if (mpesaPollTimer) { clearInterval(mpesaPollTimer); mpesaPollTimer = null; }
  mpesaConfirmation = { checkout_request_id: "", mpesa_receipt_number: code, phone };
  setMpesaStatus("success", `✅ Recorded manually — code ${code}`);
  el("sendStkPushBtn").textContent = "✅ Paid";
});

el("sendStkPushBtn").addEventListener("click", async () => {
  const phone = el("mpesaPhone").value.trim();
  const t = cartTotals();
  if (!phone) {
    setMpesaStatus("failed", "Enter the customer's M-Pesa phone number first.");
    return;
  }

  if (!navigator.onLine) {
    // Can't reach Safaricom at all while offline — the manual confirmation
    // code entry below is the way to complete this sale; point the cashier
    // at it rather than leaving them stuck.
    setMpesaStatus("failed", "You're offline, so an STK push can't be sent. If the customer has already " +
      "paid to the till, use \u201cEnter confirmation code\u201d below instead.");
    el("mpesaManualRow").style.display = "block";
    return;
  }

  el("sendStkPushBtn").disabled = true;
  el("sendStkPushBtn").textContent = "Sending...";
  setMpesaStatus("pending", '<span class="spinner"></span>Sending payment request to customer\u2019s phone...');

  let resp, data;
  try {
    resp = await fetch("/integrations/mpesa/stk-push/", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": window.POSOffline.getCookie("csrftoken") },
      body: JSON.stringify({ phone, amount: Math.round(t.grand), account_reference: "POS-SALE" }),
    });
    data = await resp.json();
  } catch (e) {
    setMpesaStatus("failed", "Couldn't reach the payment service. Check your connection, or use " +
      "\u201cEnter confirmation code\u201d below if the customer already paid.");
    el("sendStkPushBtn").disabled = false;
    el("sendStkPushBtn").textContent = "🔁 Retry STK Push";
    el("mpesaManualRow").style.display = "block";
    return;
  }

  if (data.not_configured) {
    setMpesaStatus("failed", "M-Pesa STK push isn't set up for this branch yet — ask an Admin to add Till " +
      "details under Branch settings. You can still complete this sale below if the customer pays to the " +
      "till directly and gives you the confirmation code.");
    el("sendStkPushBtn").disabled = false;
    el("sendStkPushBtn").textContent = "🔁 Retry STK Push";
    el("mpesaManualRow").style.display = "block";
    return;
  }
  if (!data.success) {
    setMpesaStatus("failed", "Failed to send: " + (data.error || "unknown error") +
      ". You can still complete this sale below with the confirmation code if the customer already paid.");
    el("sendStkPushBtn").disabled = false;
    el("sendStkPushBtn").textContent = "🔁 Retry STK Push";
    el("mpesaManualRow").style.display = "block";
    return;
  }

  setMpesaStatus("pending", '<span class="spinner"></span>Waiting for the customer to enter their M-Pesa PIN...');
  pollMpesaStatus(data.checkout_request_id, phone);
});

function pollMpesaStatus(checkoutRequestId, phone) {
  let attempts = 0;
  const maxAttempts = 30; // ~60s at 2s intervals — STK prompts expire around then anyway
  mpesaPollTimer = setInterval(async () => {
    attempts++;
    try {
      const resp = await fetch(`/integrations/mpesa/status/${checkoutRequestId}/`);
      const data = await resp.json();
      if (data.status === "success") {
        clearInterval(mpesaPollTimer); mpesaPollTimer = null;
        mpesaConfirmation = { checkout_request_id: checkoutRequestId,
          mpesa_receipt_number: data.mpesa_receipt_number, phone };
        setMpesaStatus("success", `✅ Payment received (Receipt: ${data.mpesa_receipt_number})`);
        el("sendStkPushBtn").textContent = "✅ Paid";
        return;
      }
      if (data.status === "failed") {
        clearInterval(mpesaPollTimer); mpesaPollTimer = null;
        setMpesaStatus("failed", "Payment was not completed" +
          (data.result_description ? `: ${data.result_description}` : " (declined, cancelled, or timed out)."));
        el("sendStkPushBtn").disabled = false;
        el("sendStkPushBtn").textContent = "🔁 Retry STK Push";
        return;
      }
    } catch (e) { /* transient — keep polling until maxAttempts */ }

    if (attempts >= maxAttempts) {
      clearInterval(mpesaPollTimer); mpesaPollTimer = null;
      setMpesaStatus("failed", "No response yet. The customer may not have seen the prompt — " +
        "check with them or try again.");
      el("sendStkPushBtn").disabled = false;
      el("sendStkPushBtn").textContent = "🔁 Retry STK Push";
    }
  }, 2000);
}

el("paymentMethod").addEventListener("change", () => {
  const method = el("paymentMethod").value;
  el("mpesaPhoneRow").style.display = method === "mpesa" ? "block" : "none";
  el("creditDueRow").style.display = method === "credit" ? "block" : "none";
  resetMpesaState();
});

el("customerSelect").addEventListener("change", () => {
  el("newCustomerRow").style.display = el("customerSelect").value === "__new__" ? "block" : "none";
});

/** Creates the customer via API if the cashier chose "+ Add new customer".
 * Falls back gracefully to a walk-in sale if offline or the call fails. */
async function resolveCustomerId() {
  if (el("customerSelect").value !== "__new__") {
    return el("customerSelect").value || null;
  }
  const name = el("newCustomerName").value.trim();
  const phone = el("newCustomerPhone").value.trim();
  if (!name || !phone) return null;
  try {
    const resp = await fetch("/api/customers/get_or_create/", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": window.POSOffline.getCookie("csrftoken") },
      body: JSON.stringify({ name, phone }),
    });
    if (!resp.ok) return null;
    const data = await resp.json();
    if (data.created) {
      CUSTOMERS.push({ id: data.id, name: data.name, phone: data.phone, email: data.email || "" });
    }
    return data.id;
  } catch (e) {
    return null; // offline or network error — proceed as walk-in
  }
}

el("confirmPaymentBtn").addEventListener("click", async () => {
  // Re-check right before submitting — stock_qty may have changed (e.g. a
  // background refresh, or the cashier lingered on the payment modal) since
  // the cart was last validated when the checkout button was clicked. This
  // is the last line of defense before anything gets queued or printed.
  const stockProblems = validateCartAgainstStock();
  if (stockProblems.length) {
    el("paymentModal").classList.remove("show");
    showSaleError("Can't complete sale — " + stockProblems.join("; "));
    return;
  }

  const t = cartTotals();
  const method = el("paymentMethod").value;

  if (method === "mpesa" && !mpesaConfirmation) {
    setMpesaStatus("failed", "Send the STK push and wait for the customer to approve payment, or enter " +
      "the M-Pesa confirmation code manually, before completing this sale.");
    el("mpesaManualRow").style.display = "block";
    return;
  }

  const customerId = await resolveCustomerId();

  const saleData = {
    customer_id: customerId ? parseInt(customerId) : null,
    is_credit_sale: method === "credit",
    due_date: method === "credit" ? el("creditDueDate").value || null : null,
    client_uuid: window.POSOffline.uuidv4(),
    cart_items: cart.map((l) => ({
      product_id: l.product.id, quantity: l.quantity,
      unit_price: l.unit_price, discount_amount: l.discount_amount,
    })),
    payments: [{
      method,
      amount: parseFloat(el("amountReceived").value || t.grand),
      mpesa_phone: method === "mpesa" ? mpesaConfirmation.phone : "",
      mpesa_receipt_number: method === "mpesa" ? mpesaConfirmation.mpesa_receipt_number : "",
      mpesa_checkout_request_id: method === "mpesa" ? mpesaConfirmation.checkout_request_id : "",
      mpesa_status: method === "mpesa" ? "success" : "",
    }],
  };

  const result = await window.POSOffline.checkoutSale(saleData);

  if (result.error) {
    // A real server-side rejection (bad data, permission, etc) — not a
    // connectivity problem. Show the actual reason; don't clear the cart
    // or print a receipt for a sale that didn't go through.
    el("paymentModal").classList.remove("show");
    showSaleError(result.detail);
    return;
  }

  recordLocalSale(t.grand, computeCartProfit(cart));
  applyLocalStockDelta(cart);
  printReceipt(saleData, t, result, method, customerId);
  resetMpesaState();
  el("paymentModal").classList.remove("show");
  cart = [];
  renderCart();

  if (!result.synced) {
    showOfflineBanner(true);
  }
});

function printReceipt(saleData, totals, result, method, customerId) {
  const lines = cart.map((l) =>
    `<div class="line"><span>${l.product.name} x${l.quantity}</span><span>${(l.quantity * l.unit_price).toFixed(2)}</span></div>`
  ).join("");
  const methodLabels = { cash: "Cash", mpesa: "M-Pesa", card: "Card", credit: "On Credit" };
  const customer = customerId ? CUSTOMERS.find((c) => c.id === parseInt(customerId)) : null;
  const receipt = el("receiptTemplate");
  receipt.innerHTML = `
    <div class="receipt-brand">${window.CURRENT_BRANCH}</div>
    <div style="text-align:center;">${window.CURRENT_BRANCH_ADDRESS}</div>
    <div style="text-align:center;">Tel: ${window.CURRENT_BRANCH_PHONE}</div>
    <hr>
    ${lines}
    <hr>
    <div class="line"><span>Subtotal</span><span>${totals.subtotal.toFixed(2)}</span></div>
    <div class="line"><span>Tax</span><span>${totals.tax.toFixed(2)}</span></div>
    <div class="line"><strong>Total</strong><strong>${totals.grand.toFixed(2)}</strong></div>
    <hr>
    <div class="line"><span>Payment</span><span>${methodLabels[method] || method}</span></div>
    ${customer ? `<div class="line"><span>Customer</span><span>${customer.name}</span></div>` : ""}
    <div class="line"><span>Served by</span><span>${window.CURRENT_CASHIER}</span></div>
    <hr>
    <div style="text-align:center;">${result.synced ? "Thank you for shopping with us!" : "Queued — will sync"}</div>
    <div style="text-align:center;font-size:9px;margin-top:8px;color:#888;">
      Developer: ONTPoS Softwares<br>0727825332 · info@ontnets.co.ke
    </div>
  `;
  window.print();
}

function showOfflineBanner(force) {
  const banner = el("offlineBanner");
  if (force || !navigator.onLine) banner.classList.add("show");
  else banner.classList.remove("show");
}
window.addEventListener("online", () => showOfflineBanner(false));
window.addEventListener("offline", () => showOfflineBanner(true));
document.addEventListener("pos:sales-synced", () => showOfflineBanner(false));

function showSaleError(message) {
  const banner = el("errorBanner");
  banner.textContent = `✕ Sale not completed: ${message}`;
  banner.classList.add("show");
}
el("errorBanner").addEventListener("click", () => el("errorBanner").classList.remove("show"));

// A sale that was queued while offline can still fail once it actually
// reaches the server (e.g. the item went out of stock in the meantime).
// That's a real, separate event from "we're offline" — surface it clearly
// rather than letting it disappear silently.
document.addEventListener("pos:sale-sync-failed", (e) => {
  showSaleError(`a queued sale could not sync — ${e.detail.reason}`);
});

// init
showOfflineBanner(!navigator.onLine);
renderProductGrid();
renderCart();
renderTodayWidget();
syncTodayWidgetWithServer();
setInterval(syncTodayWidgetWithServer, 20000);
window.addEventListener("focus", syncTodayWidgetWithServer);
window.addEventListener("online", syncTodayWidgetWithServer);
document.addEventListener("pos:sales-synced", syncTodayWidgetWithServer);
