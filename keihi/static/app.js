"use strict";

const state = { lang: "ja", config: null, report: null, editingId: null, receipt: "", aiFilled: new Set() };
try { state.lang = localStorage.getItem("keihi.lang") || "ja"; } catch (_) {}

const $ = (sel, root = document) => root.querySelector(sel);
const t = (key) => (I18N[state.lang] && I18N[state.lang][key]) ?? I18N.ja[key] ?? key;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const yen = (n) => "¥" + Number(n || 0).toLocaleString("ja-JP");
const accountLabel = (ja) => {
  if (state.lang === "ja" || !state.config) return ja;
  const a = state.config.accounts.find((x) => x.ja === ja);
  return a ? a.en : ja;
};

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  if (res.status === 204) return null;
  const body = res.headers.get("content-type")?.includes("json") ? await res.json() : await res.text();
  if (!res.ok) {
    let msg = body && body.detail ? body.detail : res.statusText;
    if (Array.isArray(msg)) msg = msg.map((d) => d.msg).join(" / ");
    throw new Error(msg);
  }
  return body;
}
const json = (method, body) => ({ method, headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

function applyStatic() {
  document.documentElement.lang = state.lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $("#lang").textContent = state.lang === "ja" ? "English" : "日本語";
  const badge = $("#ai-badge");
  if (state.config) {
    badge.textContent = state.config.ai_enabled ? t("aiOn") : t("aiOff");
    badge.className = "badge " + (state.config.ai_enabled ? "on" : "off");
  }
  fillSelects();
}

function fillSelects() {
  if (!state.config) return;
  const f = $("#expense-form");
  const keep = (name) => f.elements[name].value;
  const acc = keep("account_title"), cur = keep("currency") || "JPY", pm = keep("payment_method") || "cash";
  f.elements.account_title.innerHTML = '<option value=""></option>' +
    state.config.accounts.map((a) => `<option value="${esc(a.ja)}">${esc(state.lang === "ja" ? a.ja : a.en + " / " + a.ja)}</option>`).join("");
  f.elements.currency.innerHTML = state.config.currencies.map((c) => `<option>${c}</option>`).join("");
  f.elements.payment_method.innerHTML = state.config.payment_methods.map((p) => `<option value="${p}">${esc(t(p))}</option>`).join("");
  f.elements.account_title.value = acc; f.elements.currency.value = cur; f.elements.payment_method.value = pm;
}

// ---------- views ----------

async function route() {
  const m = location.hash.match(/^#\/reports\/(\d+)/);
  try {
    if (m) await showReport(Number(m[1]));
    else await showList();
  } catch (e) {
    $("#view").innerHTML = `<p class="error">${esc(e.message)}</p><p><a href="#/">${esc(t("back"))}</a></p>`;
  }
}

async function showList() {
  state.report = null;
  const reports = await api("/api/reports");
  const rows = reports.map((r) => `
    <tr data-href="#/reports/${r.id}">
      <td>${esc(r.period)}</td>
      <td><a href="#/reports/${r.id}">${esc(r.title)}</a></td>
      <td>${esc(r.applicant)}</td>
      <td><span class="status s-${esc(r.status)}">${esc(t(r.status))}</span></td>
      <td class="num">${r.expense_count}</td>
      <td class="num">${yen(r.total_jpy)}</td>
    </tr>`).join("");
  $("#view").innerHTML = `
    <div class="toolbar">
      <h1>${esc(t("reports"))}</h1>
      <div class="spacer"></div>
      <a class="ghost button" href="/api/export.csv">${esc(t("exportAll"))}</a>
      <button class="primary" id="new-report">${esc(t("newReport"))}</button>
    </div>
    ${reports.length ? `
    <table class="grid">
      <thead><tr><th>${esc(t("period"))}</th><th>${esc(t("title"))}</th><th>${esc(t("applicant"))}</th>
        <th>${esc(t("status"))}</th><th class="num">${esc(t("count"))}</th><th class="num">${esc(t("total"))}</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>` : `<p class="empty">${esc(t("emptyReports"))}</p>`}`;
  $("#new-report").onclick = () => openReportDialog(null);
  document.querySelectorAll("tr[data-href]").forEach((tr) => { tr.onclick = (e) => { if (e.target.tagName !== "A") location.hash = tr.dataset.href; }; });
}

async function showReport(id) {
  const r = await api(`/api/reports/${id}`);
  state.report = r;
  const locked = r.status === "approved";
  const expenseRows = r.expenses.map((e) => `
    <tr>
      <td>${esc(e.date)}</td>
      <td>${esc(accountLabel(e.account_title))}</td>
      <td>${esc(e.vendor)}<div class="muted small">${esc(e.description)}</div></td>
      <td class="num">${yen(e.amount_jpy)}${e.currency !== "JPY" ? `<div class="muted small">${esc(e.currency)} ${esc(e.amount)} × ${esc(e.rate)}</div>` : ""}</td>
      <td class="num">${e.tax_10 != null ? yen(e.tax_10) : ""}${e.tax_8 != null ? `<div class="small">8%: ${yen(e.tax_8)}</div>` : ""}</td>
      <td>${e.invoice_number ? `<span class="tag ok" title="${esc(e.invoice_number)}">${esc(t("qualified"))}</span>` : ""}</td>
      <td>${e.receipt_file ? `<a href="/api/receipts/${esc(e.receipt_file)}" target="_blank" rel="noopener">${esc(t("view"))}</a>` : ""}${e.ai_extracted ? ' <span class="tag ai">AI</span>' : ""}</td>
      <td class="actions noprint">${locked ? "" : `<button class="ghost small" data-edit="${e.id}">${esc(t("edit"))}</button><button class="ghost small danger" data-del="${e.id}">${esc(t("del"))}</button>`}</td>
    </tr>`).join("");
  const byAccount = Object.entries(r.by_account).sort((a, b) => b[1] - a[1])
    .map(([k, v]) => `<li><span>${esc(accountLabel(k))}</span><b>${yen(v)}</b></li>`).join("");
  const next = { draft: ["submitted"], submitted: ["approved", "rejected"], rejected: ["draft"], approved: ["draft"] }[r.status] || [];
  const actionLabel = { submitted: "submit", approved: "approve", rejected: "reject", draft: "reopen" };
  $("#view").innerHTML = `
    <p class="noprint"><a href="#/">${esc(t("back"))}</a></p>
    <div class="toolbar">
      <div>
        <h1>${esc(r.title)} <span class="status s-${esc(r.status)}">${esc(t(r.status))}</span></h1>
        <p class="muted">${esc(r.period)} · ${esc(r.applicant)}${r.department ? " · " + esc(r.department) : ""}</p>
      </div>
      <div class="spacer"></div>
      <div class="noprint btns">
        ${next.map((s) => `<button class="ghost" data-status="${s}">${esc(t(actionLabel[s]))}</button>`).join("")}
        <button class="ghost" id="edit-report">${esc(t("edit"))}</button>
        <button class="ghost" onclick="window.print()">${esc(t("print"))}</button>
        <a class="ghost button" href="/api/reports/${r.id}/export.csv">${esc(t("exportCsv"))}</a>
        <a class="ghost button" href="/api/reports/${r.id}/export.csv?encoding=sjis">${esc(t("exportSjis"))}</a>
        <button class="ghost danger" id="del-report">${esc(t("del"))}</button>
      </div>
    </div>
    ${r.note ? `<p class="note">${esc(r.note)}</p>` : ""}
    <div class="summary">
      <div class="card total"><span>${esc(t("total"))}</span><b>${yen(r.total_jpy)}</b></div>
      <div class="card"><span>${esc(t("taxTotals"))}</span><b>10%: ${yen(r.tax_10_total)}</b><b class="small">8%: ${yen(r.tax_8_total)}</b></div>
      <div class="card wide"><span>${esc(t("byAccount"))}</span><ul class="kv">${byAccount}</ul></div>
    </div>
    <div class="toolbar">
      <div class="spacer"></div>
      ${locked ? `<p class="muted">${esc(t("locked"))}</p>` : `<button class="primary noprint" id="add-expense">${esc(t("addExpense"))}</button>`}
    </div>
    ${r.expenses.length ? `
    <table class="grid">
      <thead><tr><th>${esc(t("date"))}</th><th>${esc(t("account"))}</th><th>${esc(t("vendor"))}</th>
        <th class="num">${esc(t("amount"))}</th><th class="num">${esc(t("tax10"))}</th><th>${esc(t("invoice"))}</th><th>${esc(t("receipt"))}</th><th class="noprint"></th></tr></thead>
      <tbody>${expenseRows}</tbody>
    </table>` : `<p class="empty">${esc(t("emptyExpenses"))}</p>`}`;

  $("#add-expense") && ($("#add-expense").onclick = () => openExpenseDialog(null));
  $("#edit-report").onclick = () => openReportDialog(r);
  $("#del-report").onclick = async () => {
    if (!confirm(t("confirmDeleteReport"))) return;
    await api(`/api/reports/${r.id}`, { method: "DELETE" });
    location.hash = "#/";
  };
  document.querySelectorAll("[data-status]").forEach((b) => {
    b.onclick = async () => { await api(`/api/reports/${r.id}`, json("PATCH", { status: b.dataset.status })); route(); };
  });
  document.querySelectorAll("[data-edit]").forEach((b) => {
    b.onclick = () => openExpenseDialog(r.expenses.find((e) => e.id === Number(b.dataset.edit)));
  });
  document.querySelectorAll("[data-del]").forEach((b) => {
    b.onclick = async () => {
      if (!confirm(t("confirmDeleteExpense"))) return;
      await api(`/api/expenses/${b.dataset.del}`, { method: "DELETE" });
      route();
    };
  });
}

// ---------- report dialog ----------

function openReportDialog(report) {
  const dlg = $("#report-dialog"), f = $("#report-form");
  f.reset();
  $(".error", f).textContent = "";
  $("#report-dialog-title").textContent = t(report ? "editReport" : "newReport");
  const now = new Date();
  const defaults = report || { title: "", applicant: "", department: "", note: "",
    period: `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}` };
  for (const k of ["title", "applicant", "department", "period", "note"]) f.elements[k].value = defaults[k] || "";
  if (!report) f.elements.title.value = `${defaults.period} ${t("reports")}`;
  f.onsubmit = async (ev) => {
    ev.preventDefault();
    const body = Object.fromEntries(new FormData(f));
    try {
      const saved = report
        ? await api(`/api/reports/${report.id}`, json("PATCH", body))
        : await api("/api/reports", json("POST", body));
      dlg.close();
      if (report) route(); else location.hash = `#/reports/${saved.id}`;
    } catch (e) { $(".error", f).textContent = e.message; }
  };
  dlg.showModal();
}

// ---------- expense dialog ----------

const AI_FIELDS = ["date", "vendor", "description", "account_title", "amount", "currency", "tax_10", "tax_8", "invoice_number"];

function setReceipt(name, mediaType) {
  state.receipt = name || "";
  const pv = $("#receipt-preview");
  if (!name) { pv.innerHTML = ""; $("#drop-hint").hidden = false; return; }
  $("#drop-hint").hidden = true;
  const url = `/api/receipts/${encodeURIComponent(name)}`;
  pv.innerHTML = (mediaType === "application/pdf" || name.endsWith(".pdf"))
    ? `<a href="${url}" target="_blank" rel="noopener" class="pdf">PDF</a>`
    : `<img src="${url}" alt="">`;
}

function clearAiMarks() {
  state.aiFilled.clear();
  document.querySelectorAll("#expense-form .ai-filled").forEach((el) => el.classList.remove("ai-filled"));
}

function openExpenseDialog(expense) {
  const dlg = $("#expense-dialog"), f = $("#expense-form");
  f.reset();
  fillSelects();
  clearAiMarks();
  state.editingId = expense ? expense.id : null;
  $("#expense-title").textContent = t(expense ? "editExpense" : "addExpense");
  $("#form-error").textContent = "";
  $("#ai-status").textContent = "";
  $("#ai-status").className = "ai-status";
  const today = new Date().toISOString().slice(0, 10);
  const e = expense || { date: today, currency: "JPY", payment_method: "cash" };
  for (const k of ["date", "vendor", "description", "account_title", "amount", "currency", "rate", "tax_10", "tax_8", "invoice_number", "payment_method", "note"]) {
    if (f.elements[k]) f.elements[k].value = e[k] ?? "";
  }
  if (e.currency === "JPY") f.elements.rate.value = "";
  setReceipt(expense ? expense.receipt_file : "", "");
  state.aiExtracted = expense ? !!expense.ai_extracted : false;
  updateDerived();
  dlg.showModal();
}

function updateDerived() {
  const f = $("#expense-form");
  const cur = f.elements.currency.value;
  const isJpy = cur === "JPY";
  f.querySelector(".rate-field").style.visibility = isJpy ? "hidden" : "visible";
  const amt = parseFloat(f.elements.amount.value), rate = parseFloat(f.elements.rate.value);
  $("#jpy-preview").textContent = !isJpy && amt >= 0 && rate > 0 ? `${t("jpyPreview")}: ${yen(Math.round(amt * rate))}` : "";
  const inv = f.elements.invoice_number.value.trim();
  const norm = inv.replace(/[\s\-ー－]/g, "").toUpperCase().replace(/^(\d{13})$/, "T$1");
  $("#invoice-hint").textContent = !inv ? t("invoiceNone") : /^T\d{13}$/.test(norm) ? t("invoiceOk") : t("invoiceBad");
  $("#invoice-hint").className = "small " + (!inv ? "muted" : /^T\d{13}$/.test(norm) ? "ok" : "error");
}

async function uploadReceipt(file) {
  const status = $("#ai-status");
  status.className = "ai-status busy";
  status.textContent = state.config.ai_enabled ? t("reading") : "";
  $("#save-expense").disabled = true;
  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await api("/api/receipts", { method: "POST", body: fd });
    setReceipt(res.receipt_file, res.media_type);
    if (res.extracted) {
      applyExtracted(res.extracted);
      status.className = "ai-status done";
      status.textContent = t("aiDone");
    } else if (res.ai_error) {
      status.className = "ai-status warn";
      status.textContent = t("aiFailed") + res.ai_error;
    } else {
      status.className = "ai-status";
      status.textContent = res.ai_enabled ? t("uploaded") : t("uploaded") + " " + t("aiOffHint");
    }
  } catch (e) {
    status.className = "ai-status warn";
    status.textContent = e.message;
  } finally {
    $("#save-expense").disabled = false;
  }
}

function applyExtracted(x) {
  const f = $("#expense-form");
  clearAiMarks();
  const values = { ...x };
  if (!values.invoice_number && x.invoice_number_raw) values.invoice_number = x.invoice_number_raw;
  for (const k of AI_FIELDS) {
    if (values[k] === null || values[k] === undefined || values[k] === "") continue;
    f.elements[k].value = values[k];
    f.elements[k].classList.add("ai-filled");
    state.aiFilled.add(k);
  }
  state.aiExtracted = true;
  updateDerived();
}

async function saveExpense(ev) {
  ev.preventDefault();
  const f = $("#expense-form");
  const fd = Object.fromEntries(new FormData(f));
  const num = (v) => (v === "" || v == null ? null : Number(v));
  const body = {
    date: fd.date, vendor: fd.vendor, description: fd.description, account_title: fd.account_title,
    amount: num(fd.amount), currency: fd.currency, rate: fd.currency === "JPY" ? null : num(fd.rate),
    tax_10: num(fd.tax_10), tax_8: num(fd.tax_8), invoice_number: fd.invoice_number,
    payment_method: fd.payment_method, note: fd.note, receipt_file: state.receipt, ai_extracted: !!state.aiExtracted,
  };
  if (body.currency !== "JPY" && !body.rate) { $("#form-error").textContent = t("needRate"); return; }
  try {
    if (state.editingId) await api(`/api/expenses/${state.editingId}`, json("PUT", body));
    else await api(`/api/reports/${state.report.id}/expenses`, json("POST", body));
    $("#expense-dialog").close();
    route();
  } catch (e) { $("#form-error").textContent = e.message; }
}

async function fetchRate() {
  const f = $("#expense-form");
  try {
    const r = await api(`/api/rate?currency=${encodeURIComponent(f.elements.currency.value)}&on=${encodeURIComponent(f.elements.date.value)}`);
    f.elements.rate.value = Number(r.rate).toFixed(4);
    updateDerived();
  } catch (e) { $("#form-error").textContent = e.message; }
}

// ---------- wiring ----------

function wire() {
  document.querySelectorAll("dialog [data-close]").forEach((b) => { b.onclick = () => b.closest("dialog").close(); });
  $("#lang").onclick = () => {
    state.lang = state.lang === "ja" ? "en" : "ja";
    try { localStorage.setItem("keihi.lang", state.lang); } catch (_) {}
    applyStatic();
    route();
  };
  const input = $("#receipt-input"), drop = $("#drop");
  input.onchange = () => input.files[0] && uploadReceipt(input.files[0]);
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => {
    e.preventDefault(); drop.classList.remove("over");
    if (e.dataTransfer.files[0]) uploadReceipt(e.dataTransfer.files[0]);
  });
  const f = $("#expense-form");
  f.onsubmit = saveExpense;
  f.addEventListener("input", (e) => {
    if (e.target.classList.contains("ai-filled")) e.target.classList.remove("ai-filled");
    updateDerived();
  });
  $("#fetch-rate").onclick = fetchRate;
  window.addEventListener("hashchange", route);
}

(async function init() {
  wire();
  try { state.config = await api("/api/config"); } catch (e) { $("#view").textContent = e.message; return; }
  applyStatic();
  route();
})();
