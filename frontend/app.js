let map, markers = [], allNeeds = [], currentFilter = "all", currentStatus = "all";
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
                 (currentStatus === "all" || (n.status || "Confirmed") === currentStatus))
    .forEach(n => {
      const status = n.status || "Confirmed";
      const badgeClass = status === "Confirmed" ? "badge-confirmed" : "badge-unconfirmed";
      const m = L.circleMarker([n.lat, n.lon], {
        radius: 10,
        color: colors[n.urgency] || "gray",
        fillOpacity: 0.75
      }).bindPopup(
        `<b>${escapeHtml(n.upazila || n.district)}, ${escapeHtml(n.district)}</b> ` +
        `<span class="badge ${badgeClass}">${escapeHtml(status)}</span><br>` +
        `Need: <b>${escapeHtml(n.need)}</b> (${escapeHtml(n.urgency)})<br>` +
        `${escapeHtml(n.text)}<br>` +
        `<small>${escapeHtml(n.time)}</small>`
      );
      m.addTo(map);
      markers.push(m);
    });
}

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
    ? `Added: ${data.record.district} — ${data.record.need} (${data.record.urgency}) [${data.record.status}]`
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
