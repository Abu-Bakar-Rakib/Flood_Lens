let map, markers = [], markerById = {}, allNeeds = [], currentFilter = "all", currentStatus = "all";
const colors = { critical: "#d32f2f", high: "#f57c00", medium: "#2e7d32" };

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

  sel.addEventListener("change", () => populateUpazilas(sel.value));
}

function populateUpazilas(district) {
  const upzSel = document.getElementById("report-upazila");
  const list = (window.BD_UPAZILAS && window.BD_UPAZILAS[district]) || [];
  upzSel.innerHTML = "";
  const first = document.createElement("option");
  first.value = "";
  first.textContent = list.length
    ? "-- উপজেলা বাছুন / Select Upazila --"
    : "-- আগে জেলা বাছুন / Select District first --";
  upzSel.appendChild(first);
  list.forEach(u => {
    const opt = document.createElement("option");
    opt.value = u;
    opt.textContent = u;
    upzSel.appendChild(opt);
  });
}

function formatHHMM(fetchedAt) {
  if (fetchedAt) {
    const m = String(fetchedAt).match(/(\d{2}:\d{2})/);
    if (m) return m[1];
  }
  const now = new Date();
  return `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
}

function updateMapUpdatedLabel() {
  const hhmm = formatHHMM("");
  document.getElementById("map-updated").textContent = `Last updated: ${hhmm}`;
}

function updateCountsAndSummary() {
  const activeCount = allNeeds.length;
  const critCount = allNeeds.filter(n => n.urgency === "critical").length;
  document.getElementById("needs-summary").textContent =
    `${activeCount} active needs — ${critCount} critical`;

  const counts = { all: activeCount, boat: 0, food: 0, medicine: 0, shelter: 0, water: 0 };
  allNeeds.forEach(n => {
    if (Object.prototype.hasOwnProperty.call(counts, n.need)) {
      counts[n.need] += 1;
    }
  });
  const labels = {
    all: "All",
    boat: "Boat",
    food: "Food",
    medicine: "Medicine",
    shelter: "Shelter",
    water: "Water"
  };
  document.querySelectorAll("#filters .pill").forEach(btn => {
    const key = btn.dataset.need;
    btn.textContent = `${labels[key]} (${counts[key] ?? 0})`;
  });
}

async function loadAnnouncement() {
  try {
    const a = await (await fetch("/api/announcement")).json();
    const box = document.getElementById("announcement-banner");
    if (a && a.active && (a.title || a.message)) {
      box.innerHTML = `<b>${escapeHtml(a.title)}</b>${a.title && a.message ? ": " : ""}${escapeHtml(a.message)}`;
      box.style.display = "block";
    } else {
      box.style.display = "none";
    }
  } catch (e) {
    // ignore
  }
}

async function refreshMapData() {
  try {
    const res = await fetch("/api/map-data");
    allNeeds = await res.json();
    updateCountsAndSummary();
    drawMarkers();
    updateMapUpdatedLabel();
    const focusId = new URLSearchParams(window.location.search).get("focus");
    if (focusId && markerById[focusId]) {
      const m = markerById[focusId];
      map.setView(m.getLatLng(), 11);
      m.openPopup();
    }
  } catch (e) {
    // keep existing pins if offline
  }
}

async function loadMap() {
  map = L.map("map").setView([24.8, 90.8], 7);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18 }).addTo(map);
  await refreshMapData();
  try {
    const facts = await (await fetch("/api/flood-facts")).json();
    document.getElementById("facts").innerHTML =
      `<div class="facts-title">Satellite (Sentinel-2 NDWI, 18 June 2024)</div>` +
      facts.map(f => `${escapeHtml(f.district)}: <b>${escapeHtml(f.flooded_area_km2)} km²</b> flooded (+${escapeHtml(f.increase_pct)}%)`).join("<br>");
  } catch (e) {
    document.getElementById("facts").textContent = "Satellite facts unavailable.";
  }
}

function drawMarkers() {
  markers.forEach(m => map.removeLayer(m));
  markers = [];
  markerById = {};
  allNeeds
    .filter(n => (currentFilter === "all" || n.need === currentFilter) &&
                 (currentStatus === "all" || (n.verify_status || "Confirmed") === currentStatus))
    .forEach(n => {
      const vStatus = n.verify_status || "Confirmed";
      const badgeClass = vStatus === "Confirmed" ? "badge-confirmed" : "badge-unconfirmed";
      const urg = n.urgency || "medium";
      const urgLabel = urg.charAt(0).toUpperCase() + urg.slice(1);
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
            `<button type="button" class="popup-btn btn-resolve" onclick="window.resolveReport('${safeId}')">Mark as Delivered / Resolved</button></div>`;
        }
      }

      const m = L.circleMarker([n.lat, n.lon], {
        radius: urg === "critical" ? 11 : 9,
        color: colors[urg] || "#4b5563",
        fillColor: colors[urg] || "#4b5563",
        weight: 2,
        opacity: faded ? 0.35 : 1.0,
        fillOpacity: faded ? 0.3 : 0.78
      }).bindPopup(
        `<div style="font-size:14px;line-height:1.45;min-width:200px;">` +
        `<b>${escapeHtml(n.district)}${n.upazila && n.upazila !== n.district ? " — " + escapeHtml(n.upazila) : ""}</b> ` +
        `<span class="badge ${badgeClass}">${escapeHtml(vStatus)}</span><br>` +
        `<span class="need-badge need-${escapeHtml(urg)}">${escapeHtml(n.need)}</span> ` +
        `<span style="font-weight:700;">Urgency: ${escapeHtml(urgLabel)}</span><br>` +
        `<div style="margin:6px 0;">${escapeHtml(n.text)}</div>` +
        `<small style="color:#4b5563;">${escapeHtml(n.time)}</small>` +
        extraHtml +
        `</div>`
      );
      m.addTo(map);
      markers.push(m);
      markerById[n.id] = m;
    });
}

window.resolveReport = async function(id) {
  if (!confirm("Are you sure this need is fulfilled?")) return;
  const res = await fetch(`/api/report/${encodeURIComponent(id)}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ by: "reporter" })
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
  document.getElementById("tab-active").setAttribute("aria-selected", "true");
  document.getElementById("tab-archive").classList.remove("active");
  document.getElementById("tab-archive").setAttribute("aria-selected", "false");
  document.getElementById("active-view").style.display = "block";
  document.getElementById("archive-view").style.display = "none";
  setTimeout(() => map && map.invalidateSize(), 50);
});

document.getElementById("tab-archive").addEventListener("click", () => {
  document.getElementById("tab-archive").classList.add("active");
  document.getElementById("tab-archive").setAttribute("aria-selected", "true");
  document.getElementById("tab-active").classList.remove("active");
  document.getElementById("tab-active").setAttribute("aria-selected", "false");
  document.getElementById("active-view").style.display = "none";
  document.getElementById("archive-view").style.display = "block";
  loadArchive();
});

// Public view has no admin login or delete controls (see /admin)

document.querySelectorAll("#filters .pill").forEach(b => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#filters .pill").forEach(x => {
      x.classList.remove("active");
      x.setAttribute("aria-pressed", "false");
    });
    b.classList.add("active");
    b.setAttribute("aria-pressed", "true");
    currentFilter = b.dataset.need;
    drawMarkers();
  });
});

document.querySelectorAll("#status-filters .pill").forEach(b => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#status-filters .pill").forEach(x => {
      x.classList.remove("active");
      x.setAttribute("aria-pressed", "false");
    });
    b.classList.add("active");
    b.setAttribute("aria-pressed", "true");
    currentStatus = b.dataset.status;
    drawMarkers();
  });
});

document.querySelectorAll("#need-buttons .select-card").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#need-buttons .select-card").forEach(x => {
      x.classList.remove("selected");
      x.setAttribute("aria-pressed", "false");
    });
    btn.classList.add("selected");
    btn.setAttribute("aria-pressed", "true");
    document.getElementById("report-need").value = btn.dataset.value;
  });
});

document.querySelectorAll("#urgency-buttons .urgency-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#urgency-buttons .urgency-btn").forEach(x => {
      x.classList.remove("selected");
      x.setAttribute("aria-pressed", "false");
    });
    btn.classList.add("selected");
    btn.setAttribute("aria-pressed", "true");
    document.getElementById("report-urgency").value = btn.dataset.value;
  });
});

document.querySelectorAll(".chip").forEach(chip => {
  chip.addEventListener("click", () => {
    const input = document.getElementById("question");
    input.value = chip.dataset.q;
    input.focus();
  });
});

document.getElementById("ask-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = document.getElementById("question").value.trim();
  if (!q) return;
  const wrap = document.getElementById("answer-wrap");
  const box = document.getElementById("answer");
  const badge = document.getElementById("confidence-badge");
  const sources = document.getElementById("sources");
  wrap.style.display = "block";
  box.textContent = "Thinking...";
  badge.textContent = "";
  sources.innerHTML = "";
  try {
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q })
    });
    const data = await res.json();
    box.textContent = data.answer;
    badge.textContent = `Confidence: ${data.confidence}%`;
    sources.innerHTML = "<b>Sources</b><br>" +
      (data.sources || []).map(s => `[${escapeHtml(s.type)}] ${escapeHtml(s.text)} (${escapeHtml(s.source)})`).join("<br>");
  } catch (err) {
    box.textContent = "Could not reach FloodLens right now.";
  }
});

async function loadLive(force) {
  try {
    const url = force ? "/api/live?force=true" : "/api/live";
    const data = await fetch(url).then(r => r.json());
    const hhmm = formatHHMM(data.fetched_at);
    document.getElementById("header-updated").textContent =
      `Last updated: ${hhmm}${data.stale ? " (stale)" : ""}`;
    const cardsHtml = (data.districts || []).map(d => {
      const risk = String(d.flood_risk || "low").toLowerCase();
      const riskLabel = risk.charAt(0).toUpperCase() + risk.slice(1) + " Risk";
      return (
        `<div class="live-card">` +
        `<div class="live-card-name">${escapeHtml(d.district)}</div>` +
        `<div class="live-card-metrics">` +
        `<span class="live-temp">${escapeHtml(d.temperature_c)}°C</span>` +
        `<span class="live-rain">${escapeHtml(d.rain_24h_mm)} mm<small>24h rain</small></span>` +
        `</div>` +
        `<span class="risk-badge risk-${escapeHtml(risk)}">${escapeHtml(riskLabel)}</span>` +
        `</div>`
      );
    }).join("");
    document.getElementById("live-cards").innerHTML = cardsHtml || "Live weather unavailable right now.";
  } catch (e) {
    document.getElementById("live-cards").textContent = "Live weather unavailable right now.";
  }
}

document.getElementById("refresh-live").addEventListener("click", () => loadLive(true));
setInterval(() => loadLive(false), 600000); // auto-refresh live weather every 10 minutes
setInterval(refreshMapData, 60000); // auto-refresh map pins every 60 seconds

document.getElementById("report-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const district = document.getElementById("report-district").value;
  const upazila = document.getElementById("report-upazila").value.trim();
  const need = document.getElementById("report-need").value;
  const urgency = document.getElementById("report-urgency").value || "medium";
  const description = document.getElementById("report-description").value.trim();
  const phone_private = document.getElementById("report-phone").value.trim();
  const resultBox = document.getElementById("report-result");

  resultBox.className = "form-feedback";
  if (!district) {
    resultBox.classList.add("feedback-err");
    resultBox.textContent = "Please select or type a district.";
    return;
  }
  if (!need) {
    resultBox.classList.add("feedback-err");
    resultBox.textContent = "Please choose what is needed (Boat, Food, Medicine, Shelter, or Clean Water).";
    return;
  }
  if (description.length < 10) {
    resultBox.classList.add("feedback-err");
    resultBox.textContent = "Please write at least 10 characters in the description.";
    return;
  }

  resultBox.textContent = "Submitting...";
  try {
    const res = await fetch("/api/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ district, upazila, need, urgency, description, phone_private })
    });
    const data = await res.json();
    if (data.ok) {
      resultBox.classList.add("feedback-ok");
      resultBox.textContent = "Thank you! Your report was submitted for review and will appear on the map once approved.";
      document.getElementById("report-form").reset();
      populateUpazilas("");
      document.getElementById("report-need").value = "";
      document.getElementById("report-urgency").value = "medium";
      document.querySelectorAll("#need-buttons .select-card").forEach(x => {
        x.classList.remove("selected");
        x.setAttribute("aria-pressed", "false");
      });
      document.querySelectorAll("#urgency-buttons .urgency-btn").forEach(x => {
        const isMed = x.dataset.value === "medium";
        x.classList.toggle("selected", isMed);
        x.setAttribute("aria-pressed", isMed ? "true" : "false");
      });
      await refreshMapData();
      map.setView([data.record.lat, data.record.lon], 10);
    } else {
      resultBox.classList.add("feedback-err");
      resultBox.textContent = data.error || "Could not submit report.";
    }
  } catch (err) {
    resultBox.classList.add("feedback-err");
    resultBox.textContent = "Network or server error while submitting report.";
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
  const box = document.getElementById("area-result");
  box.className = "form-feedback " + (data.ok ? "feedback-ok" : "feedback-err");
  box.textContent = data.ok
    ? `Added ${data.area.name} (${data.area.lat}, ${data.area.lon}) — now watching it live.`
    : data.error;
  if (data.ok) {
    document.getElementById("area-name").value = "";
    loadLive(true);
  }
});

document.getElementById("jump-ask").addEventListener("click", () => {
  setTimeout(() => document.getElementById("question").focus(), 200);
});
document.getElementById("jump-report").addEventListener("click", () => {
  setTimeout(() => document.getElementById("report-district").focus(), 200);
});

populateDistricts();
loadAnnouncement();
loadLive(false);
loadMap();
