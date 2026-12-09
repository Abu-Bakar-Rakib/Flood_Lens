let map, markers = [], allNeeds = [], currentFilter = "all", currentStatus = "all";
let adminPassword = "", isAdmin = false; // memory-only, never stored in localStorage
const colors = { critical: "red", high: "orange", medium: "green" };

const BD_DISTRICTS_64 = [
  "Bagerhat", "Bandarban", "Barguna", "Barisal", "Bhola", "Bogura", "Brahmanbaria", "Chandpur",
  "Chapainawabganj", "Chattogram", "Chuadanga", "Cox's Bazar", "Cumilla", "Dhaka", "Dinajpur",
  "Faridpur", "Feni", "Gaibandha", "Gazipur", "Gopalganj", "Habiganj", "Jamalpur", "Jashore",
  "Jhalokathi", "Jhenaidah", "Joypurhat", "Khagrachari", "Khulna", "Kishoreganj", "Kurigram",
  "Kushtia", "Lakshmipur", "Lalmonirhat", "Madaripur", "Magura", "Manikganj", "Meherpur",
  "Moulvibazar", "Munshiganj", "Mymensingh", "Naogaon", "Narail", "Narayanganj", "Narsingdi",
  "Natore", "Netrokona", "Nilphamari", "Noakhali", "Pabna", "Panchagarh", "Patuakhali",
  "Pirojpur", "Rajbari", "Rajshahi", "Rangamati", "Rangpur", "Satkhira", "Shariatpur",
  "Sherpur", "Sirajganj", "Sunamganj", "Sylhet", "Tangail", "Thakurgaon"
];

function escapeHtml(str) {
  return String(str ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

function populateDistricts() {
  const sel = document.getElementById("report-district");
  BD_DISTRICTS_64.forEach(d => {
    const opt = document.createElement("option");
    opt.value = d;
    opt.textContent = d;
    sel.appendChild(opt);
  });
  const other = document.createElement("option");
  other.value = "__other__";
  other.textContent = "Other / অন্য এলাকা (type below)";
  sel.appendChild(other);
}

function updateLastUpdated() {
  const now = new Date();
  const hh = String(now.getHours()).padStart(2, "0");
  const mm = String(now.getMinutes()).padStart(2, "0");
  document.getElementById("map-updated").textContent = `Last updated: ${hh}:${mm}`;
}

async function refreshMapData() {
  try {
    const res = await fetch("/api/map-data");
    allNeeds = await res.json();
    drawMarkers();
    updateLastUpdated();
  } catch (e) {
    // keep existing pins if offline
  }
}

async function loadMap() {
  map = L.map("map").setView([24.8, 90.8], 7);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18 }).addTo(map);
  await refreshMapData();
  const facts = await (await fetch("/api/flood-facts")).json();
  document.getElementById("facts").innerHTML = "<b>Satellite (Sentinel-2 NDWI, 18 June 2024)</b><br>" +
    facts.map(f => `${escapeHtml(f.district)}: ${escapeHtml(f.flooded_area_km2)} km2 flooded, +${escapeHtml(f.increase_pct)}%`).join("<br>");
}

function drawMarkers() {
  markers.forEach(m => map.removeLayer(m));
  markers = [];
  allNeeds
    .filter(n => (currentFilter === "all" || n.need === currentFilter) &&
                 (currentStatus === "all" || (n.verify_status || "Confirmed") === currentStatus))
    .forEach(n => {
      const vStatus = n.verify_status || "Confirmed";
      const badgeClass = vStatus === "Confirmed" ? "badge-confirmed" : "badge-unconfirmed";
      const safeId = escapeHtml(n.id);
      const faded = Boolean(n.stale_48h);

      let extraHtml = "";
      if (n.is_live) {
        if (faded) {
          extraHtml += `<div class="stale-box"><b>Still needed? (48h+)</b><br>` +
            `<button type="button" class="popup-btn btn-confirm" onclick="window.extendReport('${safeId}')">Yes, still needed</button> ` +
            `<button type="button" class="popup-btn btn-resolve" onclick="window.resolveReport('${safeId}')">No, resolved</button></div>`;
        } else {
          extraHtml += `<div class="popup-actions">` +
            `<button type="button" class="popup-btn btn-resolve" onclick="window.resolveReport('${safeId}')">Mark as Delivered / Resolved</button>`;
          if (isAdmin) {
            extraHtml += ` <button type="button" class="popup-btn btn-delete" onclick="window.deleteReport('${safeId}')">Delete</button>`;
          }
          extraHtml += `</div>`;
        }
        if (faded && isAdmin) {
          extraHtml += `<div class="popup-actions"><button type="button" class="popup-btn btn-delete" onclick="window.deleteReport('${safeId}')">Delete</button></div>`;
        }
      }

      const m = L.circleMarker([n.lat, n.lon], {
        radius: 10,
        color: colors[n.urgency] || "gray",
        opacity: faded ? 0.35 : 1.0,
        fillOpacity: faded ? 0.3 : 0.75
      }).bindPopup(
        `<b>${escapeHtml(n.upazila || n.district)}, ${escapeHtml(n.district)}</b> ` +
        `<span class="badge ${badgeClass}">${escapeHtml(vStatus)}</span><br>` +
        `Need: <b>${escapeHtml(n.need)}</b> (${escapeHtml(n.urgency)})<br>` +
        `${escapeHtml(n.text)}<br>` +
        `<small>${escapeHtml(n.time)}</small>` +
        extraHtml
      );
      m.addTo(map);
      markers.push(m);
    });
}

window.resolveReport = async function(id) {
  if (!confirm("Are you sure this need is fulfilled?")) return;
  const res = await fetch(`/api/report/${encodeURIComponent(id)}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ by: isAdmin ? "admin" : "reporter" })
  });
  const data = await res.json();
  if (data.ok) {
    await refreshMapData();
    if (document.getElementById("archive-view").style.display !== "none") {
      loadArchive();
    }
  } else {
    alert(data.error || "Could not resolve report.");
  }
};

window.extendReport = async function(id) {
  const res = await fetch(`/api/report/${encodeURIComponent(id)}/extend`, { method: "POST" });
  const data = await res.json();
  if (data.ok) {
    await refreshMapData();
  } else {
    alert(data.error || "Could not extend report.");
  }
};

window.deleteReport = async function(id) {
  if (!isAdmin || !adminPassword) return;
  if (!confirm("Permanently hide this report as fake/wrong?")) return;
  const res = await fetch(`/api/report/${encodeURIComponent(id)}`, {
    method: "DELETE",
    headers: { "X-Admin-Password": adminPassword }
  });
  const data = await res.json();
  if (data.ok) {
    await refreshMapData();
  } else {
    alert(data.error || "Delete failed.");
  }
};

async function loadArchive() {
  const box = document.getElementById("archive-list");
  box.textContent = "Loading archive...";
  try {
    const rows = await (await fetch("/api/reports/archive")).json();
    if (!rows.length) {
      box.innerHTML = "<p>No resolved reports yet.</p>";
      return;
    }
    box.innerHTML = rows.map(r =>
      `<div class="archive-item">` +
      `<b>${escapeHtml(r.district)}</b> (${escapeHtml(r.upazila || r.district)}) &mdash; ` +
      `<b>${escapeHtml(r.need)}</b> <span class="badge badge-confirmed">Resolved</span><br>` +
      `${escapeHtml(r.description)}<br>` +
      `<small>Resolved: ${escapeHtml(r.resolved_at)} (by ${escapeHtml(r.resolved_by || "reporter")})</small>` +
      `</div>`
    ).join("");
  } catch (e) {
    box.textContent = "Could not load archive.";
  }
}

document.getElementById("tab-active").addEventListener("click", () => {
  document.getElementById("tab-active").classList.add("active");
  document.getElementById("tab-archive").classList.remove("active");
  document.getElementById("active-view").style.display = "block";
  document.getElementById("archive-view").style.display = "none";
  setTimeout(() => map && map.invalidateSize(), 50);
});

document.getElementById("tab-archive").addEventListener("click", () => {
  document.getElementById("tab-archive").classList.add("active");
  document.getElementById("tab-active").classList.remove("active");
  document.getElementById("active-view").style.display = "none";
  document.getElementById("archive-view").style.display = "block";
  loadArchive();
});

document.getElementById("admin-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const pwd = document.getElementById("admin-password").value;
  const msg = document.getElementById("admin-msg");
  const res = await fetch("/api/admin/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password: pwd })
  });
  const data = await res.json();
  if (data.ok) {
    adminPassword = pwd;
    isAdmin = true;
    document.getElementById("admin-password").value = "";
    document.getElementById("admin-form").style.display = "none";
    document.getElementById("admin-active").style.display = "flex";
    msg.textContent = "";
    drawMarkers();
  } else {
    msg.textContent = data.error || "Invalid password";
  }
});

document.getElementById("admin-logout").addEventListener("click", () => {
  adminPassword = "";
  isAdmin = false;
  document.getElementById("admin-form").style.display = "flex";
  document.getElementById("admin-active").style.display = "none";
  drawMarkers();
});

document.querySelectorAll("#filters button").forEach(b => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#filters button").forEach(x => x.classList.remove("active"));
    b.classList.add("active");
    currentFilter = b.dataset.need;
    drawMarkers();
  });
});

document.querySelectorAll("#status-filters button").forEach(b => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#status-filters button").forEach(x => x.classList.remove("active"));
    b.classList.add("active");
    currentStatus = b.dataset.status;
    drawMarkers();
  });
});

document.querySelectorAll("#need-buttons .choice-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#need-buttons .choice-btn").forEach(x => x.classList.remove("selected"));
    btn.classList.add("selected");
    document.getElementById("report-need").value = btn.dataset.value;
  });
});

document.getElementById("ask-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = document.getElementById("question").value.trim();
  if (!q) return;
  const box = document.getElementById("answer");
  box.textContent = "Thinking...";
  const res = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question: q })
  });
  const data = await res.json();
  box.textContent = data.answer + `\n\nConfidence: ${data.confidence}%`;
  document.getElementById("sources").innerHTML = "<b>Sources</b><br>" +
    data.sources.map(s => `[${escapeHtml(s.type)}] ${escapeHtml(s.text)} (${escapeHtml(s.source)})`).join("<br>");
});

async function loadLive(force) {
  try {
    const url = force ? "/api/live?force=true" : "/api/live";
    const data = await fetch(url).then(r => r.json());
    document.getElementById("live-time").textContent = data.fetched_at
      ? "— " + data.fetched_at + (data.stale ? " (stale, offline)" : "")
      : "";
    document.getElementById("live-rows").innerHTML = (data.districts || []).map(d =>
      `${escapeHtml(d.district)}: ${escapeHtml(d.temperature_c)}°C, rain now ${escapeHtml(d.precipitation_mm_now)} mm, next 24h ${escapeHtml(d.rain_24h_mm)} mm, 72h ${escapeHtml(d.rain_72h_mm)} mm — <b>risk: ${escapeHtml(d.flood_risk)}</b>`
    ).join("<br>") || "Live weather unavailable right now.";
  } catch (e) {
    document.getElementById("live-rows").textContent = "Live weather unavailable right now.";
  }
}

document.getElementById("refresh-live").addEventListener("click", () => loadLive(true));
setInterval(() => loadLive(false), 600000); // auto-refresh live weather every 10 minutes
setInterval(refreshMapData, 60000); // auto-refresh map pins every 60 seconds

document.getElementById("report-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const selDist = document.getElementById("report-district").value;
  const customDist = document.getElementById("report-district-custom").value.trim();
  const district = customDist || (selDist === "__other__" ? "" : selDist);
  const upazila = document.getElementById("report-upazila").value.trim();
  const need = document.getElementById("report-need").value;
  const urgency = document.getElementById("report-urgency").value;
  const description = document.getElementById("report-description").value.trim();
  const phone_private = document.getElementById("report-phone").value.trim();
  const resultBox = document.getElementById("report-result");

  if (!district) {
    resultBox.textContent = "Please select or type a district.";
    return;
  }
  if (!need) {
    resultBox.textContent = "Please choose what is needed (Boat, Food, Medicine, Shelter, or Clean Water).";
    return;
  }
  if (description.length < 10) {
    resultBox.textContent = "Please write at least 10 characters in the description.";
    return;
  }

  resultBox.textContent = "Submitting...";
  const res = await fetch("/api/report", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ district, upazila, need, urgency, description, phone_private })
  });
  const data = await res.json();
  resultBox.textContent = data.ok
    ? `Added: ${data.record.district} — ${data.record.need} (${data.record.urgency}) [${data.record.verify_status}]`
    : data.error;
  if (data.ok) {
    document.getElementById("report-description").value = "";
    document.getElementById("report-upazila").value = "";
    document.getElementById("report-phone").value = "";
    document.getElementById("report-district-custom").value = "";
    await refreshMapData();
    map.setView([data.record.lat, data.record.lon], 10);
  }
});

document.getElementById("area-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("area-name").value.trim();
  if (!name) return;
  const res = await fetch("/api/areas", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name })
  });
  const data = await res.json();
  document.getElementById("area-result").textContent = data.ok
    ? `Added ${data.area.name} (${data.area.lat}, ${data.area.lon}) — now watching it live.`
    : data.error;
  if (data.ok) {
    document.getElementById("area-name").value = "";
    loadLive(true);
  }
});

populateDistricts();
loadLive(false);
loadMap();
