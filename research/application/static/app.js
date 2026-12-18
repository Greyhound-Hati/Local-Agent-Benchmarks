"use strict";

// --- helpers -----------------------------------------------------------------

const $ = (sel) => document.querySelector(sel);

function esc(value) {
  return String(value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[ch]);
}

function fmtCents(cents) {
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(cents);
  return `${sign}$${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

let bannerTimer = null;
function showBanner(message, kind) {
  const el = $("#banner");
  el.textContent = message;
  el.className = "banner" + (kind === "ok" ? " ok" : "");
  clearTimeout(bannerTimer);
  bannerTimer = setTimeout(() => el.classList.add("hidden"), 5000);
}

let loadingCount = 0;
async function withLoading(fn) {
  loadingCount += 1;
  $("#loading").classList.remove("hidden");
  try {
    return await fn();
  } finally {
    loadingCount -= 1;
    if (loadingCount === 0) $("#loading").classList.add("hidden");
  }
}

async function api(path, options) {
  const opts = Object.assign({ headers: {} }, options || {});
  if (opts.body !== undefined && typeof opts.body !== "string") {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch (_) { /* non-JSON (CSV) */ }
  if (!res.ok) {
    const msg = (data && data.error) || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

function fail(err) { showBanner(err.message, "err"); }

// --- tabs ----------------------------------------------------------------------

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    document.querySelectorAll(".view").forEach((v) => v.classList.add("hidden"));
    const view = $("#view-" + btn.dataset.view);
    view.classList.remove("hidden");
    if (btn.dataset.view === "catalog") loadCatalogView();
    if (btn.dataset.view === "report") loadReport();
    if (btn.dataset.view === "customers") loadCustomers();
    if (btn.dataset.view === "packages") loadPackages();
  });
});

// --- projects --------------------------------------------------------------------

async function loadProjects() {
  const data = await api("/api/projects");
  const tbody = $("#projects-table tbody");
  tbody.innerHTML = "";
  for (const p of data.projects) {
    const tr = document.createElement("tr");
    const cells = [p.project_id, p.name, String(p.estimate_count)];
    for (const c of cells) {
      const td = document.createElement("td");
      td.textContent = c;
      tr.appendChild(td);
    }
    const action = document.createElement("td");
    const link = document.createElement("button");
    link.className = "linklike";
    link.textContent = "Open";
    link.addEventListener("click", () => openProject(p.project_id));
    action.appendChild(link);
    tr.appendChild(action);
    tbody.appendChild(tr);
  }
}

$("#project-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  try {
    await withLoading(() => api("/api/projects", {
      method: "POST",
      body: { project_id: $("#proj-id").value, name: $("#proj-name").value },
    }));
    showBanner(`Created project ${$("#proj-id").value.trim()}`, "ok");
    $("#project-form").reset();
    await loadProjects();
  } catch (err) { fail(err); }
});

// --- estimate editor state --------------------------------------------------------

let editorCatalog = [];   // [{sku, name, available, unit_price_cents}]
let editorRequests = {};  // {sku: quantity}
let currentProject = null;
let lineDraft = [];  // pending room-based lines awaiting save

async function openProject(projectId) {
  try {
    await withLoading(async () => {
      currentProject = projectId;
      $("#project-detail").classList.remove("hidden");
      $("#detail-title").textContent = `Project ${projectId}`;
      const catalogData = await api("/api/catalog");
      editorCatalog = catalogData.items.map((r) => Object.assign({}, r));
      editorRequests = {};
      renderCatalogEditor();
      renderRequestsEditor();
      await loadRevisions(projectId);
      $("#estimate-detail").classList.add("hidden");
      lineDraft = [];
      await loadRa08Panel(projectId);
    });
  } catch (err) { fail(err); }
}

// --- RA08 project panel ------------------------------------------------------

async function loadRa08Panel(projectId) {
  const detail = await api(`/api/projects/${encodeURIComponent(projectId)}`);
  const settings = await api("/api/settings");
  $("#tax-bps").value = String(settings.tax_bps);
  const stageInfo = await api(
      `/api/projects/${encodeURIComponent(projectId)}/stage`);
  $("#stage-line").textContent = `Stage: ${detail.stage}`;
  const sel = $("#stage-select");
  sel.innerHTML = "";
  for (const next of stageInfo.allowed_next) {
    const opt = document.createElement("option");
    opt.value = next; opt.textContent = next;
    sel.appendChild(opt);
  }

  const custData = await api("/api/customers");
  const csel = $("#customer-select");
  csel.innerHTML = "";
  const noneOpt = document.createElement("option");
  noneOpt.value = ""; noneOpt.textContent = "(no customer)";
  csel.appendChild(noneOpt);
  for (const c of custData.customers) {
    const opt = document.createElement("option");
    opt.value = c.customer_id; opt.textContent = `${c.customer_id} — ${c.name}`;
    if (detail.customer_id === c.customer_id) opt.selected = true;
    csel.appendChild(opt);
  }

  await loadFinancials(projectId);
  await loadLines(projectId);
  await refreshLineRevisionOptions(projectId);
  await loadChangeOrders(projectId);
  $("#proposal-link").href = `/api/projects/${encodeURIComponent(projectId)}/proposal`;
  await loadExpenses(projectId);
  await loadPayments(projectId);
  await loadJobCostReport(projectId);
}

// --- RA12: actual costs, payments and job-cost report -----------------------

async function loadExpenses(projectId) {
  const data = await api(`/api/projects/${encodeURIComponent(projectId)}/expenses`);
  const tbody = $("#expenses-table tbody");
  tbody.innerHTML = "";
  for (const e of data.expenses) {
    const tr = document.createElement("tr");
    for (const v of [e.txn_ref, e.category, e.description, e.txn_date,
                     fmtCents(e.amount_cents)]) {
      const td = document.createElement("td");
      td.textContent = v;
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
}

async function loadPayments(projectId) {
  const data = await api(`/api/projects/${encodeURIComponent(projectId)}/payments`);
  const tbody = $("#payments-table tbody");
  tbody.innerHTML = "";
  for (const p of data.payments) {
    const tr = document.createElement("tr");
    for (const v of [p.txn_ref, p.description, p.txn_date,
                     fmtCents(p.amount_cents)]) {
      const td = document.createElement("td");
      td.textContent = v;
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
}

async function loadJobCostReport(projectId) {
  const line = $("#jobcost-line");
  try {
    const r = await api(`/api/projects/${encodeURIComponent(projectId)}/job-cost-report`);
    line.textContent =
        `Revenue: ${fmtCents(r.revenue_cents)} · Est. costs: ${fmtCents(r.estimated_direct_cost_cents)}` +
        ` · Actual costs: ${fmtCents(r.actual_cost_cents)}` +
        ` · Variance: ${fmtCents(r.cost_variance_cents)}` +
        ` · Actual profit: ${fmtCents(r.actual_gross_profit_cents)} (${r.actual_margin_bps} bps)` +
        ` · Total w/ tax: ${fmtCents(r.total_with_tax_cents)}` +
        ` · Paid: ${fmtCents(r.payments_received_cents)}` +
        ` · Balance due: ${fmtCents(r.balance_due_cents)}`;
  } catch (err) {
    line.textContent = err.message;  // e.g. project without an estimate yet
  }
}

$("#exp-add").addEventListener("click", async () => {
  const ref = $("#exp-ref").value.trim();
  const category = $("#exp-category").value;
  const desc = $("#exp-desc").value.trim();
  const date = $("#exp-date").value;
  const amount = parseInt($("#exp-amount").value, 10);
  if (!ref || !desc || !date || !Number.isInteger(amount) || amount <= 0) {
    showBanner("Expense needs ref, description, date and positive amount", "err");
    return;
  }
  try {
    await withLoading(() => api(
        `/api/projects/${encodeURIComponent(currentProject)}/expenses`,
        { method: "POST", body: { txn_ref: ref, category, description: desc,
                                  txn_date: date, amount_cents: amount } }));
    showBanner("Expense recorded", "ok");
    $("#exp-ref").value = ""; $("#exp-desc").value = "";
    $("#exp-date").value = ""; $("#exp-amount").value = "";
    await loadExpenses(currentProject);
    await loadJobCostReport(currentProject);
  } catch (err) { fail(err); }
});

$("#pay-add").addEventListener("click", async () => {
  const ref = $("#pay-ref").value.trim();
  const desc = $("#pay-desc").value.trim();
  const date = $("#pay-date").value;
  const amount = parseInt($("#pay-amount").value, 10);
  if (!ref || !desc || !date || !Number.isInteger(amount) || amount <= 0) {
    showBanner("Payment needs ref, description, date and positive amount", "err");
    return;
  }
  try {
    await withLoading(() => api(
        `/api/projects/${encodeURIComponent(currentProject)}/payments`,
        { method: "POST", body: { txn_ref: ref, description: desc,
                                  txn_date: date, amount_cents: amount } }));
    showBanner("Payment recorded", "ok");
    $("#pay-ref").value = ""; $("#pay-desc").value = "";
    $("#pay-date").value = ""; $("#pay-amount").value = "";
    await loadPayments(currentProject);
    await loadJobCostReport(currentProject);
  } catch (err) { fail(err); }
});

async function loadFinancials(projectId) {
  const fin = await api(`/api/projects/${encodeURIComponent(projectId)}/financials`);
  $("#financials-line").textContent =
      `Revenue: ${fmtCents(fin.revenue_cents)} · Tax: ${fmtCents(fin.tax_cents)}` +
      ` · Est. costs: ${fmtCents(fin.direct_cost_cents)}` +
      ` · Est. profitability: ${fmtCents(fin.gross_profit_cents)}` +
      ` (${fin.margin_bps} bps)`;
}

// RA10: room lines are immutable per revision — offer only revisions that
// have no saved lines yet (the latest revision is the usual target).
async function refreshLineRevisionOptions(projectId) {
  const sel = $("#line-revision");
  if (!sel) return;
  // GET .../estimates returns the latest estimate object, not a revision
  // list; the revision history lives on the project detail endpoint.
  const revs = await api(`/api/projects/${encodeURIComponent(projectId)}`);
  sel.innerHTML = "";
  for (const r of revs.revisions) {
    const existing = await api(
        `/api/projects/${encodeURIComponent(projectId)}/lines?revision=${r.revision}`);
    if (existing.lines.length === 0) {
      const opt = document.createElement("option");
      opt.value = String(r.revision);
      opt.textContent = `Revision ${r.revision}`;
      sel.appendChild(opt);
    }
  }
}

async function loadLines(projectId) {
  let lines = [];
  try {
    const data = await api(`/api/projects/${encodeURIComponent(projectId)}/lines`);
    lines = data.lines;
  } catch (err) { lines = []; }  // no estimates saved yet
  const tbody = $("#lines-table tbody");
  tbody.innerHTML = "";
  for (const l of lines) {
    const tr = document.createElement("tr");
    for (const v of [l.room_id, l.kind, l.description, l.quantity,
                     fmtCents(l.unit_cost_cents), fmtCents(l.line_total_cents)]) {
      const td = document.createElement("td");
      td.textContent = v;
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
}

async function loadChangeOrders(projectId) {
  const data = await api(
      `/api/projects/${encodeURIComponent(projectId)}/change-orders`);
  const tbody = $("#change-orders-table tbody");
  tbody.innerHTML = "";
  for (const co of data.change_orders) {
    const tr = document.createElement("tr");
    for (const v of [co.change_order_id, co.description,
                     fmtCents(co.amount_cents), co.state]) {
      const td = document.createElement("td");
      td.textContent = v;
      tr.appendChild(td);
    }
    if (co.state === "pending") {
      for (const state of ["approved", "rejected"]) {
        const td = document.createElement("td");
        const btn = document.createElement("button");
        btn.className = "linklike";
        btn.textContent = state[0].toUpperCase() + state.slice(1);
        btn.addEventListener("click", async () => {
          try {
            await withLoading(() => api(
                `/api/change-orders/${co.change_order_id}/state`,
                { method: "POST", body: { state } }));
            showBanner(`Change order ${co.change_order_id} ${state}`, "ok");
            await loadChangeOrders(projectId);
            await loadFinancials(projectId);
          } catch (err) { fail(err); }
        });
        td.appendChild(btn);
        tr.appendChild(td);
      }
    }
    tbody.appendChild(tr);
  }
}

$("#stage-btn").addEventListener("click", async () => {
  try {
    await withLoading(() => api(
        `/api/projects/${encodeURIComponent(currentProject)}/stage`,
        { method: "POST", body: { stage: $("#stage-select").value } }));
    showBanner("Stage updated", "ok");
    await loadRa08Panel(currentProject);
  } catch (err) { fail(err); }
});

$("#customer-btn").addEventListener("click", async () => {
  const value = $("#customer-select").value;
  try {
    await withLoading(() => api(
        `/api/projects/${encodeURIComponent(currentProject)}/customer`,
        { method: "POST", body: { customer_id: value || null } }));
    showBanner("Customer linked", "ok");
    await loadRa08Panel(currentProject);
  } catch (err) { fail(err); }
});

$("#line-add").addEventListener("click", () => {
  const room = $("#line-room").value.trim();
  const kind = $("#line-kind").value;
  const desc = $("#line-desc").value.trim();
  const qty = parseInt($("#line-qty").value, 10);
  const cost = parseInt($("#line-cost").value, 10);
  if (!room || !desc || !Number.isInteger(qty) || qty <= 0 ||
      !Number.isInteger(cost) || cost < 0) {
    showBanner("Line needs room, description, qty > 0 and non-negative cost", "err");
    return;
  }
  lineDraft.push({ room_id: room, kind, description: desc,
                  quantity: qty, unit_cost_cents: cost });
  $("#line-room").value = ""; $("#line-desc").value = "";
  $("#line-qty").value = ""; $("#line-cost").value = "";
});

$("#line-save").addEventListener("click", async () => {
  if (lineDraft.length === 0) {
    showBanner("No pending lines to save", "err");
    return;
  }
  let revision = $("#line-revision").value.trim();
  if (!revision) {
    // RA10: pick the latest revision that has no saved lines yet.
    const revs = await api(`/api/projects/${encodeURIComponent(currentProject)}`);
    if (revs.revisions.length === 0) {
      showBanner("Save an estimate revision first", "err");
      return;
    }
    for (let i = revs.revisions.length - 1; i >= 0; i--) {
      const existing = await api(
          `/api/projects/${encodeURIComponent(currentProject)}/lines?revision=${revs.revisions[i].revision}`);
      if (existing.lines.length === 0) {
        revision = String(revs.revisions[i].revision);
        break;
      }
    }
    if (!revision) {
      showBanner("Every revision already has lines; save a new estimate revision", "err");
      return;
    }
  }
  try {
    await withLoading(() => api(
        `/api/projects/${encodeURIComponent(currentProject)}/lines`,
        { method: "POST",
          body: { revision: parseInt(revision, 10), lines: lineDraft } }));
    showBanner(`Saved ${lineDraft.length} estimate line(s) to revision ${revision}`, "ok");
    lineDraft = [];
    await refreshLineRevisionOptions(currentProject);
    await loadLines(currentProject);
  } catch (err) { fail(err); }
});

$("#co-add").addEventListener("click", async () => {
  const desc = $("#co-desc").value.trim();
  const amount = parseInt($("#co-amount").value, 10);
  if (!desc || !Number.isInteger(amount) || amount < 0) {
    showBanner("Change order needs description and non-negative amount", "err");
    return;
  }
  try {
    await withLoading(() => api(
        `/api/projects/${encodeURIComponent(currentProject)}/change-orders`,
        { method: "POST", body: { description: desc, amount_cents: amount } }));
    showBanner("Change order created (pending)", "ok");
    $("#co-desc").value = ""; $("#co-amount").value = "";
    await loadChangeOrders(currentProject);
  } catch (err) { fail(err); }
});

$("#tax-btn").addEventListener("click", async () => {
  const bps = parseInt($("#tax-bps").value, 10);
  if (!Number.isInteger(bps) || bps < 0 || bps > 5000) {
    showBanner("Tax rate must be 0..5000 basis points", "err");
    return;
  }
  try {
    await withLoading(() => api("/api/settings",
        { method: "POST", body: { key: "tax_bps", value: String(bps) } }));
    showBanner(`Tax rate set to ${bps} bps`, "ok");
    await loadFinancials(currentProject);
  } catch (err) { fail(err); }
});

function renderCatalogEditor() {
  const tbody = $("#catalog-editor tbody");
  tbody.innerHTML = "";
  for (const row of editorCatalog) {
    const tr = document.createElement("tr");
    for (const value of [row.sku, row.name, row.available, row.unit_price_cents]) {
      const td = document.createElement("td");
      td.textContent = value;
      tr.appendChild(td);
    }
    const action = document.createElement("td");
    const btn = document.createElement("button");
    btn.className = "linklike";
    btn.textContent = "Remove";
    btn.addEventListener("click", () => {
      editorCatalog = editorCatalog.filter((r) => r.sku !== row.sku);
      delete editorRequests[row.sku];
      renderCatalogEditor();
      renderRequestsEditor();
    });
    action.appendChild(btn);
    tr.appendChild(action);
    tbody.appendChild(tr);
  }
  const select = $("#req-sku");
  select.innerHTML = "";
  for (const row of editorCatalog) {
    const opt = document.createElement("option");
    opt.value = row.sku;
    opt.textContent = `${row.sku} — ${row.name}`;
    select.appendChild(opt);
  }
}

function renderRequestsEditor() {
  const tbody = $("#requests-editor tbody");
  tbody.innerHTML = "";
  for (const sku of Object.keys(editorRequests).sort()) {
    const tr = document.createElement("tr");
    const skuTd = document.createElement("td");
    skuTd.textContent = sku;
    const qtyTd = document.createElement("td");
    qtyTd.textContent = editorRequests[sku];
    const action = document.createElement("td");
    const btn = document.createElement("button");
    btn.className = "linklike";
    btn.textContent = "Remove";
    btn.addEventListener("click", () => {
      delete editorRequests[sku];
      renderRequestsEditor();
    });
    action.appendChild(btn);
    tr.appendChild(skuTd); tr.appendChild(qtyTd); tr.appendChild(action);
    tbody.appendChild(tr);
  }
}

$("#add-catalog-row").addEventListener("click", () => {
  const sku = $("#new-sku").value.trim();
  const name = $("#new-name").value.trim();
  const available = parseInt($("#new-available").value, 10);
  const price = parseInt($("#new-price").value, 10);
  if (!sku || !name || !Number.isInteger(available) || available < 0 ||
      !Number.isInteger(price) || price < 0) {
    showBanner("Catalog row needs SKU, name and non-negative integer values", "err");
    return;
  }
  if (editorCatalog.some((r) => r.sku === sku)) {
    showBanner(`Duplicate SKU ${sku}`, "err");
    return;
  }
  editorCatalog.push({ sku, name, available, unit_price_cents: price });
  $("#new-sku").value = ""; $("#new-name").value = "";
  $("#new-available").value = ""; $("#new-price").value = "";
  renderCatalogEditor();
});

$("#add-request-row").addEventListener("click", () => {
  const sku = $("#req-sku").value;
  const qty = parseInt($("#req-qty").value, 10);
  if (!sku || !Number.isInteger(qty) || qty <= 0) {
    showBanner("Request needs a SKU and quantity > 0", "err");
    return;
  }
  editorRequests[sku] = (editorRequests[sku] || 0) + qty;
  $("#req-qty").value = "";
  renderRequestsEditor();
});

function intField(el, fallback) {
  const text = el.value.trim();
  if (text === "") return fallback;
  const n = Number(text);
  if (!Number.isInteger(n) || n < 0) throw new Error(`${el.id} must be a non-negative integer`);
  return n;
}

$("#estimate-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const items = Object.keys(editorRequests).map((sku) => ({ sku, quantity: editorRequests[sku] }));
  if (items.length === 0) { showBanner("Add at least one material request", "err"); return; }
  let labor, overhead, discount;
  try {
    labor = intField($("#labor-cents"), 0);
    overhead = intField($("#overhead-cents"), 0);
    discount = intField($("#discount-cents"), 0);
  } catch (err) { showBanner(err.message, "err"); return; }

  try {
    const result = await withLoading(() => api(`/api/projects/${encodeURIComponent(currentProject)}/estimates`, {
      method: "POST",
      body: { catalog: editorCatalog, items, labor_cents: labor, overhead_cents: overhead, discount_cents: discount },
    }));
    showBanner(`Saved revision ${result.revision}`, "ok");
    editorRequests = {};
    renderRequestsEditor();
    await loadRevisions(currentProject);
    await showEstimate(currentProject, result.revision);
  } catch (err) { fail(err); }
});

// --- revisions ---------------------------------------------------------------------

async function loadRevisions(projectId) {
  const data = await api(`/api/projects/${encodeURIComponent(projectId)}`);
  const tbody = $("#revisions-table tbody");
  tbody.innerHTML = "";
  for (const rev of data.revisions) {
    const tr = document.createElement("tr");
    const values = [rev.revision, fmtCents(rev.material_cents), fmtCents(rev.labor_cents),
                    fmtCents(rev.overhead_cents), "-" + fmtCents(rev.discount_cents),
                    fmtCents(rev.total_cents)];
    for (const v of values) {
      const td = document.createElement("td");
      td.textContent = v;
      tr.appendChild(td);
    }
    const action = document.createElement("td");
    const viewBtn = document.createElement("button");
    viewBtn.className = "linklike";
    viewBtn.textContent = "View";
    viewBtn.addEventListener("click", () => showEstimate(projectId, rev.revision));
    const exportLink = document.createElement("a");
    exportLink.href = `/api/projects/${encodeURIComponent(projectId)}/estimates/${rev.revision}/export.csv`;
    exportLink.textContent = "CSV";
    exportLink.style.marginLeft = ".6rem";
    action.appendChild(viewBtn);
    action.appendChild(exportLink);
    tr.appendChild(action);
    tbody.appendChild(tr);
  }
}

async function showEstimate(projectId, revision) {
  try {
    const est = await withLoading(() => api(
      `/api/projects/${encodeURIComponent(projectId)}/estimates?revision=${revision}`));
    $("#estimate-detail").classList.remove("hidden");
    $("#estimate-title").textContent = `Estimate — project ${est.project_id}, revision ${est.revision}`;
    const tbody = $("#estimate-items tbody");
    tbody.innerHTML = "";
    for (const item of est.quote.items) {
      const tr = document.createElement("tr");
      if (item.shortage > 0) tr.className = "shortage-row";
      const values = [item.sku, item.name, item.quantity, item.available,
                      item.shortage, fmtCents(item.unit_price_cents), fmtCents(item.line_total_cents)];
      for (const v of values) {
        const td = document.createElement("td");
        td.textContent = v;
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
    $("#estimate-totals").textContent =
      `Materials ${fmtCents(est.material_cents)} + Labor ${fmtCents(est.labor_cents)}` +
      ` + Overhead ${fmtCents(est.overhead_cents)} − Discount ${fmtCents(est.discount_cents)}` +
      ` = Total ${fmtCents(est.total_cents)}` +
      (est.quote.all_available ? " · all materials in stock" : " · shortages present");
  } catch (err) { fail(err); }
}

// --- catalog view ---------------------------------------------------------------------

async function loadCatalogView() {
  try {
    const data = await withLoading(() => api("/api/catalog"));
    const tbody = $("#catalog-view tbody");
    tbody.innerHTML = "";
    for (const row of data.items) {
      const tr = document.createElement("tr");
      for (const v of [row.sku, row.name, row.available, fmtCents(row.unit_price_cents)]) {
        const td = document.createElement("td");
        td.textContent = v;
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
  } catch (err) { fail(err); }
}

// --- report view ------------------------------------------------------------------------

async function loadReport() {
  try {
    const data = await withLoading(() => api("/api/report"));
    const tbody = $("#report-table tbody");
    tbody.innerHTML = "";
    for (const p of data.projects) {
      const tr = document.createElement("tr");
      const values = [p.project_id, p.name, p.revision, fmtCents(p.material_cents),
                      fmtCents(p.labor_cents), fmtCents(p.overhead_cents),
                      "-" + fmtCents(p.discount_cents), fmtCents(p.total_cents)];
      for (const v of values) {
        const td = document.createElement("td");
        td.textContent = v;
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
    const t = data.totals;
    $("#report-totals").textContent =
      `Totals over ${t.projects_reported} projects: materials ${fmtCents(t.material_cents)},` +
      ` labor ${fmtCents(t.labor_cents)}, overhead ${fmtCents(t.overhead_cents)},` +
      ` discount -${fmtCents(t.discount_cents)} → total ${fmtCents(t.total_cents)}`;
    $("#report-skipped").textContent = t.projects_skipped > 0
      ? `${t.projects_skipped} project(s) skipped (no estimates saved)` : "";
  } catch (err) { fail(err); }
}

// --- customers -----------------------------------------------------------------------

let currentCustomer = null;

async function loadCustomers() {
  const data = await api("/api/customers");
  const tbody = $("#customers-table tbody");
  tbody.innerHTML = "";
  for (const c of data.customers) {
    const tr = document.createElement("tr");
    for (const v of [c.customer_id, c.name, c.email, String(c.contact_count), String(c.project_count)]) {
      const td = document.createElement("td");
      td.textContent = v;
      tr.appendChild(td);
    }
    const action = document.createElement("td");
    const btn = document.createElement("button");
    btn.className = "linklike";
    btn.textContent = "Open";
    btn.addEventListener("click", () => openCustomer(c.customer_id));
    action.appendChild(btn);
    tr.appendChild(action);
    tbody.appendChild(tr);
  }
}

$("#customer-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  try {
    await withLoading(() => api("/api/customers", {
      method: "POST",
      body: { customer_id: $("#cust-id").value.trim(),
              name: $("#cust-name").value.trim(),
              email: $("#cust-email").value.trim() },
    }));
    showBanner(`Created customer ${$("#cust-id").value.trim()}`, "ok");
    $("#customer-form").reset();
    await loadCustomers();
  } catch (err) { fail(err); }
});

async function openCustomer(customerId) {
  try {
    const c = await withLoading(() => api(`/api/customers/${encodeURIComponent(customerId)}`));
    currentCustomer = customerId;
    $("#customer-detail").classList.remove("hidden");
    $("#customer-title").textContent = `Customer ${c.customer_id} — ${c.name}`;
    const tbody = $("#customer-contacts tbody");
    tbody.innerHTML = "";
    for (const k of c.contacts) {
      const tr = document.createElement("tr");
      for (const v of [k.kind, k.value, k.note]) {
        const td = document.createElement("td");
        td.textContent = v;
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
    $("#customer-projects").textContent = c.projects.length
      ? `Projects: ${c.projects.join(", ")}` : "No projects linked yet.";
  } catch (err) { fail(err); }
}

$("#contact-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if (!currentCustomer) return;
  try {
    await withLoading(() => api(`/api/customers/${encodeURIComponent(currentCustomer)}/contacts`, {
      method: "POST",
      body: { kind: $("#contact-kind").value,
              value: $("#contact-value").value.trim(),
              note: $("#contact-note").value.trim() },
    }));
    showBanner("Contact added", "ok");
    $("#contact-form").reset();
    await openCustomer(currentCustomer);
  } catch (err) { fail(err); }
});

// --- packages ------------------------------------------------------------------------

let packageItems = [];

function renderPackageItems() {
  const tbody = $("#package-items tbody");
  tbody.innerHTML = "";
  for (const row of packageItems) {
    const tr = document.createElement("tr");
    for (const v of [row.sku, row.name, row.quantity, row.unit_price_cents]) {
      const td = document.createElement("td");
      td.textContent = v;
      tr.appendChild(td);
    }
    const action = document.createElement("td");
    const btn = document.createElement("button");
    btn.className = "linklike";
    btn.textContent = "Remove";
    btn.addEventListener("click", () => {
      packageItems = packageItems.filter((r) => r !== row);
      renderPackageItems();
    });
    action.appendChild(btn);
    tr.appendChild(action);
    tbody.appendChild(tr);
  }
}

$("#pkg-item-add").addEventListener("click", () => {
  const sku = $("#pkg-item-sku").value.trim();
  const name = $("#pkg-item-name").value.trim();
  const qty = parseInt($("#pkg-item-qty").value, 10);
  const price = parseInt($("#pkg-item-price").value, 10);
  if (!sku || !name || !Number.isInteger(qty) || qty <= 0 ||
      !Number.isInteger(price) || price < 0) {
    showBanner("Package item needs SKU, name, qty > 0 and non-negative price", "err");
    return;
  }
  packageItems.push({ sku, name, quantity: qty, unit_price_cents: price });
  $("#pkg-item-sku").value = ""; $("#pkg-item-name").value = "";
  $("#pkg-item-qty").value = ""; $("#pkg-item-price").value = "";
  renderPackageItems();
});

$("#package-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if (packageItems.length === 0) { showBanner("Add at least one package item", "err"); return; }
  try {
    await withLoading(() => api("/api/packages", {
      method: "POST",
      body: { package_id: $("#pkg-id").value.trim(),
              name: $("#pkg-name").value.trim(),
              package_type: $("#pkg-type").value,
              material_cents: parseInt($("#pkg-material").value, 10) || 0,
              labor_cents: parseInt($("#pkg-labor").value, 10) || 0,
              items: packageItems },
    }));
    showBanner(`Saved package ${$("#pkg-id").value.trim()}`, "ok");
    $("#package-form").reset();
    packageItems = [];
    renderPackageItems();
    await loadPackages();
  } catch (err) { fail(err); }
});

async function loadPackages() {
  const data = await api("/api/packages");
  const tbody = $("#packages-table tbody");
  tbody.innerHTML = "";
  for (const p of data.packages) {
    const tr = document.createElement("tr");
    const values = [p.package_id, p.name, p.package_type,
                    fmtCents(p.material_cents), fmtCents(p.labor_cents),
                    `${p.items.length} item(s)`];
    for (const v of values) {
      const td = document.createElement("td");
      td.textContent = v;
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
}

// --- init ----------------------------------------------------------------------------------

(async () => {
  try { await loadProjects(); } catch (err) { fail(err); }
})();