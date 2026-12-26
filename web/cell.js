"use strict";
/* One cell of the table, a law at a size: a room for the seeds at the lowest energy and one for those on their way, then every seed as a dot, the ways down and the probes; and one seed, large. */

const cellKey = () => [S.law, S.n, S.engine, S.start].join();
const G = { key: "", boxes: new Map(), page: { final: 0, going: 0 }, only: { final: null, going: null }, rows: +store.get("rows", 2) || 2 };
const nameOf = (p) => (p.going ? p.looks : p.end);
const isFinal = (p) => !p.going && (p.above == null || p.above < 1e-6); /* null: no lowest energy is known for the law, so where it ended is all there is to say */
/* how sure a share is: the 95% range of Wilson */
const range = (k, n) => { const z = 1.96, p = k / n, d = 1 + z * z / n, m = (p + z * z / (2 * n)) / d, r = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d, f = (v) => (100 * v < 10 ? (100 * v).toFixed(1) : (100 * v).toFixed(0)); return `${f(Math.max(0, m - r))}% and ${f(Math.min(1, m + r))}%`; };
const percent = (k, n) => { const v = 100 * k / n; return (v > 0 && v < 1 ? v.toFixed(1) : v.toFixed(0)) + "%"; };
function kindsIn(points) {
  const held = new Map(); for (const p of points) { const name = nameOf(p); if (!held.has(name)) held.set(name, []); held.get(name).push(p); }
  return [...held].map(([name, of]) => ({ name, of })).sort((a, b) => (kindOf(a.name) === 0) - (kindOf(b.name) === 0) || kindOf(a.name) - kindOf(b.name) || b.of.length - a.of.length || a.name.localeCompare(b.name));
}

const ROOMS = [["final", "At the lowest energy", "No graph of this size can go lower under this law, so these have nowhere left to fall."], ["going", "Still on their way", "What each looks like now, which is not yet what it becomes. A running seed is looked at again every 5 seconds, a waiting one after its next turn."]];
async function drawCell() {
  const box = $("cell"), c = cellOf(S.law, S.n), law = S.state.laws.find((l) => l.id === S.law);
  box.style.setProperty("--hue", hue(S.law));
  if (G.key !== cellKey()) {
    G.key = cellKey(); for (const b of G.boxes.values()) b.player.drop(); G.boxes.clear(); G.page = { final: 0, going: 0 }; G.only = { final: null, going: null }; S.plotted = "";
    box.innerHTML = `<header><div><h2 id="c-title"></h2><p id="c-said"></p></div><button type="button" class="go small keeper" data-grow="1">Grow a new seed, first in line</button></header>
      ${ROOMS.map(([side, title, said]) => `<section class="room" id="room-${side}"><div class="roomhead"><h3>${title}<span id="count-${side}"></span></h3><p>${said}</p></div><div class="dist" id="dist-${side}"></div>${side === "going" ? `<p class="fore" id="resting"></p><p class="fore" id="fore-going"></p>` : ""}<div class="grid" id="grid-${side}"></div>
        <div class="roomfoot"><button type="button" data-more="${side}">Other seeds</button><label>Rows <select data-rows>${[1, 2, 3, 5].map((r) => `<option ${r === G.rows ? "selected" : ""}>${r}</option>`).join("")}</select></label><span id="picked-${side}"></span></div></section>`).join("")}
      <div class="plots" id="plots"></div>`;
  }
  $("c-title").innerHTML = `<code>${hashOf(law)}</code> at N = ${big(S.n)}`;
  if (!c || !c.points.length) { $("c-said").textContent = c ? `${big(c.asked)} seeds wait for their first turn.` : "No runs here yet."; for (const [side] of ROOMS) $("room-" + side).hidden = true; $("plots").innerHTML = ""; return; }
  const blind = c.points.some((p) => p.above == null), [heading, about] = blind ? ["Ended", "The lowest energy of this law is not known. These ended by GSD\u2019s own rule, or at a limit."] : ROOMS[0].slice(1);
  document.querySelector("#room-final h3").firstChild.data = heading; document.querySelector("#room-final .roomhead p").textContent = about;
  $("c-said").textContent = blind ? `${big(c.runs)} of ${big(c.asked)} seeds ended. The median is at ${short(c.sweeps_middle)} sweeps after ${span(c.cpu_middle)}.` : `${c.reached} of ${big(c.asked)} seeds are at the lowest energy. ${c.reached ? `The median took ${short(c.sweeps_floor_middle)} sweeps and ${span(c.cpu_floor_middle)} to get there.` : `The median is at ${short(c.sweeps_middle)} sweeps after ${span(c.cpu_middle)}.`}`;
  for (const [side] of ROOMS) drawRoom(c, side);
  const key = [G.key, c.runs, c.points.reduce((a, p) => a + p.sweeps, 0), S.picked, box.clientWidth].join(); if (S.plotted === key) return; S.plotted = key;
  const curves = await ask(`/api/curves?law=${S.law}&n=${S.n}&engine=${S.engine}&start=${S.start}`); if (S.plotted !== key) return;
  const names = { d_s: "d_s, a walk\u2019s return", d_V: "d_V, growing balls", d_B: "d_B, covering boxes", d_w: "d_w, a walk\u2019s reach" }, kinds = new Map(c.points.map((p) => [p.id, kindOf(nameOf(p))]));
  const split = c.points.some((p) => p.thin), none = split ? "<td></td><td></td>" : "";
  const rows = Object.entries(names).map(([p, name]) => { const q = c.probes[p]; return `<tr><td>${name}</td><td class="n">${q.read ? num(q.middle) : "\u2013"}</td><td>${q.read ? `${num(q.low)} to ${num(q.high)}` : ""}</td>${split ? `<td class="n">${num(q.thick)}</td><td class="n">${num(q.thin)}</td>` : ""}<td>${q.read} of ${q.of}${q.refused.length ? `; ${q.refused.map(([r, k]) => `${refusal(r)} ${k}`).join(", ")}` : ""}</td></tr>`; }).join("")
    + (c.curvature ? `<tr><td>curvature, mean over links</td><td class="n">${num(c.curvature.middle, 3)}</td><td>${num(c.curvature.low, 3)} to ${num(c.curvature.high, 3)}</td>${none}<td>${c.runs} of ${c.runs}</td></tr>` : "")
    + (c.cubes ? `<tr><td>cubes a node (1 in a 3D grid)</td><td class="n">${num(c.cubes.middle, 3)}</td><td>at most ${num(c.cubes.high, 3)}</td>${none}<td>the lab\u2019s own count</td></tr>` : "")
    + (c.right_degree != null ? `<tr><td>nodes at degree ${law.k}</td><td class="n">${num(100 * c.right_degree, 1)}%</td><td></td>${none}<td>mean of the runs</td></tr>` : "");
  $("plots").innerHTML = `<figure><figcaption><h3>Every seed</h3><span>One dot a seed, coloured by its shape; a flat dot is a thin one, an open dot is still on its way. Press one to watch it.</span></figcaption>${strip(c)}</figure>
    <figure><figcaption><h3>The way down</h3><span>Energy above the lowest, a node, over sweeps, both on a log axis. One line a seed; dashed: from a random graph. A seed that has arrived touches the level line, the lowest energy.</span></figcaption>${ways(curves.curves, kinds, S.n)}</figure>
    ${law.k ? `<figure><figcaption><h3>Links a node</h3><span>The mean over the graph, from what it began with. The level line is the ${law.k} the law wants: the seeds come to it from both sides.</span></figcaption>${linksWay(curves.curves, kinds, law.k)}</figure>` : ""}
    ${c.runs ? `<figure><figcaption><h3>What the probes read</h3><span>GSD\u2019s four dimension probes and its curvature probe, on the last graph of each run that ended</span></figcaption><div class="scroll"><table class="plain"><thead><tr><th>Probe</th><th class="n">Median</th><th>Range</th>${split ? `<th class="n" data-tip="The median of those whose largest piece is at most four times as long as it is round">Thick</th><th class="n" data-tip="The median of the thin ones">Thin</th>` : ""}<th>Read on</th></tr></thead><tbody>${rows}</tbody></table></div></figure>` : ""}`;
}

const thins = (of) => { const k = of.filter((p) => p.thin).length; return !k ? "" : k === of.length ? ", thin" : `, ${k} thin`; };
/* ---- a room: how the types share it, and a few seeds of each, replayed */
function drawRoom(c, side) {
  const all = c.points.filter((p) => isFinal(p) === (side === "final")), room = $("room-" + side), open = side === "going"; room.hidden = !all.length;
  const dropBut = (keep) => { for (const [k, b] of G.boxes) if (b.side === side && !keep.has(k)) { b.player.drop(); b.el.remove(); G.boxes.delete(k); } };
  if (!all.length) return dropBut(new Set());
  const kinds = kindsIn(all), only = kinds.some((k) => k.name === G.only[side]) ? G.only[side] : (G.only[side] = null);
  $("count-" + side).textContent = ` ${big(all.length)}`;
  /* from each start a bar of its own, so that the two can be held against each other */
  const starts = [...new Set(all.map((p) => p.start))].sort(), stackOf = (points, said) => { const parts = kinds.flatMap((k) => { const own = points.filter((p) => nameOf(p) === k.name), thin = own.filter((p) => p.thin).length; return [[k.name, own.length - thin, ""], [k.name, thin, "thin"]]; }).filter(([, k]) => k); return `<div class="stack">${said ? `<span>from ${said}, ${big(points.length)}</span>` : ""}${parts.map(([name, k, thin]) => `<i class="${open ? "open" : thin}" style="flex:${k};--hue:${kindHue(name)}" data-tip="${said ? `From ${said}, ` : ""}${esc(label(name))}${thin && ", thin"}: ${k} of ${points.length}. The true share lies between ${range(k, points.length)} (95%)">${k / points.length > 0.06 ? percent(k, points.length) : ""}</i>`).join("")}</div>`; };
  $("dist-" + side).innerHTML = `${starts.length > 1 ? starts.map((s) => stackOf(all.filter((p) => p.start === s), s)).join("") : stackOf(all, "")}
    <div class="chips">${kinds.map((k) => `<button type="button" data-only="${side}" data-name="${esc(k.name)}" aria-pressed="${only === k.name}" style="--hue:${kindHue(k.name)}" class="${open ? "open" : ""}" data-tip="${esc([MEANS[k.name], open ? becameOf(k.name) : "", "Press to show only these."].filter(Boolean).join(" "))}"><i></i>${esc(label(k.name))} <b>${percent(k.of.length, all.length)}</b> <span>${k.of.length}${thins(k.of)}</span></button>`).join("")}${only ? `<button type="button" class="quiet" data-only="${side}" data-name="">Show all types</button>` : ""}</div>${all.some((p) => p.thin) ? `<p class="fore">${THIN_SAID}</p>` : ""}`;
  /* one of each type, then a second of each, until the room is full */
  const grid = $("grid-" + side), least = Math.min(236, grid.clientWidth), slots = Math.max(1, Math.floor((grid.clientWidth + 12) / (least + 12))) * G.rows, shown = (p) => G.boxes.has(side + p.id);
  const lists = kinds.filter((k) => !only || k.name === only).map((k) => [...k.of].sort(open ? (a, b) => (b.first || 0) - (a.first || 0) || shown(b) - shown(a) || (b.running || 0) - (a.running || 0) || b.share - a.share || a.seed - b.seed : (a, b) => a.seed - b.seed));
  const count = lists.reduce((a, l) => a + l.length, 0), taken = lists.map(() => 0), picks = [];
  while (picks.length < Math.min(slots, count)) lists.forEach((l, i) => { if (picks.length < slots && taken[i] < l.length) picks.push([i, taken[i]++]); });
  const chosen = picks.map(([i, r]) => lists[i][(r + G.page[side] * taken[i]) % lists[i].length]);
  if (open) { tellForecast(kinds); const there = all.filter((p) => p.going && atLowest(p)).length; $("resting").textContent = !there ? "" : there === 1 ? "One of these was saved at the lowest energy. It ends as soon as its turn comes." : `${there} of these were saved at the lowest energy. They end as soon as their turn comes.`; }
  dropBut(new Set(chosen.map((p) => side + p.id)));
  chosen.forEach((p, at) => { let b = G.boxes.get(side + p.id); if (!b) { b = makeBox(p, side); G.boxes.set(side + p.id, b); } if (grid.children[at] !== b.el) grid.insertBefore(b.el, grid.children[at] || null); tellBox(b, p); });
  room.querySelector("[data-more]").hidden = chosen.length >= count;
  $("picked-" + side).textContent = `${chosen.length} of ${big(all.length)} shown${kinds.length > 1 && !only ? ", taken evenly over the types" : ""}`;
}
/* what became of ended seeds that looked like these: worth showing because it mostly says that the look does not tell */
const rest = (ends, total) => { const k = Object.values(ends).sort((a, b) => b - a).slice(3).reduce((a, b) => a + b, 0); return k ? `, others ${percent(k, total)}` : ""; };
const share = (ends, total) => Object.entries(ends).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([e, k]) => `${label(e)} ${percent(k, total)}`).join(", ") + rest(ends, total);
const sum = (o) => Object.values(o).reduce((a, b) => a + b, 0);
async function loadForecast() { const key = cellKey(), at = Date.now(); if (S.forecast?.key === key && at - S.forecast.at < 20000) return; S.forecast = { ...(S.forecast?.key === key ? S.forecast : {}), key, at }; try { const f = await ask(`/api/forecast?law=${S.law}&n=${S.n}&engine=${S.engine}&start=${S.start}`); if (S.forecast.key === key) S.forecast = { ...f, key, at: Date.now() }; } catch { /* asked again later */ } }
const becameOf = (name) => { const f = S.forecast; if (!f?.looks?.[name] || f.filmed < 5) return ""; return `Ended seeds that once looked like this became: ${share(f.looks[name], sum(f.looks[name]))}. Of all ended seeds here: ${share(f.ends, sum(f.ends))}.`; };
function tellForecast(kinds) {
  loadForecast(); const f = S.forecast, main = kinds.find((k) => becameOf(k.name)), to = $("fore-going"); if (!to) return;
  to.textContent = main ? `${f.filmed} ended seeds of this cell are filmed. Those that once looked like \u201c${label(main.name)}\u201d became: ${share(f.looks[main.name], sum(f.looks[main.name]))}. Of all ended seeds: ${share(f.ends, sum(f.ends))}.` : "";
}
function otherSeeds(side) { G.page[side]++; for (const [k, b] of G.boxes) if (b.side === side) { b.player.drop(); b.el.remove(); G.boxes.delete(k); } drawCell(); }

/* a run of an earlier build can have been saved at the lowest energy, where it used to rest for a while */
const atLowest = (g) => g?.above != null && g.above <= 1e-9;

function makeBox(p, side) {
  const el = document.createElement("article"); el.className = side === "going" ? "box open" : "box";
  el.innerHTML = `<header><i></i><b></b><span></span></header><p class="made"></p><canvas></canvas><div class="line"><i></i></div><footer><span class="at"></span>${side === "going" ? `<button type="button" data-first="${p.id}"></button>` : ""}</footer>`;
  const said = el.querySelector(".at"), bar = el.querySelector(".line i"), b = { el, side, id: p.id }; let last = 0;
  b.player = new Player(el.querySelector("canvas"), COLOURS, { onpress: () => openRun(p.id), ontick: (q) => {
    const now = performance.now(); if (now - last < 110) return; last = now; bar.style.width = `${q.length > 1 ? 100 * Math.max(0, q.at) / (q.length - 1) : 100}%`;
    const f = q.told; if (f) said.textContent = `${short(f.s)} sweeps, ${f.name ? label(f.name) : OPEN}`;
  } });
  return b;
}
function tellBox(b, p) {
  const name = nameOf(p); b.el.style.setProperty("--hue", kindHue(name)); b.el.querySelector("header b").textContent = label(name); const made = b.el.querySelector(".made"); made.textContent = p.made_of ? `${measuresOf(p.made_of)}${p.thin ? ", thin" : ""}` : ""; made.hidden = !p.made_of; if (p.made_of) made.dataset.tip = `Steps round \u00d7 length (nodes over steps)${p.made_of.length > 1 ? ", after the nodes of each piece" : ""}. ${p.thin ? THIN_SAID : ""}`;
  b.el.querySelector("header span").textContent = `${S.start === "both" ? `${p.start}, ` : ""}seed ${p.seed}${b.side === "final" || !p.going ? "" : p.first ? ", first" : atLowest(p) ? ", at the lowest" : p.running ? ", running" : p.paused ? ", paused" : ""}`;
  if (p.going) { const f = b.el.querySelector("[data-first]"); const live = p.first || !D.admin; f.textContent = live ? "Watch live" : "Run first"; f.dataset.on = live ? 1 : ""; f.hidden = !D.admin && !p.running; b.el.title = `${startSaid(p)}. ${percent(p.share, 1)} of its nodes are right so far${p.above == null ? "" : `; ${num(p.above, 4)} a node above the lowest energy`}${atLowest(p) ? ". It ends as soon as its turn comes" : ""}`; }
  else if (b.side === "going") b.el.querySelector("[data-first]")?.remove();
  if (b.sweeps !== p.sweeps) { b.sweeps = p.sweeps; loadFilm(b); }
}

/* ---- films, a few at a time */
const wanted = []; let loading = 0;
function loadFilm(b) { if (!wanted.includes(b)) wanted.push(b); nextFilm(); }
function nextFilm() {
  while (loading < 4 && wanted.length) {
    const b = wanted.shift(); if (G.boxes.get(b.side + b.id) !== b) continue; loading++;
    fetchFilm(b.id).then((film) => {
      if (G.boxes.get(b.side + b.id) !== b || !film.frames.length) return;
      b.player.show(b.id, film, { k: S.state.laws.find((l) => l.id === S.law).k });
    }).catch(() => { b.sweeps = null; }).finally(() => { loading--; nextFilm(); });
  }
}
async function fetchFilm(id) { const a = await fetch(here(`/api/film?id=${id}`)); if (!a.ok) throw new Error("no film"); return Film.parse(await a.arrayBuffer()); }

/* ---- every seed, and the ways down */
function ticks(top) { const raw = top / 4, p = 10 ** Math.floor(Math.log10(raw)), s = [1, 2, 2.5, 5, 10].map((m) => m * p).find((m) => m >= raw); const out = []; for (let v = 0; v <= top * 1.0001; v += s) out.push(+v.toPrecision(6)); return out; }
const plotWide = () => { const w = $("cell").clientWidth - 42; return Math.max(280, Math.round(w >= 968 ? (w - 48) / 2 : w)); };
function strip(c) {
  const W = plotWide(), H = 250, B = 34, r = c.points.every(isFinal) ? Math.max(3.4, Math.min(10, Math.sqrt((W - 28) * (H - 64) * 0.5 / (4 * c.points.length)))) : c.points.length > 160 ? 3.4 : 5, high = Math.floor((H - B - 22) / (2 * r)), low = H - B - 9;
  const there = kindsIn(c.points.filter(isFinal)).flatMap((k) => k.of), rest = c.points.filter((p) => !isFinal(p)).sort((a, b) => a.above - b.above), rows = Math.min(high, Math.max(1, Math.ceil(Math.sqrt(there.length * (rest.length ? 0.7 : 0.3))))), cols = there.length ? Math.max(9, Math.ceil(there.length / rows)) : 0;
  const L = 14 + (cols ? cols * 2 * r + 26 : 0), R = 14, top = Math.max(0.02, ...rest.map((p) => p.above)) * 1.06, x = (v) => L + (W - L - R) * v / top, lots = new Map();
  const dot = (p, cx, cy) => `<ellipse class="dot ${p.going ? "onway" : ""} ${S.picked === p.id ? "on" : ""}" style="--hue:${kindHue(nameOf(p))}" data-run="${p.id}" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" rx="${r - (p.going ? 0.6 : 0)}" ry="${p.thin ? r * 0.42 : r - (p.going ? 0.6 : 0)}" data-tip="${startSaid(p)}, seed ${p.seed}: ${esc(label(nameOf(p)))}${p.made_of ? ` ${measuresOf(p.made_of)}${p.thin ? ", thin" : ""}` : ""}${p.going ? " so far" : ""}${isFinal(p) || p.above == null ? "" : `, ${num(p.above, 4)} above the lowest`}, ${short(p.sweeps)} sweeps, ${span(p.cpu)}"/>`;
  let dots = there.map((p, i) => dot(p, 14 + r + Math.floor(i / rows) * 2 * r, low - (i % rows) * 2 * r)).join("");
  for (const p of rest) { const at = Math.round((x(p.above) - L) / (2 * r)), k = lots.get(at) || 0; lots.set(at, k + 1); dots += dot(p, L + at * 2 * r + Math.floor(k / high) * 3, low - (k % high) * 2 * r); }
  return `<svg viewBox="0 0 ${W} ${H}" width="100%">${cols ? `<path class="floor" d="M14 ${H - B}H${L - 26}"/><text x="14" y="${H - B + 19}">at the lowest</text>` : ""}${rest.length ? `${ticks(top).filter((v) => v || !cols).map((v) => `<path class="ax" d="M${x(v)} ${H - B}v5"/><text x="${x(v)}" y="${H - B + 19}" text-anchor="middle">${v}</text>`).join("")}<path class="ax" d="M${L} ${H - B}H${W - R}"/><text x="${W - R}" y="12" text-anchor="end">energy above the lowest, a node</text>` : ""}${dots}</svg>`;
}
function ways(curves, kinds, n) {
  const W = plotWide(), H = 250, L = 44, R = 10, B = 34, T = 8, lines = curves.filter((c) => c.floor != null && c.curve.length > 1);
  if (!lines.length) return `<p class="hint">Nothing to draw yet.</p>`;
  const far = Math.max(...lines.map((c) => c.curve.at(-1)[0])), top = Math.max(...lines.flatMap((c) => c.curve.map((p) => p[1] - c.floor))), x = (s) => L + (W - L - R) * Math.log10(Math.max(1, s)) / Math.log10(Math.max(10, far)), y = (v) => H - B - heightOf(v, n, top, H - B - T);
  const by = []; for (let p = 0; 10 ** p <= far * 1.01; p += far > 1e6 ? 2 : 1) by.push(10 ** p);
  return `<svg viewBox="0 0 ${W} ${H}" width="100%"><text x="${L - 6}" y="${y(0) + 4}" text-anchor="end">0</text>${decadesOf(n, top).filter((v) => y(0) - y(v) > 14).map((v) => `<path class="ax" d="M${L} ${y(v)}H${W - R}"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")}${by.map((v) => `<text x="${x(v)}" y="${H - B + 19}" text-anchor="middle">${v >= 1000 ? short(v) : v}</text>`).join("")}<path class="floor" d="M${L} ${y(0)}H${W - R}"/>${lines.sort((a, b) => (S.picked === a.id) - (S.picked === b.id)).map((c) => `<path class="way ${S.picked === c.id ? "on" : ""}" style="--hue:var(--s${kinds.get(c.id) || 0})${c.start === "random" ? ";stroke-dasharray:5 3" : ""}" data-run="${c.id}" d="M${c.curve.map((p) => `${x(p[0]).toFixed(1)} ${y(p[1] - c.floor).toFixed(1)}`).join("L")}"/>`).join("")}</svg>`;
}

/* how many links a node has on the way, on a log axis that begins with the graph a seed was given */
function linksWay(curves, kinds, k) {
  const W = plotWide(), H = 250, L = 44, R = 10, B = 34, T = 8, lines = curves.filter((c) => c.curve.length > 1); if (!lines.length) return `<p class="hint">Nothing to draw yet.</p>`;
  const begins = (c) => (c.start === "empty" ? 0 : c.degree), far = Math.max(10, ...lines.map((c) => c.curve.at(-1)[0])), top = Math.max(2 * k, ...lines.map((c) => Math.max(begins(c) ?? 0, ...c.curve.map((p) => p[2])))) * 1.03, low = -1, x = (s) => L + (W - L - R) * (Math.log10(Math.max(10 ** low, s)) - low) / (Math.log10(far) - low), y = (v) => H - B - (H - B - T) * v / top;
  const by = []; for (let p = 0; 10 ** p <= far * 1.01; p += far > 1e6 ? 2 : 1) by.push(10 ** p);
  return `<svg viewBox="0 0 ${W} ${H}" width="100%">${ticks(top).map((v) => `<path class="ax" d="M${L} ${y(v)}H${W - R}"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")}<text x="${L}" y="${H - B + 19}">start</text>${by.map((v) => `<text x="${x(v)}" y="${H - B + 19}" text-anchor="middle">${v >= 1000 ? short(v) : v}</text>`).join("")}${lines.map((c) => { const from = begins(c), way = [...(from == null ? [] : [[0, 0, from]]), ...c.curve]; return `<path class="way ${S.picked === c.id ? "on" : ""}" style="--hue:var(--s${kinds.get(c.id) || 0})${c.start === "random" ? ";stroke-dasharray:5 3" : ""}" data-run="${c.id}" d="M${way.map((p) => `${x(p[0]).toFixed(1)} ${y(p[2]).toFixed(1)}`).join("L")}"/>`; }).join("")}<path class="floor" d="M${L} ${y(k)}H${W - R}" pointer-events="none"/></svg>`;
}

/* ---- one seed, large: replayed, or live while it runs */
let big3d, O = null, readAt = 0;
async function openRun(id, live = false) {
  S.picked = id; const box = $("graphbox"), mine = O = { id, mode: "replay", film: null, run: null };
  $("graphsaid").textContent = "Fetching its film"; $("graphnow").textContent = ""; $("graphfacts").innerHTML = $("timeline").innerHTML = $("g-reads").innerHTML = ""; $("g-first").hidden = $("g-mode").hidden = $("g-wait").hidden = true;
  Object.assign(big3d, { film: null, key: null, live: false, zoomed: 1, playing: true, a: 0.6 }); $("g-play").textContent = "Pause"; $("g-play").disabled = false;
  if (!box.open) box.showModal(); soloPlayer = big3d;
  try { await loadOpen(mine); } catch (w) { $("graphnow").textContent = w.message; } if (O !== mine) return;
  setMode(mine.run && mine.run.status !== "done" && (live || mine.run.first) ? "live" : "replay"); follow(mine);
}
async function loadOpen(mine) {
  const [run, l] = await Promise.all([ask(`/api/run?id=${mine.id}`), ask(`/api/live?id=${mine.id}`)]); if (O !== mine) return; mine.live = l;
  if (!mine.run) { Object.assign(mine, { run, law: S.state.laws.find((x) => x.id === run.law) }); tellOpen(mine); }
  const film = await fetchFilm(mine.id).catch(() => null); if (O !== mine) return;
  const law = S.state.laws.find((l) => l.id === run.law), before = mine.film?.frames.length || 0; Object.assign(mine, { run, law, floor: run.result?.floor_a_node ?? run.goes?.floor_a_node ?? law.floor });
  $("graphbox").style.setProperty("--hue", kindHue(run.result ? run.result.end : run.goes?.looks)); tellOpen(mine);
  if (film?.frames.length) { mine.film = film; big3d.show(mine.id, film, { k: law.k }); if (mine.mode === "live") big3d.goLive(true); if (film.frames.length !== before) drawTimeline(mine); }
}
const STOPPED = { ceiling: "at its sweep limit", frozen: "at rest", completed: "settled, still moving", "on the floor": "at the lowest energy", mean_degree_cap: "too dense", "out of time": "out of time" };
const HELD = { race: "the engine race has the machine to itself", study: "the study has every core" };
const NOT_IN_LINE = { cancelled: "Stopped: it waits no more", paused: "Paused, until it is let go on", failed: "It failed; the Run page says why", done: "It has just ended" };
const clockAt = (left) => { const at = new Date(Date.now() + 1000 * left), today = at.toDateString() === new Date().toDateString(); return at.toLocaleString([], { ...(today ? {} : { weekday: "short", day: "numeric", month: "short" }), hour: "2-digit", minute: "2-digit" }); };
function placeOf(l) {
  if (NOT_IN_LINE[l.status]) return NOT_IN_LINE[l.status];
  if (l.status === "running") return `Running now${l.first ? ", ahead of all others" : ""}`;
  if (l.first) return "Making room for it: another run is being saved";
  const line = l.ahead ? `Waiting behind ${big(l.ahead)} other run${l.ahead === 1 ? "" : "s"}` : "Waiting, next in line", why = l.paused ? "the queue is paused" : HELD[l.held], which = l.turns ? "next" : "first";
  if (why) return `${line}; ${why}`;
  return !l.slot ? line : l.slot.left < 5 ? `${line}. Its ${which} slot comes any moment` : `${line}. Its ${which} slot comes in about ${l.slot.left < 60 ? `${Math.round(l.slot.left)} s` : span(l.slot.left)}, at ${clockAt(l.slot.left)}`;
}
function drawWait(l) {
  const box = $("g-wait"), slot = l.status === "queued" && !l.first ? l.slot : null; box.hidden = !slot; if (!slot) return;
  const share = slot.waited / Math.max(1e-9, slot.waited + slot.left); box.firstElementChild.style.width = `${100 * share}%`; box.setAttribute("aria-valuenow", Math.round(100 * share)); box.dataset.tip = `It has waited ${span(slot.waited)} for this slot, with about ${span(slot.left)} to go`;
}
function tellOpen(mine) {
  const { run, law, live: l } = mine, r = run.result, g = l.goes || run.goes, first = l.first;
  $("graphsaid").textContent = `${hashOf(law)}, N = ${big(run.n)}, seed ${run.seed}: ${r ? `${label(r.end)}${r.made_of?.length === 1 && r.made_of[0].round ? ` ${r.made_of[0].round} \u00d7 ${Math.round(r.made_of[0].long)}` : ""}` : g?.looks && g.looks !== OPEN ? `now ${label(g.looks)}` : OPEN}`;
  drawWait(l);
  $("graphnow").textContent = `${r ? (r.reached ? "At the lowest energy" : r.floor_a_node == null ? "Ended. The lowest energy of this law is not known" : "Stopped above the lowest energy") : placeOf(l)}${!r && atLowest(g) ? ". At the lowest energy right now; it ends as soon as its turn comes" : ""}`;
  $("g-mode").hidden = !!r; $("g-first").hidden = !!r || !D.admin; $("g-first").textContent = first ? "Let it take turns again" : "Run this seed first"; $("g-first").dataset.on = first ? 1 : "";
  const began = [["Began", run.start === "random" ? `random, ${num(run.degree, 2)} links a node` : run.start]];
  const facts = r ? [...began, ["Energy a node", num(r.energy_a_node, 4)], ["Lowest possible", num(r.floor_a_node, 2)], ["Stopped", STOPPED[r.reason] || r.reason], ["Sweeps", big(r.sweeps)], ["Changes made", big(r.changes)], ["Mean degree", num(r.mean_degree, 3)], ["Pieces", r.pieces], ["Curvature", num(r.curvature, 3)],
    ...["d_s", "d_V", "d_B", "d_w"].map((p) => [p, r.probes[p].valid ? num(r.probes[p].value) : refusal(r.probes[p].refusal)]), ...(r.cubes ? [["Cubes", `${r.cubes.cubes} of ${run.n}`]] : []), ["Engine time", span(r.cpu_run)], ["Probe time", span(r.cpu_probes)], ...Object.entries(r.by_engine).filter(([, v]) => v.changes).map(([k, v]) => [k.replace(/-\d+$/, ""), `${big(v.changes)} changes, ${span(v.changing_seconds)}`])]
    : g ? [...began, ["Energy a node", num(g.energy_a_node, 4)], ["Lowest possible", num(g.floor_a_node, 2)], ["Sweeps so far", big(g.sweeps)], ["Changes made", big(g.changes)], ["Mean degree", num(g.mean_degree, 3)], ["Pieces", g.pieces ?? "\u2013"], ["Nodes right so far", g.share == null ? "\u2013" : percent(g.share, 1)], ["Engine time", span(g.cpu)], ["Turns taken", l.turns]] : [];
  const words = r?.sheet?.words && !/no closed/.test(r.end) ? `GSD\u2019s sheet reader: ${r.sheet.words}` : (g?.words || run.words) ? `The lab\u2019s reader: ${g?.words || run.words}` : "";
  const fore = !r && g?.looks && S.forecast?.key === cellKey() && run.law === S.law && run.n === S.n ? becameOf(g.looks) : "";
  $("graphfacts").innerHTML = facts.map(([a, b]) => `<div><span>${esc(a)}</span><b>${esc(b)}</b></div>`).join("") + (r?.made_of ? `<p>Made of ${esc(wholeOf(r.made_of))}.</p>` : "") + (words ? `<p>${esc(words)}</p>` : "") + (fore ? `<p>${esc(fore)}</p>` : "");
}
/* how it goes, for as long as it is open: several times a second where it is watched live */
async function follow(mine) {
  let round = 0;
  while (O === mine && $("graphbox").open) {
    const live = mine.mode === "live" && mine.run?.status !== "done";
    try {
      if (mine.run && mine.run.status !== "done") {
        const l = await ask(`/api/live?id=${mine.id}`); if (O !== mine) return;
        if (l.status === "done") { await loadOpen(mine); if (O !== mine) return; setMode("replay", mine.mode === "live"); S.seen = ""; look(); continue; }
        mine.live = l; mine.run.status = l.status; mine.run.first = l.first ? 1 : 0; if (l.goes) mine.run.goes = l.goes; tellOpen(mine);
        if (live && l.now) big3d.now(l.now.links, l.now.sweeps, l.goes?.looks === OPEN ? "" : l.goes?.looks, l.goes?.share);
      }
      if (live && ++round % 9 === 0) await loadOpen(mine);
    } catch { /* the next round asks again */ }
    await new Promise((go) => setTimeout(go, live ? 330 : mine.run?.status === "done" ? 4000 : 1500));
  }
}
/* landed: it was watched live and has ended, so its last graph stays and relaxes before the film begins */
function setMode(mode, landed = false) { if (!O) return; O.mode = mode; for (const b of $("g-mode").children) b.setAttribute("aria-pressed", b.dataset.mode === mode); if (big3d.film) { if (landed) big3d.land(); else big3d.goLive(mode === "live"); } $("g-play").disabled = mode === "live"; }

function drawTimeline(mine) {
  const svg = $("timeline"), W = Math.max(300, svg.clientWidth), H = 88, B = 30, fr = mine.film.frames, last = fr.length - 1, x = (i) => 8 + (W - 16) * i / Math.max(1, last), above = fr.map((f) => f.e - (mine.floor ?? 0)), n = mine.run.n, known = mine.floor != null, high = Math.max(...above), low = Math.min(...above), y = (v) => H - B - (known ? heightOf(v, n, high, H - B - 6) : (H - B - 6) * (v - low) / Math.max(1e-9, high - low));
  let bands = ""; for (let i = 0, from = 0; i <= last; i++) if (i === last || fr[i + 1].name !== fr[from].name) { bands += `<rect x="${x(from)}" y="${H - B + 3}" width="${Math.max(1, x(Math.min(last, i + 1)) - x(from) + 0.4)}" height="8" style="fill:${kindHue(fr[from].name)}" data-tip="From ${short(fr[from].s)} sweeps: ${esc(fr[from].name ? label(fr[from].name) : OPEN)}"/>`; from = i + 1; }
  let marks = "", before = -99; for (let p = 0; p < 16; p++) { const i = fr.findIndex((f) => f.s >= 10 ** p); if (i < 0) break; if (x(i) - before > 46 && x(i) < W - 30) { before = x(i); marks += `<text x="${x(i)}" y="${H - 3}" text-anchor="middle">${p < 3 ? 10 ** p : short(10 ** p)}</text>`; } }
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = `${known ? decadesOf(n, high).map((v) => `<path class="ax" d="M8 ${y(v)}H${W - 8}"/>`).join("") : ""}<path class="floor" d="M8 ${H - B}H${W - 8}"/>${last ? `<path class="way on" style="stroke:var(--soft)" d="M${above.map((v, i) => `${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("L")}"/>` : ""}${bands}${marks}<g id="playhead"><path d="M0 2V${H - B + 12}"/><circle r="5.5" cy="${H - B + 7}"/></g>`;
  mine.x = x; mine.wide = W;
}
function tickOpen(q) {
  if (!O?.film || !O.x) return; const live = O.mode === "live", last = O.film.frames.length - 1, i = live ? last : Math.max(0, Math.min(last, q.at)), part = live || q.at >= last || q.length < 2 ? 0 : Math.max(0, Math.min(1, q.time / q.lasts * (q.length - 1) - i));
  $("playhead")?.setAttribute("transform", `translate(${O.x(i + part)} 0)`);
  const now = performance.now(); if (now - readAt < 90 || !q.told) return; readAt = now; const f = q.told, e = f.e ?? O.run?.goes?.energy_a_node;
  $("g-reads").innerHTML = `<b>${f.s < 10 ? num(f.s, 1) : big(f.s)} sweeps</b><span>${O.floor != null && e != null ? `${num(Math.max(0, e - O.floor), 3)} a node above the lowest` : ""}</span><span style="--hue:${kindHue(f.name)}"><i></i>${f.name ? `${esc(label(f.name))}, ${percent(f.share, 1)} right` : OPEN}</span>`;
}
$("graphclose").onclick = () => $("graphbox").close();
$("graphbox").addEventListener("close", () => { O = null; soloPlayer = null; big3d.film = null; if (S.summary && view() === "compare") drawCell(); });
$("graphbox").addEventListener("click", (e) => { if (e.target === $("graphbox")) $("graphbox").close(); });
const setPlaying = (on) => { big3d.playing = on; $("g-play").textContent = on ? "Pause" : "Play"; };
$("g-play").onclick = () => setPlaying(!big3d.playing);
$("g-speed").onchange = (e) => { big3d.speed = +e.target.value; };
$("g-spin").onchange = (e) => { big3d.spin = e.target.checked; };
$("g-faces").onchange = (e) => { big3d.faces = e.target.checked; big3d.changed = true; };
$("g-mode").onclick = (e) => { if (e.target.dataset.mode) setMode(e.target.dataset.mode); };
$("g-first").onclick = async (e) => { const on = !e.target.dataset.on; e.target.disabled = true; try { const mine = O; await ask("/api/first", { id: mine.id, on }); const l = await ask(`/api/live?id=${mine.id}`); if (O !== mine) return; mine.live = l; mine.run.first = on ? 1 : 0; if (on) setMode("live"); tellOpen(mine); look(); } catch (w) { $("graphnow").textContent = w.message; } finally { e.target.disabled = false; } };
{ /* the film's line is its slider */
  const t = $("timeline"); let held = false;
  const to = (e) => { if (!O?.film || !O.x) return; const r = t.getBoundingClientRect(); if (O.mode === "live") setMode("replay"); setPlaying(false); big3d.seek(((e.clientX - r.left) / r.width * O.wide - 8) / (O.wide - 16)); };
  t.addEventListener("pointerdown", (e) => { held = true; t.setPointerCapture(e.pointerId); to(e); }); t.addEventListener("pointermove", (e) => { if (held) to(e); }); for (const kind of ["pointerup", "pointercancel"]) t.addEventListener(kind, () => { held = false; });
}
document.addEventListener("keydown", (e) => { if ($("graphbox").open && e.key === " " && !/BUTTON|INPUT|SELECT/.test(e.target.tagName)) { e.preventDefault(); $("g-play").click(); } });
