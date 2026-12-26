"use strict";
/* The Optimizations page: what the study (lab/study.py) asks, and what it found. */
const T = { told: null, n: 64, ways: {}, by: "sweeps" };
const WORDS = { law: "The law as it is", quick: "Fixed, quickest to compute", fixed: "Best fixed temperature", best: "Best of all terms" };
const TERM = { beta: "Temperature (\u03b2)", square: "Square reward", overlap: "Overlap cost", anchor: "Degree anchor", swap: "Share of swaps" };
const FAILS = { hot: "melts", cold: "does not get there in time", other: "ends as something else, with a lower energy" }, SHORTLY = { hot: "melts", cold: "not in time", other: "something else" };
const HOW = { hot: "A finished torus falls apart here.", cold: "A finished torus lasts here, but some seeds do not get there within the budget.", other: "Most of the seeds that fail end below the energy of a torus or Klein bottle." };
const LAWIS = { beta: 4, square: 6, overlap: 1, anchor: 5, swap: 0.15 };
const val = (x) => +Number(x).toPrecision(3) + "";
const heat = (beta) => `\u03b2 ${val(beta)}`;
const holds = (p) => p && p.seeds && p.made === p.seeds;

function tellPlan(p) {
  const shape = { log: "", temperature: ", evenly in temperature", beta: ", evenly in \u03b2" }[p.shape] || "";
  return `${p.hot > p.cold ? "warm" : "cool"} from ${heat(p.hot)} to ${val(p.cold)} in ${short(p.over)} sweeps${shape}${p.kind === "again" ? (p.grow > 1 ? ", then again, each time twice as long" : ", again and again") : ", then stay there"}`;
}
function tellSetting(s, bare = false) {
  const other = ["square", "overlap", "anchor", "swap"].filter((t) => Math.abs(s[t] - LAWIS[t]) > 1e-9).map((t) => (t === "swap" ? `${Math.round(100 * s.swap)}% swaps` : `${t} ${val(s[t])}`));
  const warm = s.plan ? tellPlan(s.plan) : heat(s.beta);
  return other.length ? `${warm}; ${other.join(", ")}` : bare ? warm : warm;
}
/* what is counted: sweeps are the law's own time, processor seconds are yours; the engine skips refused tries, so cold sweeps cost less */
const amount = (v) => (T.by === "cpu" ? span(v) : short(v));
const counted = (p) => (T.by === "cpu" && p ? { ...p, time: p.cpu, low: p.cpu_low, high: p.cpu_high } : p);
const band = (p) => (p.low == null || p.high == null ? "" : ` (${short(p.low)} to ${short(p.high)})`);
const seedsOf = (p) => !p.seeds ? "no seed had to try" : `${p.made} of ${p.seeds} seeds made it`;
const tipOf = (p, what) => esc(`${what}: ${p.time == null ? "no final state within the budget" : `${short(p.time)} sweeps${band(p)} and ${span(p.cpu)} of one core to the final state`}; ${seedsOf(p)}${p.how && !holds(p) ? `. ${HOW[p.how]}` : "."}`);
const timesOf = (g) => (g ? `${g.times >= 10 ? Math.round(g.times) : g.times}\u00d7` : "\u2013");

/* ---- the head: start, pause, how far */
function drawStudyHead(st) {
  const now = st.stages.find((s) => s.is === "now"), at = st.stages.indexOf(now), done = st.size - st.left;
  if ($("st-depth").dataset.what !== st.what) { $("st-depth").dataset.what = st.what; $("st-depth").innerHTML = Object.entries(st.depths).map(([k, d]) => `<option value="${k}">${k}: ${st.what === "size" ? `${Object.entries(st.by_size[k].seeds).map(([n, s]) => 2 * s).join(", ")} seeds a setting at N = ${Object.keys(st.by_size[k].seeds).map(big).join(", ")}` : `up to ${big(2 * d[64][3])} seeds a setting`}</option>`).join(""); }
  if (!$("st-go").dataset.made) {
    $("st-go").dataset.made = 1;
    $("st-what").onclick = (e) => { const b = e.target.closest("[data-what]"); if (b && b.dataset.what !== T.told.state.what) { T.drawn = null; sendStudy({ what: b.dataset.what }); } };
    $("st-go").onclick = () => sendStudy({ on: !T.told.state.on });
    $("st-depth").onchange = (e) => sendStudy({ depth: e.target.value });
    $("st-sizes").onchange = (e) => sendStudy({ sizes: e.target.value.split(",").map(Number) });
    $("st-cores").onchange = (e) => sendStudy({ cores: +e.target.value });
    $("st-forget").onclick = async (e) => { const b = e.target; if (!b.dataset.sure) { b.dataset.sure = 1; b.textContent = "Throw away the results of both studies?"; setTimeout(() => { delete b.dataset.sure; b.textContent = "Start over"; }, 4000); return; } try { await ask("/api/study/forget", {}); } catch (w) { $("st-said").textContent = w.message; } T.told = null; drawStudy(); };
  }
  for (const b of document.querySelectorAll("#st-what button")) b.setAttribute("aria-pressed", b.dataset.what === st.what);
  for (const d of document.querySelectorAll("#view-study [data-study]")) d.hidden = d.dataset.study !== st.what;
  $("st-go").textContent = st.over ? "Finished" : st.on ? "Pause the study" : st.trials ? "Go on" : "Start the study"; $("st-go").disabled = st.over; $("st-forget").hidden = st.on || !st.trials;
  for (const [id, v] of [["st-depth", st.depth], ["st-sizes", st.sizes.join(",")], ["st-cores", st.cores]]) if (document.activeElement !== $(id)) $(id).value = v;
  $("st-said").textContent = st.over ? `The study is finished: ${big(st.trials)} trials.` : now ? `${st.on ? "Step" : "Paused at step"} ${at + 1} of ${st.stages.length}: ${now.title.toLowerCase()}. ${big(Math.max(0, done))} of ${big(st.size)} trials of this round are in${st.on && st.a_minute ? `, ${big(st.a_minute)} a minute` : ""}. ${big(st.trials)} trials in all.` : "";
  $("st-steps").innerHTML = st.stages.map((s) => `<li class="${s.is}"${s.is === "now" ? ` aria-current="step"` : ""}>${esc(s.title)}</li>`).join("");
  $("st-failed").innerHTML = st.failed.length ? `<p class="said wrong">${st.failed.length} trials failed, the last with: ${esc(st.failed.at(-1).error)}</p>` : "";
}
async function sendStudy(given) { try { await ask("/api/study", given); $("st-failed").textContent = ""; } catch (w) { $("st-failed").innerHTML = `<p class="said wrong">${esc(w.message)}</p>`; } T.told = null; await drawStudy(); look(); }

/* ---- the answer */
function rowsOf(t, n) { return ["temperature", "best"].flatMap((d) => t.duels[d]?.[n] || []); }
function drawAnswer(t) {
  const sizes = t.state.sizes, any = sizes.some((n) => rowsOf(t, n).length), to = $("st-answer");
  if (!any) { to.innerHTML = `<p class="hint">The answer appears here step by step. Whatever wins a step is run once more on fresh seeds that had no say in choosing it, and only those numbers count here.</p>`; return; }
  const said = [];
  for (const n of sizes) {
    const rows = rowsOf(t, n), best = [...rows].filter((r) => holds(r) && r.sooner).sort((a, b) => b.sooner.times - a.sooner.times)[0];
    if (best) said.push(`<p><b>N = ${n}.</b> Fastest found: ${esc(tellSetting(best.setting))}, ${timesOf(best.sooner)} as fast as the law as it is (95% range ${val(best.sooner.low)} to ${val(best.sooner.high)}).</p>`);
  }
  const names = [...new Set(sizes.flatMap((n) => rowsOf(t, n).map((r) => r.word)))];
  to.innerHTML = `<div class="verdict">${said.join("")}</div><div class="scroll"><table class="plain answer"><thead><tr><th></th>${sizes.map((n) => `<th>N = ${n}: setting</th><th class="n">Sweeps to the final state</th><th class="n">Against the law</th><th class="n">Processor time</th>`).join("")}</tr></thead><tbody>${names.map((w) => `<tr><th scope="row">${esc(WORDS[w])}</th>${sizes.map((n) => { const r = rowsOf(t, n).find((x) => x.word === w); return r ? `<td>${esc(tellSetting(r.setting))}${holds(r) ? "" : `<br><span class="bad">${r.made} of ${r.seeds} seeds</span>`}</td><td class="n" data-tip="${tipOf(r, WORDS[w])}">${r.time ? short(r.time) : "\u2013"}<small>${band(r)}</small></td><td class="n">${w === "law" ? "1\u00d7" : r.sooner ? `<b>${timesOf(r.sooner)}</b><small> (${val(r.sooner.low)} to ${val(r.sooner.high)})</small>` : "\u2013"}</td><td class="n">${r.cpu ? span(r.cpu) : "\u2013"}<small>${w !== "law" && r.quicker ? `, ${timesOf(r.quicker)}` : ""}</small></td>` : `<td colspan="4" class="hint">not yet</td>`; }).join("")}</tr>`).join("")}</tbody></table></div><p class="foot">Mean over fresh seeds, half from the empty and half from the random start: all sweeps spent, divided by the final states made. In brackets the 95% range. The engine skips refused tries, so a cold sweep costs less processor time than a warm one: what needs the fewest sweeps is not always the quickest to compute.</p>`;
}

/* ---- charts: sweeps to the final state, both axes log */
function logTicks(lo, hi) { const out = []; for (let p = Math.floor(Math.log10(lo)); p <= Math.ceil(Math.log10(hi)); p++) for (const m of [1, 2, 5]) { const v = m * 10 ** p; if (v >= lo * 0.999 && v <= hi * 1.001) out.push(v); } return out; }
function timeChart(told, { of, W, H, law, name, linear = false, extra = [], ticksX = null, hue: colour = "var(--k1)" }) {
  const points = told.map(counted), L = 54, R = 14, B = 36, Tp = 12, sound = points.filter((p) => p.time), all = [...sound.flatMap((p) => [p.time, Math.min(p.high || p.time, p.time * 6), Math.max(p.low || p.time, p.time / 6)]), ...extra.flatMap((e) => [e.low || e.time, e.high || e.time])];
  if (!sound.length) return `<p class="hint">No final state yet in this row.</p>`;
  const lo = Math.min(...all) / 1.15, hi = Math.max(...all) * 1.15, xs = points.map(of), x0 = Math.min(...xs), x1 = Math.max(...xs), y = (v) => Tp + (H - B - Tp) * (1 - Math.log(Math.max(lo, Math.min(hi, v)) / lo) / Math.log(hi / lo)), x = linear ? (v) => L + 10 + (W - L - R - 20) * (v - x0) / (x1 - x0 || 1) : (v) => L + 10 + (W - L - R - 20) * Math.log(v / x0) / Math.log(x1 / x0 || 2);
  let out = logTicks(lo, hi).filter((v, _i, a) => a.length < 7 || String(v)[0] === "1").map((v) => `<path class="ax" d="M${L} ${y(v)}H${W - R}"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${amount(v)}</text>`).join("");
  let last = -99; for (const v of ticksX || [...new Set(xs)].sort((a, b) => a - b)) if (x(v) - last > 30) { last = x(v); out += `<text x="${x(v)}" y="${H - B + 17}" text-anchor="middle">${val(v)}</text>`; }
  if (law != null && law >= x0 && law <= x1) out += `<path class="lawmark" d="M${x(law)} ${Tp - 4}V${H - B}"/><text x="${x(law) + 4}" y="${Tp + 5}">the law</text>`;
  for (const e of extra) out += `<rect x="${L}" width="${W - L - R}" y="${y(e.high)}" height="${Math.max(2, y(e.low) - y(e.high))}" style="fill:${e.hue}" opacity=".18"/><path d="M${L} ${y(e.time)}H${W - R}" style="stroke:${e.hue}" stroke-width="2" data-tip="${e.tip}"/><text x="${W - R - 2}" y="${y(e.time) - 6}" text-anchor="end">${esc(e.name)}</text>`;
  const line = sound.filter(holds).sort((a, b) => of(a) - of(b));
  if (line.length > 1) out += `<path fill="none" style="stroke:${colour}" stroke-width="2" d="M${line.map((p) => `${x(of(p)).toFixed(1)} ${y(p.time).toFixed(1)}`).join("L")}"/>`;
  for (const [i, p] of points.entries()) { const cx = x(of(p)).toFixed(1), tip = tipOf(told[i], `${name} ${val(of(p))}`); out += p.time ? `${p.low && p.high ? `<path d="M${cx} ${y(p.low)}V${y(p.high)}" style="stroke:${colour}" stroke-width="1.5" opacity=".6"/>` : ""}<circle class="pt" cx="${cx}" cy="${y(p.time).toFixed(1)}" r="5" style="${holds(p) ? `fill:${colour}` : `fill:var(--panel);stroke:${colour};stroke-width:2`}" data-tip="${tip}"/>` : `<path class="pt" d="M${cx - 4} ${H - B - 10}l8 8m0 -8l-8 8" style="stroke:var(--bad)" stroke-width="2" data-tip="${tip}"/><rect x="${cx - 9}" y="${H - B - 15}" width="18" height="18" fill="transparent" data-tip="${tip}"/>`; }
  return `<svg viewBox="0 0 ${W} ${H}" width="100%">${out}<text x="${(L + W - R) / 2}" y="${H - 3}" text-anchor="middle">${esc(name)}</text></svg>`;
}
const LEGEND = `<p class="legend"><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="5" fill="var(--k1)"/></svg> every seed made a torus or Klein bottle</span><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.5" fill="none" stroke="var(--k1)" stroke-width="2"/></svg> not every seed</span><span><svg viewBox="0 0 14 14"><path d="M3 3l8 8m0-8l-8 8" stroke="var(--bad)" stroke-width="2"/></svg> none</span></p>`;

function sketch(p) { /* the profile itself, small: beta over time */
  const W = 74, H = 22, turns = p.kind === "again" ? (p.grow > 1 ? [1, 2, 4] : [1, 1, 1]) : [1.6], all = turns.reduce((a, b) => a + b, 0) + (p.kind === "cool" ? 1 : 0); let x = 0, d = "";
  for (const t of turns) { const w = W * t / all; d += `M${x.toFixed(1)} ${H - 3}`; for (let i = 0; i <= 8; i++) { const u = i / 8, k = p.shape === "temperature" ? (1 / (1 / p.hot + (1 / p.cold - 1 / p.hot) * u) - p.hot) / (p.cold - p.hot) : u; d += `L${(x + w * u).toFixed(1)} ${(3 + (H - 6) * k).toFixed(1)}`; } x += w; }
  if (p.kind === "cool") d += `H${W}`;
  if (p.hot > p.cold) d = d.replace(/([\d.]+) ([\d.]+)/g, (_m, a, b) => `${a} ${(H - b).toFixed(1)}`);
  d = d.replace(/M([\d.]+) [\d.]+L([\d.]+) ([\d.]+)/g, "M$2 $3");
  return `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true"><path d="${d}" fill="none" stroke="var(--k2)" stroke-width="2"/></svg>`;
}
function drawTemperature(t) {
  const n = T.n, points = t.fixed[n] || [], wide = $("st-temp").clientWidth || 900, W = Math.max(320, Math.min(760, wide >= 980 ? wide * 0.54 : wide));
  $("st-temp").innerHTML = points.length ? `<figure><figcaption><h3>One temperature all the way</h3><span>${T.by === "cpu" ? "Processor time" : "Sweeps"} to the final state at N = ${n}. Left is hot, right is cold; \u03b2 is one over the temperature.</span></figcaption>${timeChart(points, { of: (p) => p.setting.beta, W, H: 330, law: 4, name: "\u03b2", ticksX: [2.4, 2.7, 3, 3.3, 3.6, 4, 4.5, 5, 6] })}${LEGEND}</figure>${waysDown(n)}` : `<p class="hint">Nothing at N = ${n} yet.</p>`;
}
function waysDown(n) {
  const w = T.ways[n]; if (!w?.length) return "";
  const W = Math.max(320, Math.min(760, ($("st-temp").clientWidth || 900) >= 980 ? $("st-temp").clientWidth * 0.54 : $("st-temp").clientWidth)), H = 270, L = 50, R = 14, B = 36, Tp = 10, far = Math.max(...w.map((c) => c.path.at(-1)[0])), from = 10, top = Math.max(...w.flatMap((c) => c.path.filter((p) => p[0] >= from).map((p) => p[1]))) * 1.05, x = (s) => L + (W - L - R) * Math.log(Math.max(from, s) / from) / Math.log(far / from), y = (v) => H - B - (H - B - Tp) * Math.min(1, v / top), hues = { law: "var(--ink)", fixed: "var(--k1)" };
  return `<figure><figcaption><h3>The way down</h3><span>Energy a node above the lowest: the middle seed at each moment.</span></figcaption><svg viewBox="0 0 ${W} ${H}" width="100%">${ticks(top).map((v) => `<path class="ax" d="M${L} ${y(v)}H${W - R}"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")}${logTicks(from, far).filter((v) => String(v)[0] === "1").map((v) => `<text x="${x(v)}" y="${H - B + 17}" text-anchor="middle">${short(v)}</text>`).join("")}${w.map((c) => `<path fill="none" stroke-width="2.2" style="stroke:${hues[c.word]}" data-tip="${esc(WORDS[c.word])}: ${esc(tellSetting(c.setting))}" d="M${c.path.filter((p) => p[0] >= from).map((p) => `${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join("L")}"/>`).join("")}<text x="${(L + W - R) / 2}" y="${H - 3}" text-anchor="middle">sweeps</text></svg><p class="legend">${w.map((c) => `<span><svg viewBox="0 0 14 14"><path d="M0 7H14" stroke="${hues[c.word]}" stroke-width="3"/></svg> ${esc(WORDS[c.word])}</span>`).join("")}</p></figure>`;
}

function drawTerms(t) {
  const lines = t.terms[T.n] || {}, names = Object.keys(lines);
  $("st-terms").innerHTML = names.length ? names.map((term) => `<figure><figcaption><h3>${TERM[term]}</h3><span>${{ square: "for each square without a diagonal", overlap: "for each pair of squares on one link", anchor: "for (degree \u2212 4)\u00b2", swap: "the other tries add or delete a link" }[term]}</span></figcaption>${timeChart(lines[term], { of: (p) => p.setting[term], W: 340, H: 240, law: LAWIS[term], name: TERM[term].toLowerCase(), linear: term === "swap" })}</figure>`).join("") : `<p class="hint">Comes after the temperature.</p>`;
}

/* ---- temperature by size: the coupling, checked */
const PROFILE = { "once": "cooled once", "once, slowly": "cooled once, slowly", "again and again": "cooled again and again", "again, ever longer": "cooled again, each time twice as long", "warmed instead": "cold first, then warmed" };
function verdictOn(c) {
  const g = T.by === "cpu" ? c.quicker : c.sooner, what = T.by === "cpu" ? "processor time" : "sweeps";
  if (!g || !c.fixed || !c.cooling) return `<b>N = ${big(c.n)}.</b> Still being compared.`;
  const seeds = `${c.cooling.seeds} fresh seeds each`;
  return `<b>N = ${big(c.n)}.</b> ` + (g.low > 1 ? `Cooling is sooner: ${timesOf(g)} as fast in ${what} (95% range ${val(g.low)} to ${val(g.high)}, ${seeds}).` : g.high < 1 ? `Cooling is slower: it takes ${val(1 / g.times)}\u00d7 the ${what} (95% range ${val(1 / g.high)} to ${val(1 / g.low)}, ${seeds}).` : `No clear difference: cooling is ${timesOf(g)} as fast in ${what} (95% range ${val(g.low)} to ${val(g.high)}, ${seeds}).`);
}
function drawBySize(q) {
  const { a, b, at } = q.coupled, line = (n) => a + b * Math.log(n), sizes = [...new Set(q.grown.map((g) => g.n))], here = (n) => q.grown.find((g) => g.n === n && g.times === 1);
  const best = sizes.map((n) => { const all = q.grown.filter((g) => g.n === n && g.time && g.made === g.seeds); return all.length > 2 && here(n)?.time ? { n, one: all.reduce((x, y) => ((T.by === "cpu" ? y.cpu < x.cpu : y.time < x.time) ? y : x)) } : null; }).filter(Boolean);
  $("sz-answer").innerHTML = `<div class="verdict"><p>The coupling: <b>\u03b2(N) = ${a} + ${b} ln N</b>, which is ${(b * Math.log(4)).toFixed(2)} colder in \u03b2 for every four times the nodes. <button type="button" id="sz-card" class="keeper">Put it on the Custom Hamiltonian card</button></p>${best.length ? `<p>${best.map(({ n, one }) => one.times === 1 ? `At N = ${big(n)} nothing tried was sooner.` : `At N = ${big(n)} the lowest mean so far is at ${one.times}\u00d7 that \u03b2: ${val((T.by === "cpu" ? here(n).cpu / one.cpu : here(n).time / one.time))}\u00d7 as fast, ${overlap(here(n), one) ? "which the seeds do not tell apart" : "more than the seeds' spread"}.`).join(" ")}</p>` : ""}${q.compared.map((c) => `<p>${verdictOn(c)}</p>`).join("")}</div>
    <div class="scroll"><table class="plain"><thead><tr><th class="n">N</th><th class="n">\u03b2</th><th class="n">Melts at</th><th class="n">Sweeps a sheet</th><th class="n">Processor time a sheet</th><th class="n">Seeds</th><th></th></tr></thead><tbody>${Object.entries(at).map(([n, beta]) => { const g = here(+n), far = q.ahead.find((x) => x.n === +n); return `<tr><th scope="row" class="n">${big(n)}</th><td class="n">${beta}</td><td class="n">${val(q.melting.find((m) => m.n === +n)?.beta ?? q.melts[n])}</td><td class="n">${g?.time ? short(g.time) : far ? short(far.time) : "\u2013"}</td><td class="n">${g?.time ? span(g.cpu) : far ? span(far.cpu) : "\u2013"}</td><td class="n">${g ? `${g.made} of ${g.seeds}` : "\u2013"}</td><td class="hint">${g?.time ? "" : far ? "reckoned ahead from the smaller sizes, not measured" : ""}</td></tr>`; }).join("")}</tbody></table></div><p class="foot">Mean over the seeds, half from the empty and half from the random start, on one core of this machine. A seed ends on the move that reaches the lowest energy. The Run page grows any size at this \u03b2 with the law "Degree 4, colder with size".</p>`;
  $("sz-card").onclick = () => lineOnCard(+line(256).toFixed(2), b);
  const wide = $("sz-plots").clientWidth || 900, W = Math.max(320, Math.min(620, wide >= 900 ? wide * 0.47 : wide)), H = 330, L = 50, R = 16, B = 36, Tp = 12;
  const rows = q.grown.map((g) => ({ ...g, v: T.by === "cpu" ? g.cpu : g.time, lo: T.by === "cpu" ? g.cpu_low : g.low, hi: T.by === "cpu" ? g.cpu_high : g.high })), sound = rows.filter((g) => g.v); let one = `<p class="hint">Fills as the seeds come in.</p>`;
  if (sound.length) {
    const ts = [...new Set(rows.map((g) => g.times))].sort((x, y) => x - y), t0 = ts[0], t1 = ts.at(-1), v0 = Math.min(...sound.map((g) => g.lo || g.v)) / 1.3, v1 = Math.max(...sound.map((g) => Math.min(g.hi || g.v, g.v * 4))) * 1.3, X = (t) => L + 18 + (W - L - R - 100) * (t - t0) / (t1 - t0 || 1), Y = (v) => Tp + (H - B - Tp) * (1 - Math.log(Math.max(v0, Math.min(v1, v)) / v0) / Math.log(v1 / v0));
    let out = logTicks(v0, v1).filter((v) => String(v)[0] === "1").map((v) => `<path class="ax" d="M${L} ${Y(v)}H${W - R}"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${amount(v)}</text>`).join("") + `<path class="lawmark" d="M${X(1)} ${Tp - 4}V${H - B}"/><text x="${X(1) + 5}" y="${Tp + 5}">the coupled \u03b2</text>`, lastX = -99;
    for (const t of ts) if (X(t) - lastX > 28) { lastX = X(t); out += `<text x="${X(t)}" y="${H - B + 17}" text-anchor="middle">${t}</text>`; }
    sizes.forEach((n, i) => { const mine = rows.filter((g) => g.n === n).sort((x, y) => x.times - y.times), whole = mine.filter((g) => g.v && g.made === g.seeds), shade = `opacity:${(0.5 + 0.5 * i / Math.max(1, sizes.length - 1)).toFixed(2)}`, end = whole.at(-1) || mine.filter((g) => g.v).at(-1);
      if (whole.length > 1) out += `<path class="size" style="stroke:var(--k1);${shade}" d="M${whole.map((g) => `${X(g.times).toFixed(1)} ${Y(g.v).toFixed(1)}`).join("L")}"/>`;
      for (const g of mine) out += g.v ? `<path d="M${X(g.times)} ${Y(g.lo || g.v)}V${Y(g.hi || g.v)}" style="stroke:var(--k1);${shade}" stroke-width="1.5"/><circle class="pt" cx="${X(g.times)}" cy="${Y(g.v)}" r="5" style="${g.made === g.seeds ? "fill:var(--k1)" : "fill:var(--panel);stroke:var(--k1);stroke-width:2"};${shade}" data-tip="${tipOf(g, `N = ${n}, \u03b2 ${val(g.setting.beta)}`)}"/>` : `<path class="pt" d="M${X(g.times) - 4} ${H - B - 10 - 12 * i}l8 8m0 -8l-8 8" style="stroke:var(--bad)" stroke-width="2" data-tip="${tipOf(g, `N = ${n}, \u03b2 ${val(g.setting.beta)}`)}"/>`;
      if (end) out += `<text x="${X(end.times) + 10}" y="${Y(end.v) + 4}">N = ${big(n)}</text>`; });
    one = `<svg viewBox="0 0 ${W} ${H}" width="100%">${out}<text x="${(L + W - R) / 2}" y="${H - 3}" text-anchor="middle">times the coupled \u03b2 (hot to cold)</text></svg>${LEGEND}`;
  }
  const cool = q.compared.length ? `<div class="scroll"><table class="plain"><thead><tr><th></th><th>Profile</th>${q.compared.map((c) => `<th class="n">N = ${big(c.n)}</th>`).join("")}</tr></thead><tbody><tr><td></td><td><b>One temperature, the coupled \u03b2</b></td>${q.compared.map((c) => { const g = here(c.n); return `<td class="n" data-tip="${g ? tipOf(g, `N = ${c.n}, \u03b2 ${val(g.setting.beta)}`) : ""}">${g?.time ? `<b>${amount(T.by === "cpu" ? g.cpu : g.time)}</b><small> ${g.seeds} seeds</small>` : "\u2013"}</td>`; }).join("")}</tr>${Object.keys(PROFILE).map((name) => { const any = q.compared.map((c) => c.tried.find((p) => p.name === name)).find(Boolean); return `<tr><td>${any ? sketch(any.setting.plan) : ""}</td><td>${PROFILE[name]}</td>${q.compared.map((c) => { const p = c.tried.find((x) => x.name === name); return p ? `<td class="n" data-tip="${tipOf(p, tellPlan(p.setting.plan))}">${p.time ? amount(T.by === "cpu" ? p.cpu : p.time) : "\u2013"}<small> ${p.made === p.seeds ? `${p.seeds} seeds` : `${p.made} of ${p.seeds}`}${c.name === name ? ", the best" : ""}</small></td>` : `<td class="n">\u2013</td>`; }).join("")}</tr>`; }).join("")}</tbody></table></div><p class="foot">The same five profiles at every size, told by that size's coupled \u03b2 (0.9 to 1.15 times it) and by the time a sheet takes there. The best of them meets the coupled \u03b2 once more on fresh seeds; only that decides, in the lines above.</p>` : `<p class="hint">Comes after the single temperatures.</p>`;
  const ns = [64, 256, 1024, 4096], lo = 2.5, hi = 6, x = (n) => L + 14 + (W - L - R - 28) * Math.log(n / 64) / Math.log(64), y = (v) => Tp + (H - B - Tp) * (hi - v) / (hi - lo); let two = "";
  for (let v = 3; v <= hi; v++) two += `<path class="ax" d="M${L} ${y(v)}H${W - R}"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  two += `<path class="best" d="M${x(64)} ${y(line(64))}L${x(4096)} ${y(line(4096))}"/><path class="lawmark" d="M${L} ${y(q.law)}H${W - R}"/><text x="${W - R}" y="${y(q.law) + 14}" text-anchor="end">one \u03b2 for every size, ${q.law}</text>`;
  const melted = q.melting.length ? q.melting : [];
  if (melted.length > 1) two += `<path class="melt" d="M${melted.map((m) => `${x(m.n)} ${y(m.beta)}`).join("L")}"/>`;
  two += melted.map((m) => `<path d="M${x(m.n)} ${y(m.low)}V${y(m.high)}" class="melt"/><circle class="pt" cx="${x(m.n)}" cy="${y(m.beta)}" r="5" style="fill:var(--k1)" data-tip="A sheet of ${big(m.n)} nodes melts at \u03b2 ${m.beta}${m.seeds > 1 ? ` (${m.seeds} measurements, ${m.low} to ${m.high})` : ""}"/>`).join("") + ns.map((n) => `<text x="${x(n)}" y="${H - B + 17}" text-anchor="middle">${big(n)}</text>`).join("") + `<text x="${(L + W - R) / 2}" y="${H - 3}" text-anchor="middle">nodes</text>`;
  $("sz-plots").innerHTML = `<figure><figcaption><h3>A little warmer or colder</h3><span>${T.by === "cpu" ? "Processor time" : "Sweeps"} a sheet, against \u03b2 as a multiple of the coupled one.</span></figcaption>${one}</figure><figure><figcaption><h3>Cooling instead</h3><span>${T.by === "cpu" ? "Processor time" : "Sweeps"} a sheet.</span></figcaption>${cool}</figure>
    <figure><figcaption><h3>The coupling and the melting points</h3><span>${melted.length ? "Each point: the \u03b2 at which sheet and disordered state have the same free energy, measured here." : "The melting points are measured last."}</span></figcaption><svg viewBox="0 0 ${W} ${H}" width="100%">${two}</svg><p class="legend"><span><svg viewBox="0 0 14 14"><path d="M0 7H14" stroke="var(--k2)" stroke-width="3" stroke-dasharray="5 3"/></svg> the coupled \u03b2</span><span><svg viewBox="0 0 14 14"><path d="M0 7H14" stroke="var(--k1)" stroke-width="3"/></svg> melting: below it no sheet can form</span></p></figure>`;
  $("sz-by").innerHTML = [["sweeps", "Count sweeps"], ["cpu", "Count processor time"]].map(([k, w]) => `<button type="button" data-studyby="${k}" aria-pressed="${k === T.by}">${w}</button>`).join("");
}
const overlap = (p, r) => p.low == null || r.high == null || p.low <= r.high;

/* ---- how far each term can go */
function drawBreaking(t) {
  const rows = t.breaking || [];
  if (!rows.length) { $("st-breaking").innerHTML = `<p class="hint">Comes near the end: from the law as it is, one term at a time is moved until some seed no longer ends as a torus or Klein bottle.</p>`; return; }
  const W = Math.max(320, Math.min(1100, $("st-breaking").clientWidth || 900)), L = W < 520 ? 104 : 150, R = 20, H = 34, by = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20], lo = 0.04, hi = 25, x = (f) => L + (W - L - R) * Math.log(Math.max(lo, Math.min(hi, f)) / lo) / Math.log(hi / lo); let out = "", y = 12, said = "";
  const sizes = [...new Set(rows.map((r) => r.n))], bottom = 12 + Object.keys(TERM).length * (sizes.length * 20 + 18);
  out += by.map((f) => `<path class="ax" d="M${x(f)} 4V${bottom}"/><text x="${x(f)}" y="${bottom + 16}" text-anchor="middle">\u00d7${f}</text>`).join("") + `<path class="lawmark" d="M${x(1)} 0V${bottom}"/>`;
  for (const term of Object.keys(TERM)) {
    out += `<text x="0" y="${y + 13}" style="fill:var(--ink);font-weight:600">${W < 520 ? TERM[term].split(" ")[0] : TERM[term]}</text>`;
    for (const n of sizes) {
      const down = rows.find((r) => r.term === term && r.n === n && r.way < 0), up = rows.find((r) => r.term === term && r.n === n && r.way > 0), base = LAWIS[term], a = down.holds / base, b = up.holds / base, tip = (r, w) => `N = ${n}, ${w}: holds to ${val(r.holds)}${r.breaks != null ? `, breaks at ${val(r.breaks)}: it ${FAILS[r.how] || "does not"} (${percent(r.made, 1)} of the seeds made it)` : r.ended ? ", and that is as far as it was tried" : ", still looking"}`;
      out += `<text x="${L - 8}" y="${y + 13}" text-anchor="end">${n}</text><rect x="${x(a || lo)}" y="${y + 2}" width="${Math.max(4, x(b) - x(a || lo))}" height="13" rx="2" style="fill:var(--k1)" opacity="${n === 64 ? 1 : 0.6}" data-tip="${esc(tip(down, "down"))}. ${esc(tip(up, "up"))}."/>`;
      for (const r of [down, up]) if (r.breaks != null) { const cx = x(r.breaks / base || lo); out += `<path d="M${cx - 4} ${y + 4}l8 8m0 -8l-8 8" style="stroke:var(--bad)" stroke-width="2" data-tip="${esc(tip(r, r.way < 0 ? "down" : "up"))}"/><rect x="${cx - 8}" y="${y}" width="16" height="17" fill="transparent" data-tip="${esc(tip(r, r.way < 0 ? "down" : "up"))}"/>`; }
      y += 20;
    }
    y += 18;
  }
  const table = Object.keys(TERM).map((term) => `<tr><th scope="row">${TERM[term]}</th><td class="n">${val(LAWIS[term])}</td>${sizes.map((n) => [-1, 1].map((way) => { const r = rows.find((q) => q.term === term && q.n === n && q.way === way); return `<td data-tip="${r.how ? esc(HOW[r.how]) : ""}">${val(r.holds)}${r.breaks != null ? `, not ${val(r.breaks)}: ${SHORTLY[r.how] || ""}` : r.ended ? ", no end found" : " \u2026"}</td>`; }).join("")).join("")}</tr>`).join("");
  $("st-breaking").innerHTML = `<svg viewBox="0 0 ${W} ${bottom + 24}" width="100%">${out}</svg><p class="legend"><span><svg viewBox="0 0 14 14"><rect y="2" width="14" height="10" fill="var(--k1)"/></svg> every seed ends as a torus or Klein bottle</span><span><svg viewBox="0 0 14 14"><path d="M3 3l8 8m0-8l-8 8" stroke="var(--bad)" stroke-width="2"/></svg> no longer</span></p><div class="scroll"><table class="plain"><thead><tr><th>Term</th><th class="n">The law</th>${sizes.map((n) => `<th>N = ${n}: down to</th><th>up to</th>`).join("")}</tr></thead><tbody>${table}</tbody></table></div>`;
}
function drawMap(t) {
  const m = t.map; if (!m || !Object.values(m.terms).some((q) => q.rows.some((r) => r.some(Boolean)))) { $("st-map").innerHTML = `<p class="hint">Fills in whenever a core has nothing else to do.</p>`; return; }
  $("st-map").innerHTML = Object.entries(m.terms).map(([term, q]) => {
    const c = 36, h = 24, L = 52, W = L + m.betas.length * c + 8, H = q.values.length * h + 44, rows = [...q.rows].reverse(), values = [...q.values].reverse();
    let out = rows.map((r, i) => r.map((v, j) => { const tip = v ? `${term} ${val(values[i])}, ${heat(m.betas[j])}: ${v.seeds ? `${percent(v.share, 1)} of ${v.seeds} seeds end as a torus or Klein bottle${v.time && v.share ? `, after ${short(v.time)} sweeps` : ""}` : "it melts"}. ${v.how ? HOW[v.how] : ""}` : "not tried yet"; return `<rect x="${L + j * c + 1}" y="${i * h + 1}" width="${c - 2}" height="${h - 2}" style="fill:${v ? "var(--k1)" : "none"};stroke:${v ? "none" : "var(--line)"}" fill-opacity="${v ? (0.07 + 0.93 * v.share).toFixed(2) : 0}" data-tip="${esc(tip)}"/>${v && v.share === 0 ? `<text x="${L + (j + 0.5) * c}" y="${(i + 0.5) * h + 4}" text-anchor="middle" style="pointer-events:none;font-size:10.5px">${{ hot: "melts", cold: "too late", other: "other" }[v.how] || ""}</text>` : ""}`; }).join("") + `<text x="${L - 6}" y="${(i + 0.5) * h + 4}" text-anchor="end">${val(values[i])}</text>`).join("");
    out += m.betas.map((v, j) => `<text x="${L + (j + 0.5) * c}" y="${rows.length * h + 15}" text-anchor="middle">${val(v)}</text>`).join("") + `<text x="${(L + W) / 2}" y="${H - 4}" text-anchor="middle">\u03b2 (hot to cold)</text>`;
    return `<figure><figcaption><h3>${TERM[term]} against temperature</h3><span>The fuller the blue, the more of the seeds end as a torus or Klein bottle, at N = 64. The law is at ${val(LAWIS[term])} and \u03b2 4.</span></figcaption><svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:${W * 1.35}px">${out}</svg></figure>`;
  }).join("") + `<p class="hint">melts: a finished torus falls apart. too late: a finished torus lasts, but the seeds do not get there within the budget. other: they end below the energy of a torus, as something else.</p>`;
}

async function drawStudy() {
  let t; try { t = await ask("/api/study"); } catch (w) { if (w instanceof TypeError) throw w; $("st-said").textContent = w.message; return; }
  T.told = t; drawStudyHead(t.state);
  if (t.state.what === "size") { const mark = ["size", t.state.trials, t.state.stages.map((s) => s.is).join(), T.by, $("view-study").clientWidth].join(); if (T.drawn !== mark) { T.drawn = mark; drawBySize(t.size); } return; }
  if (!t.state.sizes.includes(T.n)) T.n = 64;
  const key = [t.state.trials, t.state.stages.filter((s) => s.is === "done").length, T.n, T.by, $("view-study").clientWidth, Object.keys(T.ways).length].join(); if (T.drawn === key) return; T.drawn = key;
  if (t.state.stages[2].is === "done" && !T.ways[T.n]) { T.ways[T.n] = []; ask(`/api/study/ways?n=${T.n}`).then((w) => { T.ways[T.n] = w.ways; T.drawn = null; }); }
  $("st-n").innerHTML = t.state.sizes.map((n) => `<button type="button" data-studyn="${n}" aria-pressed="${n === T.n}">N = ${n}</button>`).join(""); $("st-n").hidden = t.state.sizes.length < 2;
  $("st-by").innerHTML = [["sweeps", "Count sweeps"], ["cpu", "Count processor time"]].map(([k, w]) => `<button type="button" data-studyby="${k}" aria-pressed="${k === T.by}">${w}</button>`).join("");
  $("st-answerhead").textContent = t.state.over ? "The answer" : "The answer so far"; drawAnswer(t); drawTemperature(t); drawTerms(t); drawBreaking(t); drawMap(t);
}
document.addEventListener("click", (e) => { const b = e.target.closest("[data-studyn]"); if (b) { T.n = +b.dataset.studyn; T.drawn = null; drawStudy(); return; } const c = e.target.closest("[data-studyby]"); if (c) { T.by = c.dataset.studyby; T.drawn = null; drawStudy(); } });
