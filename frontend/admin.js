let adminPassword = "";
const ADMIN_STORAGE_KEY = "floodlens_admin_token";
let allReports = [];
let sortField = "time";
let sortDesc = true;

function escapeHtml(str) {
  return String(str ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

async function api(url, opts = {}) {
  const headers = Object.assign({}, opts.headers || {}, { "X-Admin-Password": adminPassword });
  if (opts.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(url, Object.assign({}, opts, { headers }));
  if (res.status === 401) {
    logout();
    throw new Error("Unauthorized");
  }
  return res;
}

function logout() {
  adminPassword = "";
  localStorage.removeItem(ADMIN_STORAGE_KEY);
  document.getElementById("admin-panel").style.display = "none";
  document.getElementById("login-screen").style.display = "flex";
  document.getElementById("admin-password").value = "";
}

async function tryLogin(pwd, save = true) {
  const res = await fetch("/api/admin/login", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Admin-Password": pwd },
    body: JSON.stringify({ password: pwd })
  });
  const data = await res.json();
  if (data.ok) {
    adminPassword = pwd;
    if (save) localStorage.setItem(ADMIN_STORAGE_KEY, pwd);
    document.getElementById("login-screen").style.display = "none";
    document.getElementById("admin-panel").style.display = "block";
    await refreshAll();
    return true;
  }
  return false;
}

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const pwd = document.getElementById("admin-password").value;
  const errBox = document.getElementById("login-error");
  errBox.textContent = "";
  const ok = await tryLogin(pwd, true);
  if (!ok) {
    errBox.textContent = "Invalid password";
  }
});

document.getElementById("logout-btn").addEventListener("click", logout);

(async function restoreSession() {
  const saved = localStorage.getItem(ADMIN_STORAGE_KEY);
  if (!saved) return;
  const ok = await tryLogin(saved, false);
  if (!ok) {
    localStorage.removeItem(ADMIN_STORAGE_KEY);
  }
})();

async function refreshAll() {
  await Promise.all([
    loadStats(),
    loadReports(),
    loadAreas(),
    loadAnnouncement(),
    loadBlocked(),
    loadAuditLog(),
  ]);
}

async function loadStats() {
  const s = await (await api("/api/admin/stats")).json();
  document.getElementById("stats-row-1").innerHTML = [
    ["Total Reports", s.total_reports],
    ["Pending Review", s.pending_review],
    ["Valid / Confirmed", s.valid_confirmed],
    ["Invalid / Rejected", s.invalid_rejected],
    ["Resolved", s.resolved],
    ["Active on Public Map", s.active_on_map],
  ].map(([l, v]) => `<div class="stat-tile"><div class="val">${escapeHtml(v)}</div><div class="lbl">${escapeHtml(l)}</div></div>`).join("");

  document.getElementById("stats-row-2").innerHTML = [
    ["Most Needed District Today", s.top_district_today],
    ["Most Needed Item Today", s.top_need_today],
    ["Reports in Last 24h", s.reports_last_24h],
  ].map(([l, v]) => `<div class="stat-tile"><div class="val">${escapeHtml(v)}</div><div class="lbl">${escapeHtml(l)}</div></div>`).join("");
}

async function loadReports() {
  const params = new URLSearchParams({
    status: document.getElementById("f-status").value,
    district: document.getElementById("f-district").value,
    need: document.getElementById("f-need").value,
    q: document.getElementById("f-search").value.trim(),
  });
  allReports = await (await api(`/api/admin/reports?${params}`)).json();
  renderReports();
}

function renderReports() {
  const urgRank = { critical: 3, high: 2, medium: 1 };
  const sorted = [...allReports].sort((a, b) => {
    let cmp = 0;
    if (sortField === "urgency") {
      cmp = (urgRank[a.urgency] || 0) - (urgRank[b.urgency] || 0);
    } else {
      cmp = String(a.created_at).localeCompare(String(b.created_at));
    }
    return sortDesc ? -cmp : cmp;
  });

  const tbody = document.getElementById("reports-tbody");
  if (!sorted.length) {
    tbody.innerHTML = `<tr><td colspan="10">No reports match the current filters.</td></tr>`;
    return;
  }

  tbody.innerHTML = sorted.map(r => {
    const id = escapeHtml(r.id);
    const dupBadge = r.possible_duplicate ? `<br><span class="badge b-dup">Possible duplicate</span>` : "";
    const mergeBtn = r.possible_duplicate ? `<button type="button" class="btn-sm btn-orange" onclick="window.openMerge('${id}')">Merge duplicates</button>` : "";
    const reasonText = r.invalid_reason ? `<br><small>${escapeHtml(r.invalid_reason)}${r.invalid_note ? ": " + escapeHtml(r.invalid_note) : ""}</small>` : "";
    const countText = r.report_count > 1 ? ` <small>(x${r.report_count})</small>` : "";
    return (
      `<tr>` +
      `<td><input type="checkbox" class="row-cb" value="${id}"></td>` +
      `<td><small>${escapeHtml(r.created_at)}</small></td>` +
      `<td><b>${escapeHtml(r.district)}</b><br><small>${escapeHtml(r.upazila)}</small></td>` +
      `<td>${escapeHtml(r.need)}${countText}</td>` +
      `<td class="urg-${escapeHtml(r.urgency)}">${escapeHtml(r.urgency)}</td>` +
      `<td>${escapeHtml(r.description)}${dupBadge}</td>` +
      `<td><small>${escapeHtml(r.source)}</small></td>` +
      `<td><span class="badge b-${escapeHtml(r.status)}">${escapeHtml(r.status)}</span>${reasonText}</td>` +
      `<td><small>${escapeHtml(r.phone_private || "—")}</small></td>` +
      `<td><div class="row-actions">` +
      `<button type="button" class="btn-sm btn-green" onclick="window.markValid('${id}')">Valid</button>` +
      `<button type="button" class="btn-sm btn-red" onclick="window.openInvalid('${id}')">Invalid</button>` +
      `<button type="button" class="btn-sm btn-navy" onclick="window.markResolve('${id}')">Resolve</button>` +
      `<button type="button" class="btn-sm btn-gray" onclick="window.openEdit('${id}')">Edit</button>` +
      `<button type="button" class="btn-sm btn-red" onclick="window.deleteRep('${id}')">Delete</button>` +
      `<a class="btn-sm btn-navy" href="/?focus=${encodeURIComponent(r.id)}" target="_blank" style="text-decoration:none;">View on Map</a>` +
      `${mergeBtn}` +
      `</div></td>` +
      `</tr>`
    );
  }).join("");
}

document.querySelectorAll("th.sortable").forEach(th => {
  th.addEventListener("click", () => {
    const f = th.dataset.sort;
    if (sortField === f) {
      sortDesc = !sortDesc;
    } else {
      sortField = f;
      sortDesc = true;
    }
    renderReports();
  });
});

["f-status", "f-district", "f-need"].forEach(id => {
  document.getElementById(id).addEventListener("change", loadReports);
});
document.getElementById("f-search").addEventListener("input", loadReports);

document.getElementById("select-all").addEventListener("change", (e) => {
  document.querySelectorAll(".row-cb").forEach(cb => { cb.checked = e.target.checked; });
});

function selectedIds() {
  return Array.from(document.querySelectorAll(".row-cb:checked")).map(cb => cb.value);
}

async function runBulk(action) {
  const ids = selectedIds();
  if (!ids.length) return alert("Select at least one report.");
  let reason = "";
  if (action === "invalid") {
    reason = prompt("Reason for marking invalid (Duplicate / Fake / Wrong location / Not a flood need / Other):", "Duplicate") || "Other";
  }
  await api("/api/admin/reports/bulk", { method: "POST", body: JSON.stringify({ ids, action, reason }) });
  await refreshAll();
}

document.getElementById("bulk-valid").addEventListener("click", () => runBulk("valid"));
document.getElementById("bulk-invalid").addEventListener("click", () => runBulk("invalid"));
document.getElementById("bulk-resolve").addEventListener("click", () => runBulk("resolve"));

window.markValid = async function(id) {
  await api(`/api/admin/reports/${encodeURIComponent(id)}/validate`, {
    method: "POST",
    body: JSON.stringify({ status: "valid" })
  });
  await refreshAll();
};

window.openInvalid = function(id) {
  document.getElementById("inv-id").value = id;
  document.getElementById("inv-note").value = "";
  document.getElementById("invalid-modal").style.display = "flex";
};
document.getElementById("inv-cancel").addEventListener("click", () => {
  document.getElementById("invalid-modal").style.display = "none";
});
document.getElementById("inv-submit").addEventListener("click", async () => {
  const id = document.getElementById("inv-id").value;
  const reason = document.getElementById("inv-reason").value;
  const note = document.getElementById("inv-note").value.trim();
  await api(`/api/admin/reports/${encodeURIComponent(id)}/validate`, {
    method: "POST",
    body: JSON.stringify({ status: "invalid", reason, note })
  });
  document.getElementById("invalid-modal").style.display = "none";
  await refreshAll();
});

window.markResolve = async function(id) {
  if (!confirm("Mark this report as Resolved / Delivered?")) return;
  await api(`/api/admin/reports/${encodeURIComponent(id)}/resolve`, { method: "POST" });
  await refreshAll();
};

window.deleteRep = async function(id) {
  if (!confirm("Permanently hide this report?")) return;
  await api(`/api/admin/reports/${encodeURIComponent(id)}`, { method: "DELETE" });
  await refreshAll();
};

window.openEdit = function(id) {
  const r = allReports.find(x => x.id === id);
  if (!r) return;
  document.getElementById("edit-id").value = id;
  document.getElementById("edit-district").value = r.district;
  document.getElementById("edit-upazila").value = r.upazila;
  document.getElementById("edit-need").value = r.need;
  document.getElementById("edit-urgency").value = r.urgency;
  document.getElementById("edit-modal").style.display = "flex";
};
document.getElementById("edit-cancel").addEventListener("click", () => {
  document.getElementById("edit-modal").style.display = "none";
});
document.getElementById("edit-submit").addEventListener("click", async () => {
  const id = document.getElementById("edit-id").value;
  await api(`/api/admin/reports/${encodeURIComponent(id)}/edit`, {
    method: "POST",
    body: JSON.stringify({
      district: document.getElementById("edit-district").value.trim(),
      upazila: document.getElementById("edit-upazila").value.trim(),
      need: document.getElementById("edit-need").value,
      urgency: document.getElementById("edit-urgency").value,
    })
  });
  document.getElementById("edit-modal").style.display = "none";
  await refreshAll();
});

let mergeGroupIds = [];
window.openMerge = function(id) {
  const target = allReports.find(x => x.id === id);
  if (!target) return;
  const matches = allReports.filter(x =>
    (x.status === "Pending" || x.status === "Valid") &&
    x.district.toLowerCase() === target.district.toLowerCase() &&
    x.need.toLowerCase() === target.need.toLowerCase()
  );
  mergeGroupIds = matches.map(x => x.id);
  document.getElementById("merge-options").innerHTML = matches.map((m, idx) =>
    `<label style="display:block;margin:6px 0;">` +
    `<input type="radio" name="merge-keep" value="${escapeHtml(m.id)}" ${idx === 0 ? "checked" : ""}> ` +
    `<b>${escapeHtml(m.id)}</b> (${escapeHtml(m.created_at)}) — ${escapeHtml(m.description)}` +
    `</label>`
  ).join("");
  document.getElementById("merge-modal").style.display = "flex";
};
document.getElementById("merge-cancel").addEventListener("click", () => {
  document.getElementById("merge-modal").style.display = "none";
});
document.getElementById("merge-submit").addEventListener("click", async () => {
  const keep = document.querySelector('input[name="merge-keep"]:checked')?.value;
  if (!keep) return;
  const merge_ids = mergeGroupIds.filter(x => x !== keep);
  await api("/api/admin/reports/merge", {
    method: "POST",
    body: JSON.stringify({ keep_id: keep, merge_ids })
  });
  document.getElementById("merge-modal").style.display = "none";
  await refreshAll();
});

async function loadAreas() {
  const areas = await (await api("/api/admin/areas")).json();
  const sel = document.getElementById("f-district");
  const cur = sel.value;
  sel.innerHTML = `<option value="">All Districts</option>` +
    areas.map(a => `<option value="${escapeHtml(a.name)}">${escapeHtml(a.name)}</option>`).join("");
  sel.value = cur;

  document.getElementById("areas-tbody").innerHTML = areas.map(a => {
    const canDel = a.active_reports === 0;
    return (
      `<tr>` +
      `<td><b>${escapeHtml(a.name)}</b></td>` +
      `<td>${escapeHtml(a.lat)}, ${escapeHtml(a.lon)}</td>` +
      `<td>${escapeHtml(a.flood_risk)}</td>` +
      `<td>${canDel ? `<button type="button" class="btn-sm btn-red" onclick="window.removeArea('${escapeHtml(a.name)}')">Remove</button>` : `<small>${a.active_reports} active</small>`}</td>` +
      `</tr>`
    );
  }).join("");
}

document.getElementById("area-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("area-name").value.trim();
  const res = await api("/api/admin/areas", { method: "POST", body: JSON.stringify({ name }) });
  const data = await res.json();
  document.getElementById("area-msg").textContent = data.ok ? `Added ${data.area.name}` : (data.error || "Failed");
  if (data.ok) {
    document.getElementById("area-name").value = "";
    await loadAreas();
  }
});

window.removeArea = async function(name) {
  const res = await api(`/api/admin/areas/${encodeURIComponent(name)}`, { method: "DELETE" });
  const data = await res.json();
  document.getElementById("area-msg").textContent = data.ok ? `Removed ${name}` : (data.error || "Cannot remove");
  await loadAreas();
};

async function loadAnnouncement() {
  const a = await (await api("/api/admin/announcement")).json();
  document.getElementById("ann-title").value = a.title || "";
  document.getElementById("ann-message").value = a.message || "";
  document.getElementById("ann-until").value = a.until || "";
  document.getElementById("ann-active").checked = Boolean(a.active);
}

document.getElementById("ann-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await api("/api/admin/announcement", {
    method: "POST",
    body: JSON.stringify({
      title: document.getElementById("ann-title").value,
      message: document.getElementById("ann-message").value,
      until: document.getElementById("ann-until").value,
      active: document.getElementById("ann-active").checked,
    })
  });
  const data = await res.json();
  document.getElementById("ann-msg").textContent = data.ok ? "Announcement saved." : "Error saving announcement.";
  await loadAuditLog();
});

async function loadBlocked() {
  const data = await (await api("/api/admin/blocked")).json();
  document.getElementById("reporters-tbody").innerHTML = (data.reporters || []).map(r =>
    `<tr>` +
    `<td>${escapeHtml(r.phone_or_ip)}</td>` +
    `<td>${escapeHtml(r.total_reports)}</td>` +
    `<td>${escapeHtml(r.invalid_reports)}</td>` +
    `<td>${r.blocked ? `<span class="badge b-Invalid">Blocked</span>` : `<button type="button" class="btn-sm btn-red" onclick="window.blockRep('${escapeHtml(r.phone_or_ip)}')">Block</button>`}</td>` +
    `</tr>`
  ).join("") || `<tr><td colspan="4">No reporters recorded yet.</td></tr>`;

  document.getElementById("blocked-list").innerHTML = (data.blocked || []).map(b =>
    `<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 0;">` +
    `<span>${escapeHtml(b.phone_or_ip)} <small>(${escapeHtml(b.blocked_at)})</small></span>` +
    `<button type="button" class="btn-sm btn-green" onclick="window.unblockRep('${escapeHtml(b.phone_or_ip)}')">Unblock</button>` +
    `</div>`
  ).join("") || "<small>No blocked reporters.</small>";
}

window.blockRep = async function(val) {
  await api("/api/admin/block", { method: "POST", body: JSON.stringify({ phone_or_ip: val }) });
  await refreshAll();
};

window.unblockRep = async function(val) {
  await api("/api/admin/unblock", { method: "POST", body: JSON.stringify({ phone_or_ip: val }) });
  await refreshAll();
};

async function downloadCsv(dateStr) {
  const url = dateStr ? `/api/admin/export?date=${encodeURIComponent(dateStr)}` : "/api/admin/export";
  const res = await api(url);
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `floodlens-reports-${dateStr || "all"}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

document.getElementById("export-today").addEventListener("click", () => {
  const today = new Date().toISOString().slice(0, 10);
  downloadCsv(today);
});
document.getElementById("export-all").addEventListener("click", () => downloadCsv(""));

async function loadAuditLog() {
  const logs = await (await api("/api/admin/audit-log")).json();
  document.getElementById("audit-tbody").innerHTML = logs.map(l =>
    `<tr>` +
    `<td><small>${escapeHtml(l.time)}</small></td>` +
    `<td>${escapeHtml(l.admin)}</td>` +
    `<td><small>${escapeHtml(l.report_id)}</small></td>` +
    `<td><b>${escapeHtml(l.action)}</b></td>` +
    `<td>${escapeHtml(l.reason)}</td>` +
    `</tr>`
  ).join("") || `<tr><td colspan="5">No admin actions logged yet.</td></tr>`;
}
