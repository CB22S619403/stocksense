// StockSense AI - frontend. Talks to the Flask API in app.py.
let items = [];
let sel = 0;
let alertMessage = "";

const $ = (id) => document.getElementById(id);
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function api(url, method = "GET", body) {
  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  return res.json();
}

function say(id, text) {
  $(id).textContent = text;
  setTimeout(() => ($(id).textContent = ""), 3500);
}

// ---------- load + draw everything ----------
async function refresh() {
  items = await api("/api/items");
  if (sel >= items.length) sel = 0;
  drawSummary();
  drawTable();
  drawReorder();
  drawSelects();
  drawChart();
  await drawAlerts();
}

function drawSummary() {
  $("sItems").textContent = items.length;
  $("sReorder").textContent = items.filter((i) => i.status !== "ok").length;
  $("sDemand").textContent = items.reduce((a, i) => a + i.total, 0);
}

function drawTable() {
  $("rows").innerHTML = items.map((it, i) => `
    <tr tabindex="0" data-i="${i}" class="${i === sel ? "sel" : ""}">
      <td><b>${esc(it.name)}</b></td>
      <td>${it.stock}</td>
      <td>${it.per_day}</td>
      <td>${it.total}</td>
      <td>${it.left > 99 ? "99+" : it.left}</td>
      <td><span class="pill ${it.status}">${it.label}</span></td>
    </tr>`).join("");
}

function drawReorder() {
  const list = items.filter((i) => i.status !== "ok" && i.need > 0);
  $("reorder").innerHTML = list.length
    ? list.map((i) => `<li><b>${esc(i.name)}</b>: order <b>${i.need}</b> units<br>
        <small>${i.left} days of stock left, supplier takes ${i.lead} days</small></li>`).join("")
    : "<li>Nothing to reorder. All stock levels are healthy.</li>";
}

function drawSelects() {
  const opts = items.map((it) => `<option value="${it.id}">${esc(it.name)}</option>`).join("");
  ["saleItem", "recvItem"].forEach((id) => {
    const keep = $(id).value;
    $(id).innerHTML = opts;
    if (keep) $(id).value = keep;
  });
}

function drawChart() {
  const it = items[sel];
  if (!it) return;
  $("chartTitle").textContent = it.name + ": sales and forecast";
  const vals = [...it.history, ...it.days];
  const max = Math.max(...vals, 1), W = 420, H = 200, bw = 22, gap = 7;
  let svg = `<svg viewBox="0 0 ${W} ${H + 24}" role="img" aria-label="Sales and forecast for ${esc(it.name)}">`;
  vals.forEach((v, i) => {
    const h = (v / max) * (H - 20);
    const x = 8 + i * (bw + gap) + (i >= 7 ? 10 : 0);
    const color = i < 7 ? "var(--plum)" : "var(--gold)";
    svg += `<rect x="${x}" y="${H - h}" width="${bw}" height="${h}" fill="${color}"/>
            <text x="${x + bw / 2}" y="${H - h - 4}" font-size="11" text-anchor="middle" fill="currentColor">${v}</text>`;
  });
  svg += `<text x="${8 + 3 * (bw + gap)}" y="${H + 16}" font-size="12" text-anchor="middle" fill="gray">Past</text>
          <text x="${18 + 10.5 * (bw + gap)}" y="${H + 16}" font-size="12" text-anchor="middle" fill="gray">Forecast</text></svg>`;
  $("chart").innerHTML = svg;
}

// ---------- owner alerts ----------
async function drawAlerts() {
  const data = await api("/api/alerts");
  alertMessage = data.message;
  $("alertCard").classList.toggle("fine", data.lines.length === 0);
  $("alertHead").textContent = data.lines.length ? `Owner alerts (${data.lines.length})` : "Owner alerts";
  $("alertList").innerHTML = data.lines.length
    ? data.lines.map((l) => `<div class="al ${l.startsWith("URGENT") ? "bad" : "warn"}">${esc(l)}</div>`).join("")
    : '<div class="al ok">All stock levels are healthy. No alerts for the owner.</div>';
  updateWhatsApp();
}

function updateWhatsApp() {
  const phone = $("ownPhone").value.replace(/\D/g, "");
  $("sendWa").href = `https://wa.me/${phone}?text=${encodeURIComponent(alertMessage)}`;
}

async function loadOwner() {
  const o = await api("/api/owner");
  $("ownPhone").value = o.phone;
  $("ownMail").value = o.email;
}

// ---------- events ----------
$("rows").addEventListener("click", (e) => {
  const row = e.target.closest("tr");
  if (row) { sel = +row.dataset.i; drawTable(); drawChart(); }
});
$("rows").addEventListener("keydown", (e) => {
  if (e.key === "Enter") e.target.click();
});

$("fSale").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = +$("saleItem").value;
  await api(`/api/items/${id}/sales`, "POST", { qty: +$("saleQty").value });
  sel = Math.max(0, items.findIndex((i) => i.id === id));
  $("saleQty").value = "";
  await refresh();
  say("m1", "Sales saved. Forecast updated.");
});

$("fAdd").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api("/api/items", "POST", {
    name: $("newName").value, stock: +$("newStock").value,
    lead: +$("newLead").value, avg: +$("newAvg").value,
  });
  e.target.reset();
  $("newLead").value = 2;
  await refresh();
  sel = items.length - 1;
  drawTable(); drawChart();
  say("m2", "Item added.");
});

$("fRecv").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api(`/api/items/${$("recvItem").value}/receive`, "POST", { qty: +$("recvQty").value });
  $("recvQty").value = "";
  await refresh();
  say("m3", "Stock updated.");
});

$("reset").addEventListener("click", async () => {
  await api("/api/reset", "POST");
  sel = 0;
  await refresh();
  say("m3", "Sample data restored.");
});

["ownPhone", "ownMail"].forEach((id) =>
  $(id).addEventListener("input", async () => {
    await api("/api/owner", "POST", { phone: $("ownPhone").value, email: $("ownMail").value });
    updateWhatsApp();
  })
);

$("sendMail").addEventListener("click", async () => {
  const r = await api("/api/alerts/send", "POST");
  say("m0", r.info);
});

loadOwner();
refresh();
