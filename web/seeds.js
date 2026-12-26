"use strict";
/* The grid on top of the Run page: choose a law, and set how many of its seeds run at each size, from the empty graph and from a random one. A number that is raised asks for more
   seeds, one that is lowered drops the last of those that have not ended. Under it everything can be stopped and resumed. */
const Q = { laid: "", edits: new Map(), asking: null, busy: false, held: new Map() };
const STEP = 10, SETTLES = 700, MOST = 10000, FIRST_FILL = 50; /* seeds a press; ms after the last press; seeds a cell; seeds a cell for a law that has none */
const FROM_START = { empty: "from empty", random: "from random", both: "empty and random" };
const runsSaid = (k) => `${big(k)} run${k === 1 ? "" : "s"}`;
const openOf = (c) => (c ? c.queued + c.running + c.paused : 0), allOf = (c) => (c ? c.done + openOf(c) : 0);
const cellAt = (start, n) => Q.held.get(`${start}:${n}`);
const hashOf = (l) => inFour(l.card.law);

function drawGrid() {
  const st = S.state, law = st.laws.find((l) => l.id === S.law) || st.laws[0], mine = st.line.filter((c) => c.law === law.id), select = $("s-law");
  Q.held = new Map(mine.filter((c) => c.own).map((c) => [`${c.start}:${c.n}`, c]));
  const options = st.laws.map((l) => `<option value="${esc(l.id)}">${esc(l.name.includes("~") ? hashOf(l) : `${l.name}, ${hashOf(l)}`)}</option>`).join("") + (D.admin ? `<option value="+">Write a law of your own \u2026</option>` : "");
  if (select.told !== options) { select.told = options; select.innerHTML = options; } if (document.activeElement !== select) select.value = law.id;
  $("s-said").textContent = `${law.formula}, ${heatOf(law)}`;
  const starts = ["empty", "random", ...st.starts.filter((s) => s !== "empty" && s !== "random" && mine.some((c) => c.own && c.start === s && allOf(c)))], sizes = [...new Set([...st.rungs, ...mine.filter((c) => c.own && allOf(c)).map((c) => c.n)])].sort((a, b) => a - b), laid = [law.id, starts, sizes, D.admin].join("/");
  if (Q.laid !== laid) { /* it stands as long as its rows and columns do, so that no press and no typing is lost to a redraw */
    Q.laid = laid; Q.asking = null; for (const e of Q.edits.values()) clearTimeout(e.timer); Q.edits.clear(); tellGrid("");
    $("s-grid").innerHTML = `<table class="seedgrid"><thead><tr><th>Seeds</th>${sizes.map((n) => `<th>N = ${big(n)}</th>`).join("")}</tr></thead><tbody>${starts.map((s) => `<tr><th scope="row">${FROM_START[s] || `from ${s}`}<small>${s === "random" ? `each its own graph, 0 to ${Math.min(30, 2 * (law.k || 4))} links a node` : s === "empty" ? "no links at all" : "a finished lattice"}</small></th>${sizes.map((n) => `<td data-cell="${s}:${n}"><div class="step"><input type="text" inputmode="numeric" autocomplete="off" aria-label="Seeds ${FROM_START[s] || s} at N = ${big(n)}" ${D.admin ? "" : "disabled"}><span class="keeper"><button type="button" data-by="1" tabindex="-1" aria-label="${STEP} more">\u25b2</button><button type="button" data-by="-1" tabindex="-1" aria-label="${STEP} fewer">\u25bc</button></span></div><small></small></td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }
  for (const td of $("s-grid").querySelectorAll("[data-cell]")) {
    const c = Q.held.get(td.dataset.cell), input = td.querySelector("input"), edit = Q.edits.get(td.dataset.cell), others = mine.filter((o) => !o.own && `${o.start}:${o.n}` === td.dataset.cell).reduce((k, o) => k + allOf(o), 0);
    if (!edit && document.activeElement !== input) input.value = big(allOf(c)); td.classList.toggle("changed", !!edit);
    const parts = c ? [c.running ? `<em class="s-slot">${big(c.running)} running</em>` : "", c.queued ? `${big(c.queued)} waiting` : "", c.paused ? `<em class="s-paused">${big(c.paused)} paused</em>` : "", c.done ? `${big(c.done)} ended` : ""].filter(Boolean) : []; if (others) parts.push(`${big(others)} more with other engines`);
    const html = parts.join(", ") || "none"; if (td.said !== html) { td.said = html; td.querySelector(":scope > small").innerHTML = html; }
  }
  const all = [...Q.held.values()], paused = all.reduce((k, c) => k + c.paused, 0), open = all.reduce((k, c) => k + c.queued + c.running, 0), hold = $("s-hold");
  hold.hidden = !paused && !open; hold.textContent = paused ? "Resume this law" : "Pause this law"; hold.dataset.go = paused ? "go" : "pause";
  $("s-stop").disabled = st.paused && !st.running.length; $("s-resume").disabled = !st.paused && !st.counts.paused;
  $("s-fill").hidden = !D.admin || mine.some(allOf); $("s-fill").textContent = `Start ${FIRST_FILL} from each at every size`;
}
function tellGrid(said, wrong = false) { const p = $("s-note"); p.className = `said keeper${wrong ? " wrong" : ""}`; if (typeof said === "string") p.textContent = said; else p.replaceChildren(...said); }
function pickLaw(id) { S.law = id; const sizes = S.state.line.filter((c) => c.law === id && allOf(c)).map((c) => c.n); S.n = Math.min(...(sizes.length ? sizes : S.state.rungs)); S.picked = null; S.plotted = ""; store.set("law", id); }

/* one number set: what is told of it, and the question first where runs that have begun would go */
const whereSaid = (start, n) => `${FROM_START[start] || `from ${start}`} at N = ${big(n)}`;
async function setSeeds(cell, seeds, sure = false) {
  const at = cell.lastIndexOf(":"), start = cell.slice(0, at), n = +cell.slice(at + 1), law = S.law; Q.busy = true;
  try {
    const f = await ask("/api/seeds", { law, n, start, seeds, sure });
    if (f.would_drop) {
      const yes = Object.assign(document.createElement("button"), { type: "button", textContent: `Drop ${runsSaid(f.would_drop)}` }), no = Object.assign(document.createElement("button"), { type: "button", textContent: "Keep them" }); yes.className = "go small";
      yes.onclick = () => { Q.asking = null; setSeeds(cell, seeds, true); }; no.onclick = () => { Q.asking = null; Q.edits.delete(cell); tellGrid(""); drawGrid(); };
      Q.asking = cell; tellGrid([`${big(seeds)} seeds ${whereSaid(start, n)} drops ${runsSaid(f.would_drop)}. ${f.begun === 1 ? "One has" : `${big(f.begun)} have`} begun, and the ${span(f.seconds)} spent on ${f.begun === 1 ? "it" : "them"} would be lost. `, yes, " ", no]); return;
    }
    Q.edits.delete(cell); const kept = seeds < f.ended ? ` ${big(f.ended)} have ended already, and those stay.` : "";
    tellGrid(f.asked ? `${runsSaid(f.asked)} more ${whereSaid(start, n)}.${S.state.paused ? " Everything is stopped, so they wait until you resume." : ""}` : f.dropped ? `Dropped ${runsSaid(f.dropped)} ${whereSaid(start, n)}.${kept}` : kept.trim()); S.seen = "";
  } catch (w) { Q.edits.delete(cell); tellGrid(w.message, true); } finally { Q.busy = false; }
  await look(); if (S.state && view() === "run") drawGrid();
}
function edit(cell, value, wait) {
  const before = Q.edits.get(cell); clearTimeout(before?.timer); if (Q.asking) { Q.asking = null; tellGrid(""); }
  const seeds = Math.max(0, Math.min(MOST, value)), input = $("s-grid").querySelector(`[data-cell="${cell}"] input`); input.value = big(seeds);
  if (seeds === allOf(Q.held.get(cell))) { Q.edits.delete(cell); drawGrid(); return; }
  Q.edits.set(cell, { seeds, timer: setTimeout(() => setSeeds(cell, seeds), wait) }); drawGrid();
}
const numberIn = (cell) => Q.edits.get(cell)?.seeds ?? allOf(Q.held.get(cell)), stepped = (v, by) => (by > 0 ? Math.floor(v / STEP) * STEP + STEP : Math.ceil(v / STEP) * STEP - STEP);
$("s-grid").addEventListener("click", (e) => { const b = e.target.closest("[data-by]"); if (!b) return; const cell = b.closest("[data-cell]").dataset.cell; edit(cell, stepped(numberIn(cell), +b.dataset.by), SETTLES); });
$("s-grid").addEventListener("keydown", (e) => {
  const cell = e.target.closest("[data-cell]")?.dataset.cell; if (!cell || e.target.tagName !== "INPUT") return;
  if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); const typed = whole(e.target.value); edit(cell, stepped(Number.isNaN(typed) ? numberIn(cell) : typed, e.key === "ArrowUp" ? 1 : -1), SETTLES); }
  else if (e.key === "Enter") { e.preventDefault(); e.target.blur(); } else if (e.key === "Escape") { const c = Q.edits.get(cell); clearTimeout(c?.timer); Q.edits.delete(cell); e.target.value = big(allOf(Q.held.get(cell))); e.target.blur(); }
});
$("s-grid").addEventListener("focusin", (e) => { if (e.target.tagName === "INPUT") e.target.select(); });
$("s-grid").addEventListener("change", (e) => { const cell = e.target.closest("[data-cell]").dataset.cell, typed = whole(e.target.value); if (Number.isNaN(typed)) { e.target.value = big(numberIn(cell)); return; } edit(cell, typed, 0); });
$("s-law").onchange = (e) => { if (e.target.value === "+") { e.target.value = S.law; location.hash = "custom"; return; } pickLaw(e.target.value); e.target.blur(); drawGrid(); };
$("s-hold").onclick = async (e) => { const go = e.target.dataset.go, cells = [...new Set([...Q.held.values()].map((c) => c.n))].map((n) => [S.law, n]); try { const f = await ask("/api/line", { do: go, cells }); tellGrid(`${go === "go" ? "Resumed" : "Paused"} ${runsSaid(f.runs)} of this law.`); S.seen = ""; } catch (w) { tellGrid(w.message, true); } await look(); };
$("s-fill").onclick = async (e) => { e.target.disabled = true; try { const f = await ask("/api/start", { laws: [S.law], sizes: S.state.rungs, seeds: FIRST_FILL, start: "both" }); tellGrid(`${runsSaid(f.asked)} asked for, the smallest graphs first.${S.state.paused ? " Everything is stopped, so they wait until you resume." : ""}`); S.seen = ""; } catch (w) { tellGrid(w.message, true); } finally { e.target.disabled = false; } await look(); };
/* everything, whatever its law */
async function stopAll() { await ask("/api/stop", { what: "pause" }); tellGrid("Everything is stopped, each run saved at its move. Resume all goes on from there."); await look(); }
async function resumeAll() { await ask("/api/stop", { what: "go" }); await ask("/api/line", { do: "go", all: true }); tellGrid(""); await look(); }
$("s-stop").onclick = stopAll; $("s-resume").onclick = resumeAll;
