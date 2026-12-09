let map, markers = [], allNeeds = [], currentFilter = "all";
const colors = { critical: "red", high: "orange", medium: "green" };

function escapeHtml(str) {
  return String(str ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

async function loadMap() {
  map = L.map("map").setView([25.0, 91.3], 8);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18 }).addTo(map);
  const res = await fetch("/api/map-data");
  allNeeds = await res.json();
  drawMarkers();
  const facts = await (await fetch("/api/flood-facts")).json();
  document.getElementById("facts").innerHTML = "<b>Satellite (Sentinel-2 NDWI, 18 June 2024)</b><br>" +
    facts.map(f => `${f.district}: ${f.flooded_area_km2} km2 flooded, +${f.increase_pct}%`).join("<br>");
}

function drawMarkers() {
  markers.forEach(m => map.removeLayer(m));
  markers = [];
  allNeeds.filter(n => currentFilter === "all" || n.need === currentFilter).forEach(n => {
    const m = L.circleMarker([n.lat, n.lon], { radius: 10, color: colors[n.urgency] || "gray", fillOpacity: 0.7 })
      .bindPopup(`<b>${escapeHtml(n.upazila)}, ${escapeHtml(n.district)}</b><br>Need: ${escapeHtml(n.need)} (${escapeHtml(n.urgency)})<br>${escapeHtml(n.text)}<br><small>${escapeHtml(n.time)}</small>`);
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

document.getElementById("ask-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = document.getElementById("question").value.trim();
  if (!q) return;
  const box = document.getElementById("answer");
  box.textContent = "Thinking...";
  const res = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q }) });
  const data = await res.json();
  box.textContent = data.answer + `\n\nConfidence: ${data.confidence}%`;
  document.getElementById("sources").innerHTML = "<b>Sources</b><br>" +
    data.sources.map(s => `[${escapeHtml(s.type)}] ${escapeHtml(s.text)} (${escapeHtml(s.source)})`).join("<br>");
});

async function loadLive(force) {
  try {
    const url = force ? "/api/live?force=true" : "/api/live";
    const data = await fetch(url).then(r => r.json());
    document.getElementById("live-time").textContent = data.fetched_at ? "— " + data.fetched_at + (data.stale ? " (stale, offline)" : "") : "";
    document.getElementById("live-rows").innerHTML = (data.districts || []).map(d =>
      `${escapeHtml(d.district)}: ${escapeHtml(d.temperature_c)}°C, rain now ${escapeHtml(d.precipitation_mm_now)} mm, next 24h ${escapeHtml(d.rain_24h_mm)} mm, 72h ${escapeHtml(d.rain_72h_mm)} mm — <b>risk: ${escapeHtml(d.flood_risk)}</b>`
    ).join("<br>") || "Live weather unavailable right now.";
  } catch (e) {
    document.getElementById("live-rows").textContent = "Live weather unavailable right now.";
  }
}

document.getElementById("refresh-live").addEventListener("click", () => loadLive(true));
setInterval(() => loadLive(false), 600000); // auto-refresh every 10 minutes

document.getElementById("report-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = document.getElementById("report-text").value.trim();
  if (!text) return;
  const res = await fetch("/api/report", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
  const data = await res.json();
  document.getElementById("report-result").textContent = data.ok
    ? `Added: ${data.record.district} — ${data.record.need} (${data.record.urgency})`
    : data.error;
  if (data.ok) {
    document.getElementById("report-text").value = "";
    const r = await fetch("/api/map-data");
    allNeeds = await r.json();
    drawMarkers();
  }
});

document.getElementById("area-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("area-name").value.trim();
  if (!name) return;
  const res = await fetch("/api/areas", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }) });
  const data = await res.json();
  document.getElementById("area-result").textContent = data.ok
    ? `Added ${data.area.name} (${data.area.lat}, ${data.area.lon}) — now watching it live.`
    : data.error;
  if (data.ok) {
    document.getElementById("area-name").value = "";
    loadLive(true);
  }
});

loadLive(false);
loadMap();
