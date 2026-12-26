"use strict";
/* the dial */
const heatOf = (l) => (l.card.spec.dynamics.zero_temperature ? "frozen: no temperature" : l.betas ? `beta ${Object.values(l.betas).join(", ")} at N = ${Object.keys(l.betas).map(big).join(", ")}` : `beta ${l.beta}`);
const tooWarm = (l, n) => l.melts?.[n] > (l.betas?.[n] ?? l.beta);
const ANGLES = { d3: -60, d4n: -20, d5: 20, d6: 60 };
function drawDial() {
  const laws = S.state.laws.filter((l) => l.id in ANGLES), ring = $("dialring"), at = (deg, r) => [200 + r * Math.sin(deg * Math.PI / 180), 200 - r * Math.cos(deg * Math.PI / 180)];
  if (!ring.childElementCount) {
    let out = `<circle cx="200" cy="200" r="144" fill="var(--panel)" stroke="var(--line)" stroke-width="1.5"/>`;
    for (let d = -120; d <= 120; d += 5) { const [a, b] = at(d, 150), [c, e] = at(d, Math.abs(d) <= 60 && (d + 60) % 40 === 0 ? 166 : 156); out += `<path d="M${a} ${b}L${c} ${e}" stroke="var(--${(d + 60) % 40 === 0 && Math.abs(d) <= 60 ? "ink" : "rest"})" stroke-width="${(d + 60) % 40 === 0 && Math.abs(d) <= 60 ? 2.5 : 1}"/>`; }
    out += `<g class="needle" id="needle" style="transform-origin:200px 200px"><path d="M200 40L192 58H208Z" fill="var(--ink)" transform="rotate(180 200 49)"/><circle cx="200" cy="200" r="144" fill="none" stroke-width="7" stroke-dasharray="150 755" stroke-dashoffset="301" id="needlearc"/></g>`;
    for (const l of laws) { const [x, y] = at(ANGLES[l.id], 186); out += `<g class="detent" data-law="${l.id}" role="radio" tabindex="0" aria-label="${esc(l.name)}, ${esc(l.aims)}"><circle cx="${x}" cy="${y}" r="21" fill="transparent"/><text x="${x}" y="${y + 10}" text-anchor="middle">${l.k}</text></g>`; }
    ring.innerHTML = out;
    ring.addEventListener("click", (e) => { const d = e.target.closest(".detent"); if (d) choose(d.dataset.law, S.n); });
    ring.addEventListener("keydown", (e) => { const ids = Object.keys(ANGLES), i = ids.indexOf(S.law), to = { ArrowRight: i + 1, ArrowUp: i + 1, ArrowLeft: i - 1, ArrowDown: i - 1 }[e.key]; if (to !== undefined && ids[to]) { e.preventDefault(); choose(ids[to], S.n); ring.querySelector(`[data-law=${ids[to]}]`).focus(); } else if (e.key === "Enter" || e.key === " ") { const d = e.target.closest(".detent"); if (d) { e.preventDefault(); choose(d.dataset.law, S.n); } } });
  }
  for (const d of ring.querySelectorAll(".detent")) { d.classList.toggle("on", d.dataset.law === S.law); d.setAttribute("aria-checked", d.dataset.law === S.law); }
  const law = S.state.laws.find((l) => l.id === S.law), needle = $("needle");
  needle.style.opacity = S.law in ANGLES ? 1 : 0; if (S.law in ANGLES) needle.style.transform = `rotate(${ANGLES[S.law]}deg)`;
  $("needlearc").setAttribute("stroke", hue(S.law));
  if (S.carded !== law.card.law + law.name) { S.carded = law.card.law + law.name; $("lawcard").innerHTML = cardOf(law); }
  tellCards();
  $("lawsaid").innerHTML = `<div class="name">${esc(law.name)}: ${esc(law.aims)}</div><p>${esc(law.about)}${law.squares_a_link == null ? "" : ` A link likes ${law.squares_a_link} squares best.`} GSD law <b>${esc(law.fingerprint)}</b>.</p>`;
}

/* the table of laws by sizes */
const MEASURES = {
  floor: ["Reached the floor", (c) => [`${c.reached}`, `of ${c.asked} seeds`]],
  above: ["Energy above it", (c) => [num(c.above_middle, 3), "a node, the median"]],
  curvature: ["Curvature", (c) => [c.curvature ? num(c.curvature.middle, 3) : "\u2013", c.curvature ? `${num(c.curvature.low)} to ${num(c.curvature.high)}` : ""]],
  d_s: ["Dimension d_s", (c) => c.probes.d_s.read ? [num(c.probes.d_s.middle), `read on ${c.probes.d_s.read} of ${c.runs}`] : ["none", refusal(c.probes.d_s.refused[0]?.[0])]],
  cpu: ["Processor time", (c) => [span(c.cpu_middle), c.cpu_floor_middle != null ? `the median; ${span(c.cpu_floor_middle)} to the floor` : `the median so far`]],
};
const cellOf = (law, n) => S.summary?.cells.find((c) => c.law === law && c.n === n);
function drawMatrix() {
  $("measures").innerHTML = Object.entries(MEASURES).map(([id, [name]]) => `<button type="button" data-measure="${id}" aria-pressed="${id === S.measure}">${name}</button>`).join("");
  const sizes = [...new Set([...S.state.rungs, ...S.summary.cells.map((c) => c.n)])].sort((a, b) => a - b);
  let out = `<table class="matrix"><thead><tr><th>Law</th>${sizes.map((n) => `<th>N = ${big(n)}</th>`).join("")}</tr></thead><tbody>`;
  for (const law of S.state.laws) {
    out += `<tr style="--hue:${hue(law.id)}"><th scope="row" data-law="${law.id}"><b>${esc(law.name)}</b><span>${esc(law.aims)}</span></th>`;
    for (const n of sizes) {
      const c = cellOf(law.id, n);
      if (!c || !c.runs && !c.going) { out += c?.asked ? `<td data-n="${big(n)}"><button type="button" data-law="${law.id}" data-n="${n}" aria-pressed="${law.id === S.law && n === S.n}"><span class="sub">${big(c.asked)} waiting</span>${tooWarm(law, n) ? `<span class="sub warm">too warm: melts below beta ${law.melts[n]}</span>` : ""}</button></td>` : `<td class="none" data-n="${big(n)}">${tooWarm(law, n) ? `no runs: a sheet of this size melts at beta ${law.betas?.[n] ?? law.beta}` : "no runs"}</td>`; continue; }
      const [value, beside] = MEASURES[S.measure][1](c), shapes = c.ends.filter(([e]) => e !== "still going"), others = shapes.slice(2).reduce((sum, [, k]) => sum + k, 0),
        top = [...shapes.slice(0, 2).map(([e, k]) => `${esc(label(e))} ${k}`), others ? `other ${others}` : "", c.going ? `still going ${c.going}` : ""].filter(Boolean).join(", ");
      out += `<td data-n="${big(n)}"><button type="button" data-law="${law.id}" data-n="${n}" aria-pressed="${law.id === S.law && n === S.n}"><span class="big">${value} <small>${esc(beside)}</small></span><span class="sub">${top}</span>${tooWarm(law, n) ? `<span class="sub warm">too warm: melts below beta ${law.melts[n]}</span>` : ""}<span class="ends" data-tip="${esc(c.ends.map(([e, k]) => `${label(e)}: ${k}`).join("; "))}">${c.ends.map(([e, k]) => `<i class="${e === "still going" ? "onway" : ""}" style="flex:${k};--hue:${kindHue(e)}"></i>`).join("")}</span></button></td>`;
    }
    out += "</tr>";
  }
  $("matrix").innerHTML = out + "</tbody></table>";
  const total = S.summary.cells.reduce((a, c) => a + c.runs, 0), going = S.summary.cells.reduce((a, c) => a + c.going, 0), cpu = S.summary.cells.reduce((a, c) => a + c.cpu_total, 0);
  $("matrixfoot").innerHTML = total + going ? `${big(total)} seeds ended${going ? `, ${big(going)} still going` : ""}, ${span(cpu)} of processor time. The floor is the lowest energy any graph can have under its law. Each bar shows the types of shape that ended there; the striped part is still on its way. <a href="/api/export.csv" style="color:inherit">Save every run as CSV</a>` : `No finished runs for this engine and start yet. <a href="#run" style="color:inherit">Start some</a>.`;
}

/* the run page */
function fillForm() {
  const st = S.state, usable = st.engines.filter((e) => !e.part_only), chosen = new Set([...document.querySelectorAll("#a-laws input:checked")].map((i) => i.value)), first = !S.form, ids = st.laws.map((l) => l.id).join();
  if (S.formLaws !== ids) {
    S.formLaws = ids;
    $("a-laws").innerHTML = st.laws.map((l) => `<label style="--hue:${hue(l.id)}"><input type="checkbox" value="${l.id}" ${first ? (l.own ? "" : "checked") : chosen.has(l.id) || l.own ? "checked" : ""}><b>${esc(l.name)}${l.control ? ", the control" : ""}</b><span>${esc(l.formula)}, ${esc(heatOf(l))}</span>${l.own ? `<button type="button" class="drop" data-drop="${l.id}" title="Remove this law and its runs">Remove</button>` : ""}</label>`).join("");
  }
  if (!first) return; S.form = true;
  $("a-sizes").innerHTML = st.rungs.map((n) => `<label><input type="checkbox" value="${n}" checked>N = ${big(n)}</label>`).join("");
  $("a-limits").innerHTML = st.rungs.map((n) => `<label>N = ${big(n)}</label><span><input type="text" inputmode="numeric" data-limit="${n}" placeholder="none" aria-label="Most sweeps at N = ${n}"> sweeps</span>`).join("");
  $("a-start").innerHTML = $("f-start").innerHTML = st.starts.map((s) => `<option>${s}</option>`).join("");
  $("a-engine").innerHTML = usable.map((e) => `<option value="${e.id}" ${e.available ? "" : "disabled"}>${esc(e.label)}${e.available ? "" : " (not here)"}</option>`).join("");
  $("f-engine").innerHTML = usable.map((e) => `<option value="${e.id}">${esc(e.label)}</option>`).join("");
  $("f-engine").value = S.engine; $("f-start").value = S.start;
  $("workers").value = st.workers.wanted; countRuns();
}
const whole = (t) => { const s = String(t).trim().replace(/[, _]/g, ""), v = Number(s); return s === "" || !Number.isFinite(v) ? NaN : Math.round(v); };
function asked() {
  const sizes = [...document.querySelectorAll("#a-sizes input[type=checkbox]:checked")].map((i) => +i.value), sweeps = {};
  for (const n of sizes) { sweeps[n] = whole(document.querySelector(`[data-limit="${n}"]`).value || "0"); if (!(sweeps[n] >= 0)) throw new Error(`The sweep limit at N = ${big(n)} is not a number`); }
  return { laws: [...document.querySelectorAll("#a-laws input:checked")].map((i) => i.value), sizes, sweeps, first_seed: +$("a-first").value, seeds: +$("a-seeds").value, start: $("a-start").value, engine: $("a-engine").value, until: $("a-until").value, seconds: +$("a-seconds").value || 0 };
}
function countRuns() { try { const a = asked(), k = a.laws.length * a.sizes.length * a.seeds; $("a-go").textContent = `Start ${big(k)} run${k === 1 ? "" : "s"}`; $("a-go").disabled = !k; } catch { $("a-go").textContent = "Start"; } $("a-enginesaid").textContent = S.state.engines.find((e) => e.id === $("a-engine").value)?.about || ""; }
$("ask").addEventListener("input", (e) => { if (e.target.closest("#own")) { const v = (n) => $("ask").elements[n].value, b = +v("square"), c = +v("overlap"); let best = 0, low = Infinity; for (let s = 0; s < 33; s++) { const h = -b * s / 4 + c * s * (s - 1) / 2; if (h < low - 1e-9) { low = h; best = s; } } $("ownsaid").textContent = c > 0 ? `A link likes ${best} squares best here. For k squares, set the square weight to 4k \u2212 2 times the overlap weight.` : "Without an overlap weight, squares pile up without end."; } countRuns(); });
$("ask").addEventListener("submit", async (e) => {
  e.preventDefault(); const said = $("a-said"); said.className = "said"; $("a-go").disabled = true;
  try { const f = await ask("/api/start", asked()); said.textContent = f.asked ? `${big(f.asked)} runs asked for${f.there_already ? `; ${big(f.there_already)} were there already` : ""}.` : "All of these are there already. Choose other seeds or limits."; await look(); }
  catch (w) { said.className = "said wrong"; said.textContent = w.message; } finally { countRuns(); }
});
$("ownadd").onclick = async () => { const v = Object.fromEntries(["k", "anchor", "square", "overlap", "beta", "swap"].map((n) => [n, +$("ask").elements[n].value])), said = $("a-said"); said.className = "said"; try { const l = await ask("/api/law", v); said.textContent = `Added ${l.name}.`; await look(); countRuns(); } catch (w) { said.className = "said wrong"; said.textContent = w.message; } };
$("a-laws").addEventListener("click", async (e) => { const id = e.target.dataset.drop; if (!id) return; e.preventDefault(); try { await ask("/api/law/drop", { id }); if (S.law === id) S.law = "d4n"; S.seen = ""; await look(); countRuns(); } catch (w) { $("a-said").className = "said wrong"; $("a-said").textContent = w.message; } });
$("workers").addEventListener("change", (e) => ask("/api/workers", { count: +e.target.value }).then(look));
function spark(goes, floor) {
  if (!goes?.curve?.length || floor == null) return ""; const c = goes.curve, W = 300, H = 46, far = Math.log10(Math.max(10, c.at(-1)[0])), top = Math.max(0.05, ...c.filter((p) => p[0] > 20 || c.length < 6).map((p) => p[1] - floor));
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"><path class="floor" vector-effect="non-scaling-stroke" d="M0 ${H - 2}H${W}"/><path class="way" vector-effect="non-scaling-stroke" style="opacity:1;stroke-width:2" d="M${c.map((p) => `${(W * Math.log10(Math.max(1, p[0])) / far).toFixed(1)} ${Math.max(2, H - 2 - (H - 6) * (p[1] - floor) / top).toFixed(1)}`).join("L")}"/></svg>`;
}
function slotBar(r) {
  if (r.slot == null) return `<div class="slot kept" data-tip="Put first: it keeps its slot until it ends"><i></i></div>`;
  const said = r.stopping ? "It is being saved, and leaves its slot" : `${span(r.elapsed)} of its slot of ${span(r.slot)}`;
  return `<div class="slot" role="progressbar" aria-label="Its slot" aria-valuemin="0" aria-valuemax="${r.slot}" aria-valuenow="${Math.min(r.slot, Math.floor(r.elapsed))}" data-tip="${said}"><i style="animation-duration:${r.slot}s;animation-delay:-${r.elapsed}s"></i></div>`;
}
function drawRun() {
  const st = S.state;
  $("running").innerHTML = st.running.length ? st.running.map((r) => { const l = st.laws.find((x) => x.id === r.law), g = r.goes; return `<div class="going ${r.stopping ? "leaving" : ""}" style="--hue:${hue(r.law)}"><p><b><button type="button" class="link" data-open="${r.id}">${esc(l.name)}</button></b>, N = ${big(r.n)}<small>seed ${r.seed}${r.first ? ", first in line" : ""}${r.turns ? `, turn ${r.turns + 1}` : ""}${r.start === "empty" ? "" : `, from ${r.start}`}${r.engine === "auto" ? "" : `, ${r.engine}`}</small></p><div>${spark(g, l.floor)}</div><p>${g ? `${short(g.sweeps)} sweeps` : "starting"}<small>${r.stopping ? "leaving its slot" : `${span(r.elapsed)}${g ? `, ${num(g.energy_a_node, 3)} a node` : ""}`}</small></p>${slotBar(r)}</div>`; }).join("") : `<p class="empty">${st.race ? "The engine race has the machine to itself. Runs go on when it ends." : st.paused ? `${big(st.counts.queued || 0)} runs wait. Press Go on: those already begun go on from the move they were saved at.` : "Nothing runs. Ask for some on the left."}</p>`;
  $("batches").innerHTML = st.batches.length ? st.batches.map((b) => { const a = b.asked, open = b.queued + b.running; return `<div class="batch"><p><b>${a.laws.map((id) => esc(st.laws.find((l) => l.id === id)?.name || id)).join(", ")}</b> at N = ${a.sizes.map(big).join(", ")}</p><small>seeds ${big(a.first_seed)} to ${big(a.first_seed + a.seeds - 1)}, from ${a.start}, ${esc(st.engines.find((e) => e.id === a.engine)?.label || a.engine)}${a.until === "gsd" ? ", to GSD\u2019s own end" : ""}${Object.values(a.sweeps).some(Boolean) ? ", with sweep limits" : ""}. ${big(b.done)} of ${big(b.runs)} done${b.failed ? `, ${b.failed} failed` : ""}${b.cancelled ? `, ${b.cancelled} let go` : ""}</small><div class="acts">${open ? `<button type="button" data-stop="${b.id}">Stop</button>` : `<button type="button" data-delete="${b.id}">Delete</button>`}</div><div class="bar"><i style="flex:${b.done}"></i><i class="r" style="flex:${b.running}"></i><i class="f" style="flex:${b.failed}"></i><span style="flex:${b.queued + b.cancelled}"></span></div></div>`; }).join("") : `<p class="empty">Nothing asked for yet.</p>`;
  if (document.activeElement !== $("workers")) $("workers").value = st.workers.wanted;
}
$("batches").addEventListener("click", async (e) => { const { stop, delete: gone } = e.target.dataset; if (stop) await ask("/api/stop", { what: "batch", id: +stop }); else if (gone) { if (e.target.dataset.sure) { await ask("/api/delete", { batch: +gone }); S.seen = ""; } else { e.target.dataset.sure = 1; e.target.textContent = "Delete its runs?"; return; } } else return; look(); });
async function drawFailed() { const k = S.state.counts.failed || 0; if (!k) { $("failed").innerHTML = ""; return; } const f = await ask("/api/failed"); $("failed").innerHTML = `<h2>Failed</h2>${f.runs.slice(0, 8).map((r) => `<details class="batch"><summary>${esc(r.law)}, N = ${big(r.n)}, seed ${r.seed}: ${esc((r.error || "").split("\n")[0])}</summary><pre style="white-space:pre-wrap;font-size:.8rem">${esc(r.error)}</pre></details>`).join("")}`; }

/* the engine page */
const RACERS = { auto: ["var(--ink)", "", 3], sampler: ["var(--k1)", "", 2], sheet_moves: ["var(--k2)", "", 2], babe_moves: ["var(--k3)", "", 2], quiet_moves: ["var(--k4)", "5 4", 2], vector: ["var(--rest)", "", 1.5], base_asm: ["var(--rest)", "", 1.5], c: ["var(--rest)", "", 1.5], rust: ["var(--rest)", "", 1.5], python: ["var(--rest)", "2 3", 1.5] };
const FROM = { empty: "the empty graph", random: "a random graph" };
function raceAsked() {
  const on = (name) => [...document.querySelectorAll(`[name=${name}]:checked`)].map((i) => i.value);
  return { laws: on("rl"), sizes: on("rn").map(Number), starts: on("rs"), seconds: +$("r-seconds").value, seeds: +$("r-seeds").value };
}
async function raceLength() {
  const q = raceAsked(), said = $("racelong"); $("racego").disabled = !S.state.race && !(q.laws.length && q.sizes.length && q.starts.length);
  if ($("racego").disabled) { said.textContent = "Choose at least one law, one size and one start."; return; }
  try { const r = await ask(`/api/race/length?laws=${q.laws}&sizes=${q.sizes}&starts=${q.starts}&seconds=${q.seconds}&seeds=${q.seeds}`); said.textContent = `Takes at most ${span(r.seconds)} on ${r.cores} core${r.cores > 1 ? "s" : ""}; your runs wait meanwhile.`; } catch (w) { said.textContent = w.message; }
}
function drawRaceForm() {
  if ($("raceask").childElementCount) return;
  const box = (name, value, text, on) => `<label><input type="checkbox" name="${name}" value="${value}" ${on ? "checked" : ""}>${esc(text)}</label>`, pick = (id, all, on, word) => `<select id="${id}">${all.map((v) => `<option value="${v}" ${v === on ? "selected" : ""}>${word(v)}</option>`).join("")}</select>`;
  $("raceask").innerHTML = `<div>${S.state.laws.map((l) => box("rl", l.id, l.name, l.control)).join("")}</div><div>${S.state.rungs.map((n) => box("rn", n, `N = ${big(n)}`, true)).join("")}</div><div>${Object.entries(FROM).map(([id, said]) => box("rs", id, `from ${said}`, true)).join("")}</div><div><label>Time each ${pick("r-seconds", [10, 30, 120, 600], 30, (v) => (v < 60 ? `${v} s` : `${v / 60} min`))}</label><label>Seeds ${pick("r-seeds", [1, 3, 5, 10], 3, String)}</label><button type="button" id="racego">Race the engines</button><span class="hint" id="racelong"></span></div>`;
  $("raceask").onchange = raceLength; raceLength();
  $("racego").onclick = async () => { const said = $("racesaid"); said.className = "said"; try { if (S.state.race) await ask("/api/race/stop", {}); else await ask("/api/race", raceAsked()); await look(); } catch (w) { said.className = "said wrong"; said.textContent = w.message; } };
}
const average = (all) => all.reduce((a, b) => a + b, 0) / all.length;
/* what one engine came to from one start: the time it takes to the lowest energy is all its time over the times it got there, so that a seed that did not counts too */
function raceSum(rows) {
  const ran = rows.filter((r) => !r.error); if (!ran.length) return rows.length ? { error: rows[0].error } : null;
  const there = ran.filter((r) => r.reached != null), spent = (r) => r.reached ?? r.curve.at(-1)[0], whole = ran.reduce((a, r) => a + spent(r), 0);
  return { seeds: ran.length, there: there.length, typical: there.length ? whole / there.length : null, above: average(ran.map((r) => r.energy - (r.lowest ?? 0))), sweeps: ran.reduce((a, r) => a + r.sweeps, 0) / whole, limit: ran[0].seconds, times: there.map((r) => r.reached).sort((a, b) => a - b) };
}
const raceFirst = (sums) => Object.entries(sums).filter(([, q]) => q && !q.error).sort(([, a], [, b]) => (b.there === b.seeds) - (a.there === a.seeds) || (b.there > 0) - (a.there > 0) || (a.there ? a.typical - b.typical : a.above - b.above));
async function drawRace() {
  drawRaceForm(); const st = S.state, said = $("racesaid"), go = st.race ? "Stop the race" : "Race the engines";
  if ($("racego").textContent !== go) { $("racego").textContent = go; raceLength(); }
  S.race = await ask(`/api/race?law=${S.raceLaw}`); const has = st.laws.filter((l) => S.race.laws?.includes(l.id));
  if (has.length && !has.some((l) => l.id === S.raceLaw)) { S.raceLaw = has[0].id; S.race = await ask(`/api/race?law=${S.raceLaw}`); }
  if (st.race) { said.className = "said"; said.textContent = st.race.waiting ? "Saving the runs under way, so the race has the machine to itself." : `Racing for ${span(st.race.elapsed)}, at most ${span(st.race.at_most)}: ${big(st.race.rows)} races run so far.`; } else if (!said.classList.contains("wrong")) said.textContent = S.race.made ? !S.race.rows.length && S.race.error ? `The race ended before anything was timed: ${S.race.error}.` : `Last raced on ${S.race.processor}, ${new Date(S.race.made * 1000).toLocaleString()}.${S.race.error ? ` It ended early: ${S.race.error}.` : ""}` : "Not raced yet on this machine.";
  $("racelaws").innerHTML = has.map((l) => `<button type="button" data-racelaw="${l.id}" aria-pressed="${l.id === S.raceLaw}">${esc(l.name)}</button>`).join("");
  const mine = S.race.rows.filter((r) => r.engine in RACERS), label = (id) => st.engines.find((e) => e.id === id)?.label || id, sizes = [...new Set(mine.map((r) => r.n))].sort((a, b) => a - b), names = Object.keys(RACERS).filter((e) => mine.some((r) => r.engine === e));
  const mark = ([ink, dash, wide]) => `<svg viewBox="0 0 22 8"><path d="M0 4H22" stroke="${ink}" stroke-width="${wide}" stroke-dasharray="${dash}"/></svg>`;
  $("racechart").innerHTML = mine.length ? `<p class="legend racers">${names.map((e) => `<span>${mark(RACERS[e])} ${esc(label(e))}</span>`).join("")}</p>` + sizes.map((n) => raceSize(mine.filter((r) => r.n === n), n, names, label)).join("") : "";
  const ofKind = (kind) => st.engines.filter((e) => e.kind === kind), here = (e) => (e.available ? "yes" : `<span style="color:var(--bad)">no: ${esc(e.why)}</span>`);
  $("enginelist").innerHTML = `<div class="scroll"><table class="plain enginetable"><thead><tr><th>Engine</th><th>Written in</th><th>Best for</th><th>Weak at</th><th>To N =</th><th>Runs here</th></tr></thead>
    <tbody><tr class="kind"><th colspan="6">What a run can be made with</th></tr>${ofKind("mix").map((e) => `<tr><td><b>${esc(e.label)}</b>${e.id === "auto" ? "<small>every run, unless you choose another</small>" : ""}</td><td colspan="4">${esc(e.about)}</td><td>${here(e)}</td></tr>`).join("")}</tbody>
    ${[["no refused move", "Engines that skip the refused moves"], ["every try", "Engines that make every move, the refused ones too; a run can also be made with one of these alone"]].map(([kind, said]) => `<tbody><tr class="kind"><th colspan="6">${said}</th></tr>${ofKind(kind).map((e) => `<tr><td><b>${esc(e.label)}</b></td><td>${esc(e.written)}</td><td>${esc(e.best)}</td><td>${esc(e.weak)}</td><td>${e.to ? big(e.to) : "any"}</td><td>${here(e)}</td></tr>`).join("")}</tbody>`).join("")}</table></div>`;
}
function raceSize(rows, n, names, label) {
  const starts = Object.keys(FROM).filter((s) => rows.some((r) => r.start === s)), sums = Object.fromEntries(starts.map((s) => [s, Object.fromEntries(names.map((e) => [e, raceSum(rows.filter((r) => r.start === s && r.engine === e))]))]));
  const known = rows.some((r) => r.lowest != null), ranks = Object.fromEntries(starts.map((s) => [s, raceFirst(sums[s])])), limit = Math.max(...rows.map((r) => r.seconds || 0));
  const first = starts.map((s) => { const [e, q] = ranks[s][0] || []; return !q ? "" : q.there ? `From ${FROM[s]} <b>${esc(label(e))}</b> is first at the lowest energy, after ${span(q.typical)} a seed.` : `From ${FROM[s]} none is at the lowest energy in ${span(limit)}; <b>${esc(label(e))}</b> comes closest, ${num(q.above, 3)} a node above it.`; }).join(" ");
  const cell = (q) => (!q ? "<td></td>" : q.error ? `<td class="far" data-tip="${esc(q.error)}">failed</td>` : q.there ? `<td data-tip="${q.times.map((t) => span(t)).join(", ")}"><b>${span(q.typical)}</b>${q.there < q.seeds ? ` <small>${q.there} of ${q.seeds} seeds got there</small>` : ""}</td>` : `<td class="far">not in ${span(q.limit)}: ${num(q.above, q.above < 1 ? 3 : 1)} above</td>`);
  const order = [...names].filter((e) => starts.some((s) => sums[s][e])).sort((a, b) => average(starts.map((s) => { const at = ranks[s].findIndex(([e]) => e === a); return at < 0 ? 99 : at; })) - average(starts.map((s) => { const at = ranks[s].findIndex(([e]) => e === b); return at < 0 ? 99 : at; })));
  const pace = (e) => { const all = starts.map((s) => sums[s][e]).filter((q) => q && !q.error); return all.length ? `${short(average(all.map((q) => q.sweeps)))}` : ""; };
  const kinds = [["quiet_moves", "sheet_moves", "babe_moves"], ["vector", "base_asm", "c", "rust", "python"]].map((kind) => { const seen = {}; for (const r of rows) if (kind.includes(r.engine) && r.first) (seen[r.start + r.seed] ??= new Set()).add(r.first); return Object.values(seen); }).flat(), apart = kinds.filter((k) => k.size > 1).length;
  return `<section class="racesize"><h3>N = ${big(n)}</h3><p class="fast">${known ? first : "GSD knows no lowest energy for this law, so the energies are as they are."}</p><div class="panels">${starts.map((s) => raceChart(rows.filter((r) => r.start === s), names, label, FROM[s], limit)).join("")}</div>
    <div class="scroll"><table class="plain"><thead><tr><th>Engine</th>${starts.map((s) => `<th>At the lowest from ${FROM[s]} after</th>`).join("")}<th>Sweeps a second</th></tr></thead><tbody>${order.map((e) => `<tr><td>${esc(label(e))}</td>${starts.map((s) => cell(sums[s][e])).join("")}<td>${pace(e)}</td></tr>`).join("")}</tbody></table></div>${apart ? `<p style="color:var(--bad)">${apart} times engines that should make the same run did not.</p>` : ""}</section>`;
}
function raceChart(rows, names, label, from, limit) {
  const W = 640, H = 250, L = 52, R = 14, T = 10, base = H - 40, t0 = -3, t1 = Math.log10(limit || 30), low = -3, high = 2, zero = base, x = (s) => L + (W - L - R) * (Math.log10(Math.max(s, 0.001)) - t0) / (t1 - t0), y = (v) => (v <= 0 ? zero : T + (base - 16 - T) * (high - Math.min(high, Math.max(low, Math.log10(v)))) / (high - low));
  let out = `<path class="ax" d="M${L} ${zero}H${W - R}" style="stroke:var(--soft)"/><text x="${L - 6}" y="${zero + 4}" text-anchor="end">lowest</text>`;
  for (let p = -3; p <= Math.floor(t1); p++) out += `<path class="ax" d="M${x(10 ** p)} ${T}V${base}"/><text x="${x(10 ** p)}" y="${base + 16}" text-anchor="middle">${p < 0 ? 10 ** p : big(10 ** p)} s</text>`;
  for (let p = -2; p <= 2; p++) out += `<text x="${L - 6}" y="${y(10 ** p) + 4}" text-anchor="end">${10 ** p}</text>`;
  for (const e of [...names].reverse()) {
    const own = rows.filter((r) => r.engine === e && !r.error); if (!own.length) continue;
    const above = (r, t) => { let v = r.curve[0]?.[1] ?? r.energy; for (const [at, energy] of r.curve) if (at <= t * 1.0001) v = energy; else break; return v - (r.lowest ?? 0); }, times = [...new Set(own.flatMap((r) => r.curve.map(([at]) => at)))].sort((a, b) => a - b), path = times.map((t) => [t, average(own.map((r) => { const v = above(r, t); return v < 1e-6 ? 0 : v; }))]), [ink, dash, wide] = RACERS[e];
    const d = path.map(([t, v], i) => `${i ? "L" : "M"}${x(t).toFixed(1)} ${y(v).toFixed(1)}`).join(""), end = path.at(-1), all = own.every((r) => r.reached != null), tip = `${label(e)} from ${from}: ${all ? `every seed at the lowest energy after ${span(end[0])}` : `${num(end[1], 3)} a node above the lowest after ${span(end[0])}, the mean of ${own.length} seed${own.length > 1 ? "s" : ""}`}`;
    out += `<path d="${d}" fill="none" stroke="${ink}" stroke-width="${wide}" stroke-dasharray="${dash}" stroke-linejoin="round"/><path d="${d}" fill="none" stroke="transparent" stroke-width="12" data-tip="${esc(tip)}"/>` + (all ? `<circle cx="${x(end[0])}" cy="${zero}" r="5" fill="${ink}" stroke="var(--panel)" stroke-width="2" data-tip="${esc(tip)}"/>` : "");
  }
  return `<figure><h4>From ${from}</h4><svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Energy above the lowest against processor time, from ${from}">${out}<text x="${W - R}" y="${H - 4}" text-anchor="end">processor time, one core</text><text x="${L}" y="${H - 4}">energy a node above the lowest</text></svg></figure>`;
}
/* the top line, and the beat */
function tellBuild(who) {
  if (S.build && S.build !== who.lab) { location.reload(); return; } /* another build of the lab answers now: its own page goes with it */
  S.build = who.lab; $("build").textContent = `GSDv2b${who.lab}`; document.title = `GSDv2b${who.lab}`; $("build").dataset.tip = `The lab\u2019s own build. The engines, laws and probes are those of GSD build ${who.build}.`;
}
function drawTop() {
  const c = S.state.counts, open = (c.queued || 0) + (c.running || 0), done = c.done || 0, st = S.state;
  $("queue").innerHTML = open || st.paused ? `<span>${big(done)} done, ${big(open)} to go${st.left_seconds && !st.paused ? `, about ${span(st.left_seconds)} left` : ""}</span><span class="bar"><i style="width:${100 * done / Math.max(1, done + open)}%"></i></span><button type="button" id="hold">${st.paused ? "Go on" : "Pause"}</button>` : `<span style="color:var(--soft)">${big(done)} runs kept, ${st.cores} cores, GSD build ${st.identity.build}</span>`;
  if ($("hold")) $("hold").onclick = () => ask("/api/stop", { what: st.paused ? "go" : "pause" }).then(look);
}
function choose(law, n) { S.law = law; if (n && cellOf(law, n)) S.n = n; else if (S.summary && !cellOf(law, S.n)) { const c = S.summary.cells.filter((x) => x.law === law).sort((a, b) => a.n - b.n)[0]; if (c) S.n = c.n; } S.picked = null; S.plotted = ""; store.set("law", S.law); store.set("n", S.n); drawCompare(); }
function drawCompare() { if (!S.summary) return; drawDial(); drawMatrix(); drawCell(); showOnDial(); }
const view = () => { const at = location.hash.slice(1).split("=")[0]; return ["run", "engines", "study", "custom"].includes(at) ? at : "compare"; };
let looking = false;
async function look() {
  if (looking) return; looking = true;
  try {
    S.state = await ask("/api/state"); $("offline").hidden = true; tellBuild(S.state.identity); drawTop(); fillForm();
    const seen = [S.state.counts.done, S.state.running.length ? Math.floor(Date.now() / 5000) : 0, S.engine, S.start, S.formLaws].join(), v = view(), stale = S.seen !== seen && (!S.summary || Date.now() - (S.at || 0) > 4000 || S.asked !== S.engine + S.start);
    if (stale) { S.summary = await ask(`/api/summary?engine=${S.engine}&start=${S.start}`); S.seen = seen; S.at = Date.now(); S.asked = S.engine + S.start; }
    if (v === "compare" && (stale || !$("matrix").childElementCount)) drawCompare();
    if (v === "run") { drawRun(); drawFailed(); }
    if (v === "engines") await drawRace();
    if (v === "study") await drawStudy();
    if (v === "custom") drawCustom();
  } catch (w) { if (w instanceof TypeError) $("offline").hidden = false; else console.error(w); } finally { looking = false; }
}
function turn() { const v = view(), law = location.hash.startsWith("#law=") && byHash(location.hash.slice(5)); if (law) { S.law = law.id; choose(law.id, S.n); } for (const s of document.querySelectorAll(".view")) s.hidden = s.id !== "view-" + v; for (const a of document.querySelectorAll("nav a")) a.dataset.view === v ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"); if (S.state) { if (v === "compare") drawCompare(); look(); } }
addEventListener("hashchange", turn);
let sized; addEventListener("resize", () => { clearTimeout(sized); sized = setTimeout(() => { if (view() === "compare" && S.summary) drawCell(); if (O?.film) drawTimeline(O); }, 150); });
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-measure],[data-racelaw],.matrix [data-law],[data-run],[data-only],[data-more],[data-first],[data-grow],[data-open]"); if (!t) return;
  if (t.dataset.only) { const side = t.dataset.only, name = t.dataset.name; G.only[side] = name && G.only[side] !== name ? name : null; G.page[side] = 0; drawCell(); return; }
  if (t.dataset.more) { otherSeeds(t.dataset.more); return; }
  if (t.dataset.first) { const id = +t.dataset.first; if (t.dataset.on) openRun(id, true); else ask("/api/first", { id }).then(() => openRun(id, true)); return; }
  if (t.dataset.grow) { ask("/api/grow", { law: S.law, n: S.n, start: S.start, engine: S.engine }).then((g) => { S.seen = ""; look(); openRun(g.id, true); }); return; }
  if (t.dataset.open) { openRun(+t.dataset.open, true); return; }
  if (t.dataset.measure) { S.measure = t.dataset.measure; drawMatrix(); } else if (t.dataset.racelaw) { S.raceLaw = t.dataset.racelaw; drawRace(); } else if (t.dataset.run) openRun(+t.dataset.run); else choose(t.dataset.law, +t.dataset.n || S.n);
});
document.addEventListener("change", (e) => { if (e.target.matches("[data-rows]")) { G.rows = +e.target.value; store.set("rows", G.rows); for (const other of document.querySelectorAll("[data-rows]")) other.value = G.rows; drawCell(); } });
$("f-engine").onchange = (e) => { S.engine = e.target.value; look(); }; $("f-start").onchange = (e) => { S.start = e.target.value; look(); };
$("theme").onclick = () => { const dark = document.documentElement.dataset.theme ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches; document.documentElement.dataset.theme = dark ? "light" : "dark"; store.set("theme", document.documentElement.dataset.theme); readColours(); };
const theme = store.get("theme", ""); if (theme) document.documentElement.dataset.theme = theme;
S.law = store.get("law", "d4n"); S.n = +store.get("n", 64) || 64;
readColours(); matchMedia("(prefers-color-scheme: dark)").addEventListener("change", readColours);
dialShape = new Player($("shape"), COLOURS); big3d = new Player($("graphcanvas"), COLOURS, { zoom: true, ontick: tickOpen });
look().then(() => { if (S.state && !S.state.laws.some((l) => l.id === S.law)) S.law = "d4n"; turn(); });
setInterval(() => { if (!document.hidden) look(); }, 1500);
