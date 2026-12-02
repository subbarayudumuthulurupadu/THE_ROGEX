// Collection filters and instant search.
const productCards = [...document.querySelectorAll(".product-card")];
const searchBox = document.querySelector("#search-box");
const searchMessage = document.querySelector("#search-message");
let selectedCollection = "all";
let selectedAudience = "all";
let selectedNewOnly = false;
function filterProducts() {
  if (!productCards.length) return;
  const term = (searchBox?.value || "").trim().toLowerCase();
  let visible = 0;
  productCards.forEach((card) => {
    const matchesCollection = selectedCollection === "all" || card.dataset.collection === selectedCollection;
    const matchesAudience = selectedAudience === "all" || card.dataset.audience === selectedAudience || card.dataset.audience === "Unisex";
    const matchesNew = !selectedNewOnly || card.dataset.isNew === "true";
    const matchesText = card.dataset.search.toLowerCase().includes(term);
    card.hidden = !(matchesCollection && matchesAudience && matchesNew && matchesText);
    if (!card.hidden) visible += 1;
  });
  if (searchMessage) searchMessage.textContent = visible ? `${visible} product${visible === 1 ? "" : "s"} shown` : "No products found. Try another collection or search.";
}
searchBox?.addEventListener("input", filterProducts);
document.querySelectorAll(".collection-tab").forEach((button) => button.addEventListener("click", () => {
  selectedAudience = "all"; selectedNewOnly = false;
  selectedCollection = button.dataset.collection;
  document.querySelectorAll(".collection-tab").forEach((tab) => tab.classList.toggle("active", tab === button));
  filterProducts();
}));
document.querySelectorAll("[data-audience]").forEach((button) => button.addEventListener("click", () => {
  selectedCollection = "all"; selectedNewOnly = false; selectedAudience = button.dataset.audience;
  document.querySelectorAll(".collection-tab").forEach((tab) => tab.classList.toggle("active", tab.dataset.collection === "all"));
  filterProducts(); document.querySelector("#collections")?.scrollIntoView({behavior:"smooth"});
}));
document.querySelectorAll("[data-new-only]").forEach((button) => button.addEventListener("click", () => {
  selectedCollection = "all"; selectedAudience = "all"; selectedNewOnly = true;
  document.querySelectorAll(".collection-tab").forEach((tab) => tab.classList.toggle("active", tab.dataset.collection === "all"));
  filterProducts(); document.querySelector("#collections")?.scrollIntoView({behavior:"smooth"});
}));
filterProducts();

// Slide-out cart drawer.
const drawer = document.querySelector("#cart-drawer");
const drawerItems = document.querySelector("#drawer-items");
function openCart() {
  if (!drawer) return;
  document.body.classList.add("cart-open");
  drawer.setAttribute("aria-hidden", "false");
}
function closeCart() {
  document.body.classList.remove("cart-open");
  drawer?.setAttribute("aria-hidden", "true");
}
document.querySelectorAll("[data-cart-open]").forEach((link) => link.addEventListener("click", (event) => {
  if (!drawer) return;
  event.preventDefault(); openCart();
}));
document.querySelectorAll("[data-cart-close]").forEach((button) => button.addEventListener("click", closeCart));
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeCart(); });
function rupees(amount) { return `₹${Math.round(Number(amount))}`; }
function makeText(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = text;
  return node;
}
function drawCart(data) {
  if (!drawerItems) return;
  drawerItems.replaceChildren();
  if (!data.items.length) drawerItems.append(makeText("p", "drawer-empty", "Your cart is empty."));
  data.items.forEach((item) => {
    const row = document.createElement("article"); row.className = "drawer-item";
    const product = document.createElement("div"); product.className = "drawer-product";
    product.append(makeText("strong", "", item.name));
    product.append(makeText("small", "", `Size ${item.size} · ${item.color} · ${rupees(item.price)}`));
    const controls = document.createElement("div"); controls.className = "quantity-controls";
    const minus = makeText("button", "", "−"); minus.type="button"; minus.dataset.cartChange="-1"; minus.dataset.key=item.key; minus.setAttribute("aria-label","Decrease quantity");
    const quantity = makeText("span", "", String(item.quantity));
    const plus = makeText("button", "", "+"); plus.type="button"; plus.dataset.cartChange="1"; plus.dataset.key=item.key; plus.setAttribute("aria-label","Increase quantity");
    controls.append(minus, quantity, plus);
    row.append(product, controls, makeText("strong", "drawer-line-total", rupees(item.line_total)));
    drawerItems.append(row);
  });
  const count = document.querySelector("#cart-count"); if (count) count.textContent = data.count;
  const total = document.querySelector("#drawer-total"); if (total) total.textContent = rupees(data.total);
}
document.querySelectorAll(".add-form").forEach((form) => form.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const response = await fetch(form.action, {method:"POST",body:new FormData(form),headers:{"X-Requested-With":"XMLHttpRequest","Accept":"application/json"}});
    if (response.ok) { drawCart(await response.json()); openCart(); }
  } catch (_error) { form.submit(); }
}));
drawer?.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-cart-change]"); if (!button) return;
  const response = await fetch("/cart/change", {method:"POST",headers:{"Content-Type":"application/json","Accept":"application/json"},body:JSON.stringify({key:button.dataset.key,change:button.dataset.cartChange})});
  if (response.ok) drawCart(await response.json());
});

// Refresh a customer's status badges and order totals periodically while the dashboard is open.
if (document.querySelector("[data-order-id]")) {
  async function refreshOrders() {
    try {
      const response = await fetch("/api/my-orders", {headers:{Accept:"application/json"},cache:"no-store"});
      if (!response.ok) return;
      const data = await response.json(); const counts = data.counts || {};
      document.querySelectorAll("[data-count-status]").forEach((el) => { el.textContent = counts[el.dataset.countStatus] ?? 0; });
      const total = Object.values(counts).reduce((sum, value) => sum + Number(value), 0);
      const totalElement = document.querySelector('[data-stat="total"]'); if (totalElement) totalElement.textContent = total;
      data.orders.forEach((order) => {
        const card = document.querySelector(`[data-order-id="${order.id}"]`); if (!card) return;
        const status = card.querySelector("[data-order-status]");
        if (status && status.textContent.trim() !== order.status) {
          status.textContent = order.status; status.className = `status-pill status-${order.status.toLowerCase()}`;
          status.animate([{transform:"scale(.92)",opacity:.6},{transform:"scale(1)",opacity:1}],{duration:260});
        }
        const payment = card.querySelector("[data-payment-status]"); if (payment) payment.textContent = order.payment_status;
        const tracking = card.querySelector("[data-tracking]");
        if (tracking) {
          tracking.replaceChildren();
          if (order.tracking_code) { tracking.append(document.createTextNode("Tracking · ")); const strong=document.createElement("strong"); strong.textContent=order.tracking_code; tracking.append(strong); }
        }
      });
    } catch (_error) { /* Keep the rendered page usable if offline. */ }
  }
  window.setInterval(refreshOrders, 15000);
}
