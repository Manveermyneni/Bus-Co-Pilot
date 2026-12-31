const $ = s => document.querySelector(s);
const esc = v => String(v).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const pct = v => `${Math.round(v)}%`;
const INK = "#14171c", A = "#257de0", B = "#f47230", YELLOW = "#e2c06e", RED = "#d23334";
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

class Offline extends Error {}
async function api(path, body) {
  let res;
  try {
    res = await fetch(`api/${path}`, body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch { throw new Offline(body ? "Connection lost. Your last choice was not saved. Reconnecting…" : "Reconnecting…"); }
  if (res.ok) return res.json();
  const { detail } = await res.json().catch(() => ({}));
  throw new Error(typeof detail === "string" ? detail : `Something went wrong (${res.status}). Please try again.`);
}
let toastTimer, retrying;
function say(text, stay) {
  clearTimeout(toastTimer);
  $("#problem").textContent = text;
  $("#problem").hidden = false;
  if (!stay) toastTimer = setTimeout(() => $("#problem").hidden = true, 5000);
}
/* A lost connection heals itself: keep checking, then carry on where the person was. */
function problem(e) {
  console.error(e);
  if (!(e instanceof Offline)) return say(e.message);
  say(e.message, true);
  if (retrying) return;
  retrying = setInterval(async () => {
    try { await fetch("api/routes", { method: "GET", cache: "no-store" }).then(r => { if (!r.ok) throw 0; }); } catch { return; }
    clearInterval(retrying); retrying = null;
    if (!fleet || !net) return start();
    say("Connected again.");
    loadSuggestions().catch(problem); drawBus(true).catch(problem);
  }, 2000);
}

let net, sugs = [], fleet;
const tiles = map => map.attributionControl.setPrefix("Leaflet") && L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "© OpenStreetMap contributors" }).addTo(map);

/* ---------- Pages ---------- */
let tab = "with";
function show() {
  let [page, part] = location.hash.slice(1).split("/");
  if (page === "planning") [page, part] = ["routes", "without"];  // old links still work
  if (!["routes", "fleet"].includes(page)) page = "home";
  tab = ["without", "places"].includes(part) ? "without" : "with";
  const sameView = !$(`#${page}`).hidden;
  document.querySelectorAll(".view").forEach(v => v.hidden = v.id !== page);
  document.querySelectorAll("[data-tab]").forEach(t => t.hidden = t.dataset.tab !== tab);
  const mark = (a, on) => on ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  document.querySelectorAll(".bar nav a").forEach(a => mark(a, a.hash === `#${page}`));
  document.querySelectorAll(".tabs a").forEach(a => mark(a, a.hash === (tab === "with" ? "#routes" : "#routes/without")));
  document.title = page === "home" ? "Bus Co-Pilot" : `${page === "fleet" ? "Fleet" : "Routes"} | Bus Co-Pilot`;
  if (!sameView || scrollY > 200) scrollTo({ top: 0, behavior: "instant" });
  stopPlay();
  if (page === "home") startHero(); else cancelAnimationFrame(heroFrame);
  if (page === "routes") { openMap(); drawMap(true); }
}
let heroMap, heroFrame;
function startHero() {
  cancelAnimationFrame(heroFrame);
  const city = net.routes.filter(r => !["345", "GNT"].includes(r.route_id));
  if (!heroMap) {
    heroMap = L.map("heroMap", { zoomControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false, boxZoom: false, keyboard: false, touchZoom: false, zoomSnap: .1 });
    tiles(heroMap);
  }
  heroMap.invalidateSize();
  heroMap.fitBounds(L.latLngBounds(city.flatMap(r => r.stops.map(s => s.slice(1)))), { padding: [20, 20], animate: false });
  const canvas = $("#heroBuses"), g = canvas.getContext("2d"), dpr = devicePixelRatio || 1;
  canvas.width = canvas.clientWidth * dpr; canvas.height = canvas.clientHeight * dpr;
  const paths = net.routes.flatMap(r => r.lines.map(line => {
    const p = line.map(c => heroMap.latLngToContainerPoint(c));
    const at = [0];
    for (let i = 1; i < p.length; i++) at.push(at[i - 1] + p[i].distanceTo(p[i - 1]));
    return { p, at, len: at.at(-1) };
  })).filter(x => x.len > 60);
  const buses = paths.flatMap((path, i) => [0, .5].map(o => ({ path, start: ((i * .37 + o) % 1) * 2 })));
  const spot = (path, d) => {
    let lo = 0, hi = path.at.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; path.at[m] <= d ? lo = m : hi = m; }
    const f = (d - path.at[lo]) / (path.at[hi] - path.at[lo] || 1), a = path.p[lo], b = path.p[hi];
    return [a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f];
  };
  const t0 = performance.now();
  const draw = now => {
    const t = (now - t0) / 1000, grow = still ? 1 : Math.min(1, t / 1.6), ease = 1 - (1 - grow) ** 3;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, canvas.clientWidth, canvas.clientHeight);
    g.lineWidth = 3.5; g.lineJoin = g.lineCap = "round"; g.strokeStyle = INK;
    for (const path of paths) {
      g.setLineDash([path.len * ease, path.len]);
      g.beginPath(); path.p.forEach((q, i) => i ? g.lineTo(q.x, q.y) : g.moveTo(q.x, q.y)); g.stroke();
    }
    g.setLineDash([]);
    if (grow === 1) for (const b of buses) {
      const u = (b.start + (still ? 0 : t * 22 / b.path.len)) % 2;  // there and back
      const [x, y] = spot(b.path, b.path.len * (u > 1 ? 2 - u : u));
      g.beginPath(); g.arc(x, y, 7.5, 0, 7); g.fillStyle = YELLOW; g.fill(); g.lineWidth = 3; g.stroke();
    }
    if (!still) heroFrame = requestAnimationFrame(draw);
  };
  draw(performance.now());
}
function drawDoors() {
  const none = net.places.filter(p => p.group === "none").length, first = sugs.find(s => s.kind === "New route");
  $("#doorRoutes").innerHTML = `<p class="big">${none}<small>of ${net.places.length} places have no bus on the map</small></p>` +
    (first ? `<p class="plate">${esc(first.title)}</p><p>${esc(first.reason)}</p><p><strong>${sugs.length} suggestions to check</strong>, from OpenStreetMap roads, stops and routes.</p>` : "");
  const flagged = flags(day), top = flagged[0];
  $("#doorFleet").innerHTML = `<p class="big">${flagged.length}<small>of ${fleet.days[day].length} buses need a check on day ${day}</small></p>` +
    (top ? `<p class="plate"><b>${esc(top.bus_id)}</b> Risk ${Math.round(top.risk_score)}</p><p>${esc(top.reason)}</p><p><strong>Likely area:</strong> ${esc(top.likely_component)}</p>` : "");
}

/* ---------- Routes ---------- */
const GREY = "#7d8694", KM = 1;
const inTab = (s, t) => (s.kind === "New route") === (t === "without");
let open = {}, form, route, list = "new", spot, map, layer, base;

async function loadSuggestions() {
  sugs = await api("suggestions");
  drawCards(); drawDoors();
}
function card(s) {
  const isOpen = open[tabOf(s)] === s.id, d = s.decision, sub = Object.entries(s.evidence).slice(0, 2).map(([k, v]) => `${k}: ${v}`).join(". ");
  return `<article class="sug ${isOpen ? "open" : ""}" data-id="${esc(s.id)}">
    <button class="sug-top" type="button" aria-expanded="${isOpen}"><span><strong style="color:var(--ink)">${esc(s.title)}</strong>${esc(sub)}</span>
      ${d ? `<span class="state">${d.decision === "Rejected" ? "✕" : "✓"} ${esc(d.decision)}</span>` : ""}</button>
    ${isOpen ? `<div class="sug-body"><p>${esc(s.reason)}</p>
      <dl class="facts">${Object.entries(s.evidence).map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>
      <p class="check"><strong>Check first.</strong> ${esc(s.check)}</p>
      ${d ? `${d.note ? `<p><strong>Note:</strong> ${esc(d.note)}</p>` : ""}<div><button class="btn small line" data-do="Reopened" type="button">Reopen</button></div>`
      : form ? `<form class="ask"><label for="note">${form === "Rejected" ? "Why not?" : "What should change?"}</label><textarea id="note" maxlength="1000"></textarea>
          <p class="err" role="alert"></p><div class="row"><button class="btn small dark">Save</button><button class="btn small line" data-form="" type="button">Cancel</button></div></form>`
      : `<div class="row"><button class="btn small dark" data-do="Accepted" type="button">Accept</button><button class="btn small line" data-form="Accepted with edits" type="button">Edit</button><button class="btn small line" data-form="Rejected" type="button">Reject</button></div>`}
    </div>` : ""}</article>`;
}
const tabOf = s => inTab(s, "with") ? "with" : "without";
function drawCards() {
  for (const t of ["with", "without"]) $(`#${t}Cards`).innerHTML = sugs.filter(s => inTab(s, t)).map(card).join("");
  const mine = sugs.filter(s => inTab(s, "with")), done = mine.filter(s => s.decision).length;
  $("#withCount").textContent = `${mine.length} suggested changes${done ? `, ${done} reviewed` : ""}`;
}
async function decide(decision, note = "") {
  await api("decisions/route", { id: open[tab], decision, note });
  form = null;
  await loadSuggestions();
}
for (const box of document.querySelectorAll(".cards")) {
  box.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.matches(".sug-top")) {
      const id = b.parentElement.dataset.id;
      open[tab] = id === open[tab] ? null : id; form = route = spot = null;
      drawRouteList(); drawCards(); drawMap(true);
      document.querySelector(`[data-id="${CSS.escape(id)}"] .sug-top`)?.focus({ preventScroll: true });
    } else if (b.dataset.form !== undefined) { form = b.dataset.form || null; drawCards(); $("#note")?.focus(); }
    else if (b.dataset.do) decide(b.dataset.do).catch(problem);
  });
  box.addEventListener("submit", e => {
    e.preventDefault();
    decide(form, $("#note").value).catch(err => { $(".err").textContent = err.message; });
  });
}
function drawRouteList() {
  $("#routeList").innerHTML = net.routes.map(r => `<button type="button" data-route="${esc(r.route_id)}" aria-pressed="${r.route_id === route}"><b>${esc(r.route_id)}, ${esc(r.route_name)}</b><span class="num">${r.length_km} km</span><small>${r.stops.length} stops on the map</small></button>`).join("");
}
function drawLists() {
  document.querySelectorAll("[data-list]").forEach(b => b.setAttribute("aria-pressed", b.dataset.list === list));
  document.querySelectorAll("[data-pane]").forEach(p => p.hidden = p.dataset.pane !== list);
}
function setupRoutes() {
  const none = net.places.filter(p => p.group === "none"), top = net.pairs[0], fresh = sugs.filter(s => s.kind === "New route");
  $("#withTitle").textContent = `${net.routes.length} bus routes on the map`;
  $("#mergeSays").innerHTML = top.shared_pct >= 70 ? `<strong>${esc(top.routes[0])} and ${esc(top.routes[1])} share ${top.shared_pct}% of their road.</strong> See the merge suggestion.`
    : `<strong>No routes to merge.</strong> The most road any two share is ${top.shared_pct}%, for ${esc(top.routes[0])} and ${esc(top.routes[1])}. We look for at least 70%.`;
  $("#noneCount").textContent = none.length;
  $("#noneOf").textContent = `of ${net.places.length} places have no bus stop within ${KM} km and no route passing by`;
  $("#osmRoutes").textContent = net.routes.length;
  $("#newSays").textContent = `${fresh.length} new routes would reach ${fresh.reduce((n, s) => n + s.places.length, 0)} of these places. Each one starts at a bus stand and follows real roads.`;
  $("#placeList").innerHTML = none.map(p => `<li><button type="button" data-i="${net.places.indexOf(p)}"><b>${esc(p.name)}</b><span class="num">${p.stop_km.toFixed(1)} km</span><small>${esc(p.kind[0].toUpperCase() + p.kind.slice(1))}. Distance to the nearest mapped stop.</small></button></li>`).join("");
  $("#roadList").innerHTML = net.roads.map((r, i) => `<li><button type="button" data-i="${i}"><b>${esc(r.name)}</b><span class="num">${r.none_km.toFixed(1)} km</span><small>${esc(r.kind)}. ${r.none_km.toFixed(1)} of ${r.km.toFixed(1)} km has no bus found.</small></button></li>`).join("");
  $("#routeList").onclick = e => {
    const b = e.target.closest("button"); if (!b) return;
    route = b.dataset.route === route ? null : b.dataset.route; open.with = null; form = null;
    drawRouteList(); drawCards(); drawMap(true); toMap();
    document.querySelector(`[data-route="${b.dataset.route}"]`).focus({ preventScroll: true });
    if (route) { $("#calcRoute").value = route; pickSpeed(); }
  };
  $(".lists").onclick = e => { if (e.target.dataset.list) { list = e.target.dataset.list; spot = open.without = null; drawLists(); drawCards(); drawMap(true); } };
  $("#placeList").onclick = $("#roadList").onclick = e => {
    const b = e.target.closest("button"); if (!b) return;
    spot = list === "places" ? net.places[b.dataset.i] : net.roads[b.dataset.i];
    drawMap(true); toMap();
  };
  $("#calcRoute").innerHTML = `<optgroup label="Routes with buses">${net.routes.map(r => `<option value="${esc(r.route_id)}">${esc(r.route_id)}, ${esc(r.route_name)}</option>`).join("")}</optgroup><optgroup label="Suggested new routes">${fresh.map(s => `<option value="${esc(s.id)}">${esc(s.title)}</option>`).join("")}</optgroup>`;
  $("#calcRoute").value = "5G";
  $("#calcRoute").onchange = pickSpeed;
  for (const id of ["speed", "rest", "hours", "every"]) $(`#${id}`).oninput = drawCalc;
  drawRouteList(); drawLists(); pickSpeed();
}
const toMap = () => { if (innerWidth <= 1000) $("#map").scrollIntoView({ block: "center" }); };
function openMap() {
  if (!map) {
    map = L.map("map", { zoomSnap: .25, scrollWheelZoom: false, preferCanvas: true });
    tiles(map);
    map.setView([16.51, 80.64], 12);
    base = L.layerGroup().addTo(map); layer = L.layerGroup().addTo(map);
  }
  map.invalidateSize();
}
const dot = (at, radius, fill, line = "#fff") => L.circleMarker(at, { radius, weight: 2, color: line, fillColor: fill, fillOpacity: 1 });
const tip = (m, text, permanent) => m.bindTooltip(esc(text), { className: "tag", direction: "top", offset: [0, -6], permanent });
function drawMap(fit) {
  if (!map) return;
  base.clearLayers(); layer.clearLayers();
  const s = sugs.find(x => x.id === open[tab]), chosen = net.routes.filter(r => tab === "with" && (r.route_id === route || s?.routes.includes(r.route_id)));
  const still0 = { interactive: false }, look = [];
  if (tab === "without") {
    L.polyline(net.road_lines.stop, { color: GREY, weight: 1.5, opacity: .8, ...still0 }).addTo(base);
    L.polyline(net.road_lines.none, { color: RED, weight: 2, opacity: s || spot ? .45 : .9, ...still0 }).addTo(base);
  }
  for (const r of net.routes) L.polyline(r.lines, { color: A, weight: chosen.includes(r) ? 6 : 3, opacity: chosen.length && !chosen.includes(r) ? .35 : 1, ...still0 }).addTo(base);
  if (tab === "with") {
    for (const r of chosen.length ? chosen : net.routes) for (const [name, lat, lon] of r.stops) tip(dot([lat, lon], 5, "#fff", A), name).addTo(layer);
    if (chosen.length) look.push(...chosen.flatMap(r => r.lines.flat())); else look.push(...net.routes.filter(r => r.length_km < 25).flatMap(r => r.lines.flat()));
  } else {
    for (const at of net.stops) L.circleMarker(at, { radius: 2, stroke: false, fillColor: INK, fillOpacity: 1, ...still0 }).addTo(base);
    for (const p of net.places) if (p.group === "none") tip(dot([p.lat, p.lon], 5.5, RED), `${p.name}: ${p.stop_km.toFixed(1)} km to a stop`).addTo(layer);
    if (!s && !spot) look.push(...net.places.map(p => [p.lat, p.lon]));
  }
  if (s) {
    if (s.path) {
      L.polyline(s.path, { color: "#fff", weight: 11, ...still0 }).addTo(layer);
      L.polyline(s.path, { color: B, weight: 6, ...still0 }).addTo(layer);
      tip(dot(s.path[0], 7, INK), s.kind === "Extend" ? `${s.routes[0]} ends here` : "Start", true).addTo(layer);
      look.splice(0, look.length, ...s.path, ...s.places.map(p => p.slice(1)));
    } else look.splice(0, look.length, ...s.places.map(p => p.slice(1)));
    s.places.forEach(([name, lat, lon]) => tip(dot([lat, lon], 7, B, INK), name, s.places.length < 5).addTo(layer));
  }
  if (spot?.lines) { L.polyline(spot.lines, { color: INK, weight: 6, ...still0 }).addTo(layer); look.push(...spot.lines.flat()); }
  else if (spot) { tip(dot([spot.lat, spot.lon], 9, RED, INK), `${spot.name}: ${spot.stop_km.toFixed(1)} km to a stop`, true).addTo(layer); look.push([spot.lat, spot.lon]); }
  if (fit && look.length) map.fitBounds(L.latLngBounds(look), { padding: [40, 40], maxZoom: 14, animate: false });
  const key = (c, text) => `<span class="line"><i class="key" style="background:${c}"></i>${text}</span>`, spotKey = (c, text) => `<span class="line"><i class="dot ${c}"></i>${text}</span>`;
  const mid = tab === "with" ? key(A, "Bus route") + `<span class="line"><i class="dot near" style="border-color:${A}"></i>Bus stop</span>` + (s ? `<span class="line"><i class="dot" style="background:${B};border:2px solid ${INK}"></i>Place to serve</span>` : "") + (s?.path ? key(B, "Suggested extension") : "")
    : key(A, "Has a bus route") + key(GREY, "Probably has a bus: a stop is within 1 km") + key(RED, "No bus found") + (s ? key(B, "Suggested route") : "") + spotKey("far", "Place with no bus found") + spotKey("stop", "Bus stop");
  $("#mapSays").innerHTML = mid;
}

/* ---------- Fleet ---------- */
const SENSORS = { coolant_temp_c: ["Coolant", "°C"], oil_pressure_kpa: ["Oil pressure", "kPa"], battery_voltage: ["Battery", "V"],
  fuel_rate_lph: ["Fuel use", "litres/hour"], engine_rpm: ["Engine speed", "rpm"], fault_codes: ["Fault codes", "a day"] };
const START = { "Cooling system": "coolant_temp_c", Lubrication: "oil_pressure_kpa", Electrical: "battery_voltage", "Fuel system": "fuel_rate_lph" };
let day, limit, bus, sensor, mode = "yard", timer, days, asked = 0;
const OPEN_ON = 339;  // the day the demo script uses; otherwise the latest day with an alert
const flags = d => fleet.days[d].filter(b => b.risk_score >= limit);

function setupFleet() {
  days = Object.keys(fleet.days).map(Number).sort((a, b) => a - b);
  const m = fleet.metrics;
  limit = m.threshold ?? 50;
  day = days.includes(OPEN_ON) ? OPEN_ON : days.findLast(d => flags(d).length) ?? days.at(-1);
  bus = fleet.days[day][0].bus_id;
  $("#limit").value = limit;
  const level = m.threshold == null ? "" : ` (alert at ${m.threshold})`;
  const rate = k => m[k] == null ? "–" : pct(100 * m[k]);
  $("#fleetTotals").innerHTML = `<div><b id="flagCount"></b><span>buses to check</span></div><div><b>${rate("precision")}</b><span>of alerts right${level}</span></div><div><b>${rate("recall")}</b><span>of warning days caught${level}</span></div>`;
  if (m.is_placeholder) {
    $("#placeholder").hidden = false;
    $("#placeholder").textContent = "These scores come from a placeholder model. The team's trained model will replace it.";
  }
  $("#modelTruth dd").textContent = m.is_placeholder ? "A placeholder, until the team's trained model is added." : (m.model_name ?? "The team's trained model.");
}
function drawFleet() {
  const list = fleet.days[day], hot = flags(day);
  $("#limitOut").textContent = limit;
  $("#flagCount").textContent = `${hot.length} of ${list.length}`;
  $("#dayTitle").textContent = `Day ${day}` + (day === days.at(-1) ? " (latest)" : "");
  const max = Math.max(6, ...days.map(d => flags(d).length));
  $("#days").innerHTML = days.map(d => { const n = flags(d).length; return `<button type="button" class="day ${d === day ? "on" : ""}" data-day="${d}" aria-pressed="${d === day}" aria-label="Day ${d}, ${n} flagged" title="Day ${d}: ${n} flagged"><i style="height:${n / max * 62}px"></i><span>${d}</span></button>`; }).join("");
  document.querySelectorAll("[data-mode]").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === mode));
  $("#yardTitle").textContent = hot.length ? `${hot.length} flagged for a check` : "No bus is above the alert level";
  $("#yard").innerHTML = mode === "yard"
    ? `<div class="yard">${[...list].sort((a, b) => a.bus_id.localeCompare(b.bus_id)).map(b => { const f = b.risk_score >= limit; return `<button type="button" class="bus ${f ? "flag" : ""} ${b.bus_id === bus ? "on" : ""}" data-bus="${esc(b.bus_id)}" style="--s:${b.risk_score}" aria-label="${esc(b.bus_id)}, risk ${Math.round(b.risk_score)}${f ? ", flagged" : ""}"><b>${esc(b.bus_id.replace("BUS-", ""))}</b><span>${f ? "Check " : ""}${Math.round(b.risk_score)}</span></button>`; }).join("")}</div>`
    : `<div class="scroll rank-box"><table class="rank"><thead><tr><th>Bus</th><th>Risk score</th><th>Status</th><th>Likely area</th></tr></thead><tbody>${list.map(b => { const f = b.risk_score >= limit; return `<tr class="${b.bus_id === bus ? "on" : ""}"><td class="plain"><button class="rowbtn" type="button" data-bus="${esc(b.bus_id)}"><b>${esc(b.bus_id)}</b></button></td><td class="plain num"><span class="meter"><i class="${f ? "hot" : ""}" style="width:${b.risk_score}%"></i></span>${Math.round(b.risk_score)}</td><td class="plain">${f ? "<strong>⚠ Check</strong>" : "OK"}</td><td class="plain">${esc(b.likely_component)}</td></tr>`; }).join("")}</tbody></table></div>`;
}
async function drawBus(keepSensor) {
  const b = fleet.days[day].find(x => x.bus_id === bus), f = b.risk_score >= limit;
  if (!keepSensor) sensor = START[b.likely_component] ?? "coolant_temp_c";
  const ticket = ++asked, rows = await api(`bus/${encodeURIComponent(bus)}/readings?day=${day}`);
  if (ticket !== asked) return;  // a newer click won
  const broke = rows.findLast(q => q.breakdown && q.day > day - 4)?.day;
  const found = fleet.findings[`${bus}:${day}`]?.decision;
  $("#bus").innerHTML = `<div class="score"><div><p class="plate"><b>${esc(bus)}</b></p><p style="margin-top:12px"><strong>${f ? "⚠ Needs a check" : "Below the alert level"}</strong><br>Likely area: ${esc(b.likely_component)}</p></div>
      <p class="big num" aria-label="Risk score ${Math.round(b.risk_score)} out of 100" ${f ? 'style="color:var(--red)"' : ""}>${Math.round(b.risk_score)}</p></div>
    <p>${esc(b.reason)}</p>
    ${broke && f ? `<p class="check">This bus broke down on ${broke === day ? "this day" : `day ${broke}`}. The score still includes readings from before that.</p>` : ""}
    <div class="sensors" role="group" aria-label="Reading">${Object.entries(SENSORS).map(([k, [n]]) => `<button type="button" data-sensor="${k}" aria-pressed="${k === sensor}">${n}</button>`).join("")}</div>
    <div class="chart"></div>
    <strong>What did the inspection find?</strong>
    <div class="find">${["True alert", "False alarm"].map(x => `<button type="button" class="btn small line" data-find="${x}" aria-pressed="${x === found}">${x === found ? "✓ " : ""}${x}</button>`).join("")}</div>`;
  chart(rows);
}
function chart(rows) {
  const W = 420, H = 205, l = 44, r = 12, t = 34, b = 24, [name, unit] = SENSORS[sensor];
  const v = rows.map(x => x[sensor]);
  let lo = Math.min(...v), hi = Math.max(...v);
  const pad = (hi - lo || 1) * .08; hi += pad; lo = sensor === "fault_codes" ? 0 : lo - pad;
  const x = d => l + (d - rows[0].day) / (rows.at(-1).day - rows[0].day) * (W - l - r), y = n => t + (hi - n) / (hi - lo) * (H - t - b);
  const raw = (hi - lo) / 4, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 5, 10].map(k => k * mag).find(k => k >= raw);
  const ticks = []; for (let n = Math.ceil(lo / step) * step; n <= hi; n += step) ticks.push(+n.toFixed(4));
  const box = $("#bus .chart"), last = rows.at(-1);
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${name} for the last ${rows.length} days, ending at ${last[sensor]} ${unit}">
    <text x="4" y="15" style="fill:var(--ink);font-weight:500">${name}, ${unit}</text>
    ${ticks.map(n => `<line x1="${l}" x2="${W - r}" y1="${y(n)}" y2="${y(n)}" stroke="#e7e7e7"/><text x="${l - 7}" y="${y(n) + 4}" text-anchor="end">${n}</text>`).join("")}
    ${rows.filter(q => q.breakdown).map(q => `<line x1="${x(q.day)}" x2="${x(q.day)}" y1="${t}" y2="${H - b}" stroke="#666" stroke-width="1.5" stroke-dasharray="6 4"/><text x="${x(q.day) + (x(q.day) > W - 90 ? -5 : 5)}" y="${t + 2}" text-anchor="${x(q.day) > W - 90 ? "end" : "start"}">Breakdown</text>`).join("")}
    <polyline fill="none" stroke="${A}" stroke-width="2" stroke-linejoin="round" points="${rows.map(q => `${x(q.day)},${y(q[sensor])}`).join(" ")}"/>
    <circle cx="${x(last.day)}" cy="${y(last[sensor])}" r="4.5" fill="${A}" stroke="#fff" stroke-width="2"/>
    <text x="${l}" y="${H - 6}">Day ${rows[0].day}</text><text x="${W - r}" y="${H - 6}" text-anchor="end">Day ${last.day}</text>
    <line class="cross" y1="${t}" y2="${H - b}" stroke="${INK}" hidden/></svg><div class="tip" hidden></div>`;
  const svg = box.firstChild, cross = svg.querySelector(".cross"), tip = box.lastChild;
  const hide = h => { cross.toggleAttribute("hidden", h); cross.style.display = h ? "none" : ""; tip.hidden = h; };
  hide(true);
  svg.onpointermove = e => {
    const s = svg.getBoundingClientRect(), px = (e.clientX - s.left) / s.width * W;
    const q = rows.reduce((m, c) => Math.abs(x(c.day) - px) < Math.abs(x(m.day) - px) ? c : m);
    cross.setAttribute("x1", x(q.day)); cross.setAttribute("x2", x(q.day));
    tip.textContent = `Day ${q.day}: ${q[sensor]} ${unit}`; hide(false);
    tip.style.left = `${Math.min(Math.max(x(q.day) / W * s.width, 85), s.width - 75)}px`;
  };
  svg.onpointerleave = () => hide(true);
}
function goDay(d, follow) {
  day = d;
  if (follow) bus = fleet.days[d][0].bus_id;
  drawFleet(); drawBus().catch(problem); drawDoors();
}
function stopPlay() { clearInterval(timer); timer = null; $("#play").textContent = "Play 28 days"; }
$("#play").addEventListener("click", () => {
  if (timer) return stopPlay();
  $("#play").textContent = "Pause";
  let i = day === days.at(-1) ? 0 : days.indexOf(day);
  goDay(days[i], true);
  timer = setInterval(() => { if (++i >= days.length) return stopPlay(); goDay(days[i], true); }, 900);
});
$("#days").addEventListener("click", e => {
  const b = e.target.closest("[data-day]");
  if (!b) return;
  stopPlay(); goDay(+b.dataset.day, true); $(`[data-day="${day}"]`).focus({ preventScroll: true });
});
$("#limit").addEventListener("input", e => { limit = +e.target.value; drawFleet(); drawDoors(); });
$("#limit").addEventListener("change", () => drawBus(true).catch(problem));
$("#fleet .toggle").addEventListener("click", e => { if (e.target.dataset.mode) { mode = e.target.dataset.mode; drawFleet(); } });
$("#yard").addEventListener("click", e => {
  const b = e.target.closest("[data-bus]");
  if (!b) return;
  stopPlay(); bus = b.dataset.bus; drawFleet(); drawBus().catch(problem); $(`[data-bus="${CSS.escape(bus)}"]`).focus({ preventScroll: true });
});
$("#bus").addEventListener("click", async e => {
  const b = e.target.closest("button");
  if (!b) return;
  stopPlay();
  try {
    if (b.dataset.sensor) sensor = b.dataset.sensor;
    if (b.dataset.find) {
      const key = `${bus}:${day}`;
      fleet.findings[key] = await api("decisions/bus", { bus_id: bus, day, decision: b.dataset.find });
    }
    await drawBus(true);
  } catch (err) { problem(err); }
});

/* ---------- Trip calculator ---------- */
const clock = h => `${h % 12 || 12} ${h < 12 ? "am" : "pm"}`;
const calcPick = () => { const id = $("#calcRoute").value; return net.routes.find(r => r.route_id === id) ?? sugs.find(s => s.id === id); };
function pickSpeed() { $("#speed").value = calcPick().length_km > 25 ? 25 : 15; drawCalc(); }
function drawCalc() {
  const km = calcPick().length_km, speed = +$("#speed").value, rest = +$("#rest").value, hours = +$("#hours").value, every = +$("#every").value;
  $("#speedOut").textContent = `${speed} km/h`; $("#restOut").textContent = `${rest} min`; $("#hoursOut").textContent = `${hours} hours`; $("#everyOut").textContent = `${every} min`;
  const ride = Math.max(1, Math.round(km / speed * 60)), turn = ride + rest;
  const each = Math.floor((hours * 60 + rest) / turn);  // no break needed after the last trip
  const buses = Math.ceil(2 * turn / every);
  const time = m => m < 60 ? `${m}<small>min</small>` : `${Math.floor(m / 60)}<small>h</small> ${m % 60}<small>min</small>`;
  $("#calcTiles").innerHTML = [[time(ride), "for one trip, one way"], [each, "trips a day for one bus"], [time(2 * turn), "to go and come back, with breaks"], [each > 1 ? buses : "–", `${buses === 1 ? "bus" : "buses"} needed for one every ${every} min`]]
    .map(([b, label]) => `<div class="tile"><b>${b}</b><span>${label}</span></div>`).join("");
  const wide = m => `style="width:${m / (hours * 60) * 100}%"`;
  $("#dayStrip").innerHTML = `<div class="strip" role="img" aria-label="${each} trips in ${hours} hours">${Array.from({ length: each }, (_, i) => `<i class="${i % 2 ? "back" : "out"}" ${wide(ride)}></i>${i < each - 1 ? `<i ${wide(rest)}></i>` : ""}`).join("")}</div>
    <div class="strip-ends"><span>5 am</span><span><i class="key" style="background:${A}"></i>Going <i class="key" style="background:${B};margin-left:12px"></i>Coming back</span><span>${clock((5 + hours) % 24)}</span></div>`;
  $("#calcSays").innerHTML = each ? `<strong>${km} km at ${speed} km/h is ${ride} minutes.</strong> Going and coming back takes ${2 * turn} minutes with breaks. ${2 * turn} ÷ ${every} means ${buses} ${buses === 1 ? "bus" : "buses"}.` : "One trip does not fit in this working day.";
}

/* ---------- Start ---------- */
let started;
async function start() {
  try {
    [net, fleet, sugs] = await Promise.all([api("routes"), api("fleet"), api("suggestions")]);
    setupRoutes(); setupFleet(); drawCards(); drawDoors();
    drawFleet(); await drawBus();
    $("#problem").hidden = true;
    show();
    if (started) return;
    started = true;
    addEventListener("hashchange", show);
    let wait; addEventListener("resize", () => { clearTimeout(wait); wait = setTimeout(() => { if (!$("#home").hidden) startHero(); map?.invalidateSize(); }, 200); });
  } catch (e) { net = fleet = undefined; problem(e); }
}
start();
