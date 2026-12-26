"use strict";
/* the law that is chosen, on its card */
const heatOf = (l) => (l.card.spec.dynamics.zero_temperature ? "frozen: no temperature" : l.betas ? `beta ${Object.values(l.betas).join(", ")} at N = ${Object.keys(l.betas).map(big).join(", ")}` : `beta ${l.beta}`);
const tooWarm = (l, n) => l.melts?.[n] > (l.betas?.[n] ?? l.beta);
function drawCard() {
  const law = S.state.laws.find((l) => l.id === S.law);
  if (S.carded !== law.card.law + law.name) { S.carded = law.card.law + law.name; $("lawcard").innerHTML = cardOf(law); }
  tellCards();
}

/* the table of laws by sizes */
const MEASURES = {
  floor: ["Reached the floor", (c) => [`${c.reached}`, `of ${c.asked} seeds`]],
  above: ["Energy above it", (c) => [num(c.above_middle, 3), "a node, the median"]],
  curvature: ["Curvature", (c) => [c.curvature ? num(c.curvature.middle, 3) : "\u2013", c.curvature ? `${num(c.curvature.low)} to ${num(c.curvature.high)}` : ""]],
  d_s: ["Dimension d_s", (c) => c.probes.d_s.read ? [num(c.probes.d_s.middle), `read on ${c.probes.d_s.read} of ${c.runs}`] : ["none", refusal(c.probes.d_s.refused[0]?.[0])]],
  cpu: ["Processor time", (c) => [span(c.cpu_middle), c.cpu_floor_middle != null ? `the median; ${span(c.cpu_floor_middle)} to the floor` : `the median so far`]],
};
const endsBar = (ends, said = "") => `<span class="ends" data-tip="${esc(said + ends.map(([e, k, thin]) => `${label(e)}: ${k}${thin ? `, ${thin === k ? "all" : thin} thin` : ""}`).join("; "))}">${byClass(ends).map((c) => (c.class === "still going" ? `<i class="onway" style="flex:${c.runs}"></i>` : `${c.runs > c.thin ? `<i style="flex:${c.runs - c.thin};--hue:${kindHue(c.name)}"></i>` : ""}${c.thin ? `<i class="thin" style="flex:${c.thin};--hue:${kindHue(c.name)}"></i>` : ""}`)).join("")}</span>`;
const cellOf = (law, n) => S.summary?.cells.find((c) => c.law === law && c.n === n);
const drawMatrix = () => unlessPressed(drawTable);
function drawTable() {
  $("measures").innerHTML = Object.entries(MEASURES).map(([id, [name]]) => `<button type="button" data-measure="${id}" aria-pressed="${id === S.measure}">${name}</button>`).join("");
  const sizes = [...new Set([...S.state.rungs, ...S.summary.cells.map((c) => c.n)])].sort((a, b) => a - b);
  let out = `<table class="matrix"><thead><tr><th>Law</th>${sizes.map((n) => `<th>N = ${big(n)}</th>`).join("")}</tr></thead><tbody>`;
  for (const law of S.state.laws) {
    out += `<tr style="--hue:${hue(law.id)}"><th scope="row" data-law="${law.id}">${hashLink(law)}<span>${isNamed(law) ? `${esc(law.name)}: ` : ""}${esc(law.formula)}, <i>${heatIn(law)}</i></span>${lawActs(law)}</th>`;
    for (const n of sizes) {
      const c = cellOf(law.id, n);
      if (!c || !c.runs && !c.going) { out += c?.asked ? `<td data-n="${big(n)}"><button type="button" data-law="${law.id}" data-n="${n}" aria-pressed="${law.id === S.law && n === S.n}"><span class="sub">${[c.asked - c.paused ? `${big(c.asked - c.paused)} waiting` : "", c.paused ? `${big(c.paused)} paused` : ""].filter(Boolean).join(", ")}</span>${tooWarm(law, n) ? `<span class="sub warm">too warm: melts below beta ${law.melts[n]}</span>` : ""}</button></td>` : `<td class="none" data-n="${big(n)}">${tooWarm(law, n) ? `no runs: a sheet of this size melts at beta ${law.betas?.[n] ?? law.beta}` : "no runs"}</td>`; continue; }
      const [value, beside] = MEASURES[S.measure][1](c), shapes = byClass(c.ends.filter(([e]) => e !== "still going")), others = shapes.slice(3).reduce((sum, one) => sum + one.runs, 0),
        top = [...shapes.slice(0, 3).map((one) => `${esc(one.said)} ${one.runs}`), others ? `more kinds ${others}` : "", c.going - c.going_paused ? `still going ${c.going - c.going_paused}` : "", c.going_paused ? `paused ${c.going_paused}` : ""].filter(Boolean).join(", ");
      out += `<td data-n="${big(n)}"><button type="button" data-law="${law.id}" data-n="${n}" aria-pressed="${law.id === S.law && n === S.n}"><span class="big">${value} <small>${esc(beside)}</small></span><span class="sub">${top}</span>${tooWarm(law, n) ? `<span class="sub warm">too warm: melts below beta ${law.melts[n]}</span>` : ""}${c.by_start.length > 1 ? c.by_start.map((b) => `<span class="from"><em>${b.start}</em>${endsBar(b.ends, `From ${b.start}, ${b.reached} of ${b.asked} at the lowest energy. `)}</span>`).join("") : endsBar(c.ends)}</button></td>`;
    }
    out += "</tr>";
  }
  $("matrix").innerHTML = `${out}</tbody></table>${D.admin ? `<p class="addlaw"><a class="go small" href="#custom">Add a law</a><span id="lawsaid" role="status"></span></p>` : ""}`;
  $("matrixfoot").innerHTML = S.summary.cells.some((c) => c.runs + c.going) ? "" : `No finished runs for this engine and start yet.${D.admin ? ` <a href="#run" style="color:inherit">Start some</a>.` : ""}`;
}

/* the run page */
function fillForm() {
  const st = S.state, usable = st.engines.filter((e) => !e.part_only), chosen = new Set([...document.querySelectorAll("#a-laws input:checked")].map((i) => i.value)), first = !S.form, ids = st.laws.map((l) => l.id).join();
  if (S.formLaws !== ids) {
    const before = (S.formLaws || "").split(","); S.formLaws = ids; /* a law that has just come is ticked */
    $("a-laws").innerHTML = st.laws.map((l) => `<label><input type="checkbox" value="${l.id}" ${first ? (l.id === FIRST_LAW ? "checked" : "") : chosen.has(l.id) || !before.includes(l.id) ? "checked" : ""}><b>${esc(lawSaid(l))}</b><span>${esc(l.formula)}, ${esc(heatOf(l))}</span></label>`).join(""); if (!first) countRuns();
  }
  if (!first) return; S.form = true;
  $("a-sizes").innerHTML = st.rungs.map((n) => `<label><input type="checkbox" value="${n}" checked>N = ${big(n)}</label>`).join("");
  $("a-limits").innerHTML = st.rungs.map((n) => `<label>N = ${big(n)}</label><span><input type="text" inputmode="numeric" data-limit="${n}" placeholder="none" aria-label="Most sweeps at N = ${n}"> sweeps</span>`).join("");
  $("a-start").innerHTML = $("f-start").innerHTML = ["both", ...st.starts].map((s) => `<option value="${s}">${s === "both" ? FROM_START.both : s}</option>`).join("");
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
function countRuns() { try { const a = asked(), k = a.laws.length * a.sizes.length * a.seeds * (a.start === "both" ? 2 : 1); $("a-go").textContent = `Start ${big(k)} run${k === 1 ? "" : "s"}`; $("a-go").disabled = !k; } catch { $("a-go").textContent = "Start"; } $("a-enginesaid").textContent = S.state.engines.find((e) => e.id === $("a-engine").value)?.about || ""; }
$("ask").addEventListener("input", (e) => { if (e.target.closest("#own")) { const v = (n) => $("ask").elements[n].value, b = +v("square"), c = +v("overlap"); let best = 0, low = Infinity; for (let s = 0; s < 33; s++) { const h = -b * s / 4 + c * s * (s - 1) / 2; if (h < low - 1e-9) { low = h; best = s; } } $("ownsaid").textContent = c > 0 ? `A link likes ${best} squares best here. For k squares, set the square weight to 4k \u2212 2 times the overlap weight.` : "Without an overlap weight, squares pile up without end."; } countRuns(); });
$("ask").addEventListener("submit", async (e) => {
  e.preventDefault(); const said = $("a-said"); said.className = "said"; $("a-go").disabled = true;
  try { const f = await ask("/api/start", asked()); said.textContent = (f.asked ? `${big(f.asked)} runs asked for${f.there_already ? `; ${big(f.there_already)} were there already` : ""}.` : "All of these are there already. Choose other seeds or limits.") + (f.paused ? ` ${big(f.paused)} of them ${f.paused === 1 ? "is" : "are"} paused: resume them above.` : ""); await look(); }
  catch (w) { said.className = "said wrong"; said.textContent = w.message; } finally { countRuns(); }
});
$("ownadd").onclick = async () => { const v = Object.fromEntries(["k", "anchor", "square", "overlap", "beta", "swap"].map((n) => [n, +$("ask").elements[n].value])), said = $("a-said"); said.className = "said"; try { const l = await ask("/api/law", v); said.textContent = `Added ${l.name}.`; await look(); countRuns(); } catch (w) { said.className = "said wrong"; said.textContent = w.message; } };
$("workers").addEventListener("change", (e) => ask("/api/workers", { count: +e.target.value }).then(look));
/* how far a run is above the lowest energy, both ways on a log scale; all the boxes begin at the same height, and at the tenth sweep: the fall before it is over in a moment and would take half of the height */
const SPARK_FROM = 10;
function spark(goes, floor, n, top) {
  if (!goes?.curve?.length || floor == null) return ""; const late = goes.curve.filter((p) => p[0] >= SPARK_FROM), c = late.length > 1 ? late : goes.curve, W = 300, H = 56, from = Math.log10(Math.max(1, c[0][0])), far = Math.max(from + 0.5, Math.log10(Math.max(1, c.at(-1)[0]))), y = (v) => (H - 2 - heightOf(v, n, top, H - 5)).toFixed(1);
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${decadesOf(n, top).map((v) => `<path class="ax" vector-effect="non-scaling-stroke" d="M0 ${y(v)}H${W}"/>`).join("")}<path class="floor" vector-effect="non-scaling-stroke" d="M0 ${H - 2}H${W}"/><path class="way" vector-effect="non-scaling-stroke" style="opacity:1;stroke-width:2" d="M${c.map((p) => `${(W * (Math.log10(Math.max(1, p[0])) - from) / (far - from)).toFixed(1)} ${y(p[1] - floor)}`).join("L")}"/></svg>`;
}
/* what a run began with */
const startSaid = (r) => (r.start === "random" ? `from random, ${num(r.degree, 1)} links a node` : `from ${r.start}`);
/* a run is coloured by the state it is in, never by its law */
const stateOf = (r) => (r.stopping ? "leaving" : r.first ? "first" : atLowest(r.goes) ? "lowest" : "slot"), STATES = { first: "Put first", lowest: "At the lowest energy", leaving: "Being saved" };
function rowOf(r, laws, top) {
  const l = laws.find((x) => x.id === r.law), g = r.goes, state = STATES[stateOf(r)], more = [`seed ${r.seed}`, r.turns ? `turn ${r.turns + 1}` : "", startSaid(r), r.engine === "auto" ? "" : r.engine].filter(Boolean).join(", ");
  return `<span class="who"><b><code>${hashOf(l)}</code> N = ${big(r.n)}</b><small>${state ? `<em>${state}</em>, ` : ""}${more}</small></span><span class="curve">${spark(g, l.floor, r.n, top)}</span>
    <span class="time"><b>${clock(r.total)}</b> in all<small>${clock(r.elapsed)} in this slot</small></span><span class="how">${g ? `${short(g.sweeps)} sweeps<small>${num(g.energy_a_node, 3)} a node</small>` : "starting"}</span>
    <span class="slot ${r.slot == null ? "kept" : ""}"><i${r.slot == null ? "" : ` style="animation-duration:${r.slot}s;animation-delay:-${r.elapsed}s"`}></i></span>`;
}
/* each run keeps its own box for as long as it runs, so that a press anywhere on it is never lost to a redraw */
const boxes = new Map();
function drawRunning(running, laws) {
  const box = $("running"), here = new Set(running.map((r) => r.id)), floors = Object.fromEntries(laws.map((l) => [l.id, l.floor])), top = Math.max(1, ...running.flatMap((r) => (floors[r.law] == null ? [] : (r.goes?.curve || []).filter((p) => p[0] >= SPARK_FROM).map((p) => p[1] - floors[r.law]))));
  for (const [id, el] of boxes) if (!here.has(id)) { el.remove(); boxes.delete(id); }
  for (const el of [...box.children]) if (!el.dataset.open) el.remove();
  running.forEach((r, at) => {
    let el = boxes.get(r.id); if (!el) { el = document.createElement("button"); el.type = "button"; el.dataset.open = r.id; boxes.set(r.id, el); }
    el.className = `going s-${stateOf(r)}${r.first && !running[at + 1]?.first ? " last" : ""}`; el.innerHTML = rowOf(r, laws, top); el.title = laws.find((l) => l.id === r.law)?.name || "";
    if (box.children[at] !== el) box.insertBefore(el, box.children[at] || null);
  });
}
function drawRun() {
  const st = S.state;
  drawGrid(); drawRunning(st.running, st.laws);
  if (!st.running.length) $("running").innerHTML = `<p class="empty">${st.race ? "The engine race has the machine to itself. Runs go on when it ends." : st.paused ? `${big(st.counts.queued || 0)} runs wait.${D.admin ? " Everything is stopped: press Resume all, and those already begun go on from the move they were saved at." : " Everything is stopped for now."}` : st.counts.paused ? `Nothing runs. ${runsSaid(st.counts.paused)} ${st.counts.paused === 1 ? "is" : "are"} paused.` : `Nothing runs.${D.admin ? " Set how many seeds you want above." : ""}`}</p>`;
  const { begun, seconds } = st.kept, ended = st.counts.done || 0;
  $("keptsaid").textContent = ended + begun ? `${big(ended)} run${ended === 1 ? "" : "s"} ended${begun ? `, ${big(begun)} still going` : ""}, ${span(seconds)} of processor time.` : "No run has ended or been saved yet."; $("keptcsv").hidden = !(ended + begun);
  $("batches").innerHTML = st.batches.length ? st.batches.map((b) => { const a = b.asked, open = b.queued + b.running + b.paused; return `<div class="batch"><p><b>${a.laws.map((id) => esc(lawAt(id) ? hashOf(lawAt(id)) : id)).join(", ")}</b> at N = ${a.sizes.map(big).join(", ")}</p><small>seeds ${big(a.first_seed)} to ${big(a.first_seed + a.seeds - 1)}, from ${FROM_START[a.start] && a.start === "both" ? FROM_START.both : a.start}, ${esc(st.engines.find((e) => e.id === a.engine)?.label || a.engine)}${a.until === "gsd" ? ", to GSD\u2019s own end" : ""}${Object.values(a.sweeps).some(Boolean) ? ", with sweep limits" : ""}. ${big(b.done)} of ${big(b.runs)} done${b.paused ? `, ${big(b.paused)} paused` : ""}${b.failed ? `, ${big(b.failed)} failed` : ""}${b.cancelled ? `, ${big(b.cancelled)} dropped` : ""}</small><div class="acts keeper">${b.queued + b.running ? `<button type="button" data-line="pause" data-batch="${b.id}">Pause</button>` : ""}${b.paused ? `<button type="button" data-line="go" data-batch="${b.id}">Resume</button>` : ""}${open ? `<button type="button" data-stop="${b.id}">Drop</button>` : `<button type="button" data-delete="${b.id}">Delete</button>`}</div><div class="bar"><i style="flex:${b.done}"></i><i class="r" style="flex:${b.running}"></i><i class="f" style="flex:${b.failed}"></i><i class="p" style="flex:${b.paused}"></i><span style="flex:${b.queued + b.cancelled}"></span></div></div>`; }).join("") : `<p class="empty">Nothing asked for yet.</p>`;
  if (document.activeElement !== $("workers")) $("workers").value = st.workers.wanted;
}
$("batches").addEventListener("click", async (e) => { const { stop, delete: gone, line, batch } = e.target.dataset; if (line) await ask("/api/line", { do: line, batch: +batch }); else if (stop) await ask("/api/stop", { what: "batch", id: +stop }); else if (gone) { if (e.target.dataset.sure) { await ask("/api/delete", { batch: +gone }); S.seen = ""; } else { e.target.dataset.sure = 1; e.target.textContent = "Delete its runs?"; return; } } else return; look(); });
async function drawFailed() { const k = D.admin ? S.state.counts.failed || 0 : 0; if (!k) { $("failed").innerHTML = ""; return; } const f = await ask("/api/failed"); $("failed").innerHTML = `<h2>Failed</h2>${f.runs.slice(0, 8).map((r) => `<details class="batch"><summary>${esc(r.law)}, N = ${big(r.n)}, seed ${r.seed}: ${esc((r.error || "").split("\n")[0])}</summary><pre style="white-space:pre-wrap;font-size:.8rem">${esc(r.error)}</pre></details>`).join("")}`; }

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
  if (!D.admin || $("raceask").childElementCount) return;
  const box = (name, value, text, on) => `<label><input type="checkbox" name="${name}" value="${value}" ${on ? "checked" : ""}>${esc(text)}</label>`, pick = (id, all, on, word) => `<select id="${id}">${all.map((v) => `<option value="${v}" ${v === on ? "selected" : ""}>${word(v)}</option>`).join("")}</select>`;
  $("raceask").innerHTML = `<div>${S.state.laws.map((l) => box("rl", l.id, lawSaid(l), l.control)).join("")}</div><div>${S.state.rungs.map((n) => box("rn", n, `N = ${big(n)}`, true)).join("")}</div><div>${Object.entries(FROM).map(([id, said]) => box("rs", id, `from ${said}`, true)).join("")}</div><div><label>Time each ${pick("r-seconds", [10, 30, 120, 600], 30, (v) => (v < 60 ? `${v} s` : `${v / 60} min`))}</label><label>Seeds ${pick("r-seeds", [1, 3, 5, 10], 3, String)}</label><button type="button" id="racego">Race the engines</button><span class="hint" id="racelong"></span></div>`;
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
  if (D.admin && $("racego").textContent !== go) { $("racego").textContent = go; raceLength(); }
  S.race = await ask(`/api/race?law=${S.raceLaw}`); const has = st.laws.filter((l) => S.race.laws?.includes(l.id));
  if (has.length && !has.some((l) => l.id === S.raceLaw)) { S.raceLaw = has[0].id; S.race = await ask(`/api/race?law=${S.raceLaw}`); }
  if (st.race) { said.className = "said"; said.textContent = st.race.waiting ? "Saving the runs under way, so the race has the machine to itself." : `Racing for ${span(st.race.elapsed)}, at most ${span(st.race.at_most)}: ${big(st.race.rows)} races run so far.`; } else if (!said.classList.contains("wrong")) said.textContent = S.race.made ? !S.race.rows.length && S.race.error ? `The race ended before anything was timed: ${S.race.error}.` : `Last raced on ${S.race.processor}, ${new Date(S.race.made * 1000).toLocaleString()}.${S.race.error ? ` It ended early: ${S.race.error}.` : ""}` : "Not raced yet on this machine.";
  $("racelaws").innerHTML = has.map((l) => `<button type="button" data-racelaw="${l.id}" aria-pressed="${l.id === S.raceLaw}">${esc(lawSaid(l))}</button>`).join("");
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
  $("queue").innerHTML = open || st.paused ? `<span>${big(done)} done, ${big(open)} to go${c.paused ? `, ${big(c.paused)} paused` : ""}${st.left_seconds && !st.paused ? `, about ${span(st.left_seconds)} left` : ""}</span><span class="bar"><i style="width:${100 * done / Math.max(1, done + open)}%"></i></span><button type="button" id="hold" class="keeper">${st.paused ? "Resume all" : "Stop all"}</button>` : `<span style="color:var(--soft)">${big(done)} runs kept${c.paused ? `, ${big(c.paused)} paused` : ""}, ${st.cores} cores, GSD build ${st.identity.build}</span>`;
  if ($("hold")) $("hold").onclick = () => (st.paused ? resumeAll() : stopAll());
}
function choose(law, n) { S.law = law; if (n && cellOf(law, n)) S.n = n; else if (S.summary && !cellOf(law, S.n)) { const c = S.summary.cells.filter((x) => x.law === law).sort((a, b) => a.n - b.n)[0]; if (c) S.n = c.n; } S.picked = null; S.plotted = ""; store.set("law", S.law); drawCompare(); }
function drawCompare() { if (!S.summary) return; drawCard(); drawMatrix(); drawCell(); }
const view = () => { const at = location.hash.slice(1).split("=")[0]; return ["run", "engines", "study", ...(D.admin ? ["custom"] : [])].includes(at) ? at : "compare"; };
let looking = false;
async function look() {
  if (looking) return; looking = true;
  try {
    S.state = await ask("/api/state"); $("offline").hidden = true; tellBuild(S.state.identity); if (D.began !== S.state.identity.began) { if (D.began) whoAmI(); D.began = S.state.identity.began; } drawTop(); fillForm();
    if (!lawAt(S.law)) S.law = FIRST_LAW;
    const seen = [S.state.counts.done, S.state.counts.paused, S.state.counts.cancelled, S.state.running.length ? Math.floor(Date.now() / 5000) : 0, S.engine, S.start, S.formLaws].join(), v = view(), stale = S.seen !== seen && (!S.summary || Date.now() - (S.at || 0) > 4000 || S.asked !== S.engine + S.start);
    if (stale) { S.summary = await ask(`/api/summary?engine=${S.engine}&start=${S.start}`); S.seen = seen; S.at = Date.now(); S.asked = S.engine + S.start; }
    if (v === "compare" && (stale || !$("matrix").childElementCount)) drawCompare();
    if (v === "run") { drawRun(); drawFailed(); }
    if (v === "engines") await drawRace();
    if (v === "study") await drawStudy();
    if (v === "custom") drawCustom();
  } catch (w) { if (w instanceof TypeError) $("offline").hidden = false; else console.error(w); } finally { looking = false; }
}
function turn() { const v = view(), law = location.hash.startsWith("#law=") && byHash(location.hash.slice(5)); if (law) { S.law = law.id; choose(law.id, S.n); } for (const s of document.querySelectorAll(".view")) s.hidden = s.id !== "view-" + v; for (const a of document.querySelectorAll("nav a")) a.dataset.view === v ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"); if (S.state) { if (v === "compare") drawCompare(); look(); } }
addEventListener("hashchange", async () => { if (!(await comeIn())) turn(); });
let sized; addEventListener("resize", () => { clearTimeout(sized); sized = setTimeout(() => { if (view() === "compare" && S.summary) drawCell(); if (O?.film) drawTimeline(O); }, 150); });
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-lawdo],[data-lawopen]")) return;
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
$("theme").onclick = () => { const dark = document.documentElement.dataset.theme !== "light"; document.documentElement.dataset.theme = dark ? "light" : "dark"; store.set("theme", document.documentElement.dataset.theme); readColours(); };
const theme = store.get("theme", ""); if (theme) document.documentElement.dataset.theme = theme;
S.law = store.get("law", FIRST_LAW);
readColours();
big3d = new Player($("graphcanvas"), COLOURS, { zoom: true, ontick: tickOpen });
/* it opens on the smallest size, whose seeds end first, of the law looked at last, or of degree 4 where that one has no runs */
comeIn().then((came) => came || whoAmI()).then(look).then(() => { if (S.summary && !S.summary.cells.some((c) => c.law === S.law)) S.law = FIRST_LAW; if (S.summary) S.n = Math.min(...S.summary.cells.filter((c) => c.law === S.law).map((c) => c.n), ...(S.summary.cells.some((c) => c.law === S.law) ? [] : S.state.rungs)); turn(); });
let beat = 0; setInterval(() => { if (!document.hidden && (D.admin || ++beat % 2)) look(); }, 1500); /* a visitor's page asks half as often */
