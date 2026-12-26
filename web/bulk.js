"use strict";
/* The runs by law and size, on the Run page: choose laws, sizes or single cells, then pause all their runs, let them go on or stop them, at once. */
const B = { chosen: new Set(), cells: new Map(), laid: "", asking: null, busy: false };
const keyOf = (law, n) => `${law}:${n}`;
const inLine = (c) => (c ? c.queued + c.running : 0), leftOf = (c) => (c ? c.queued + c.running + c.paused : 0);

function drawBulk() {
  const st = S.state, held = new Map(st.line.map((c) => [keyOf(c.law, c.n), c])), laws = st.laws.filter((l) => !l.own || st.line.some((c) => c.law === l.id && leftOf(c) + c.done)), sizes = [...new Set([...st.rungs, ...st.line.filter((c) => leftOf(c) && laws.some((l) => l.id === c.law)).map((c) => c.n)])].sort((a, b) => a - b), laid = laws.map((l) => l.id + l.name).join() + sizes;
  B.held = held; B.laws = laws; B.sizes = sizes; for (const key of B.chosen) if (!leftOf(held.get(key))) B.chosen.delete(key);
  if (B.laid !== laid) { /* the table stands as long as its laws and sizes do, so that no press is lost to a redraw */
    B.laid = laid;
    $("bulk").innerHTML = `<table class="bulktable"><thead><tr><th><button type="button" data-pick="*:*">All runs</button></th>${sizes.map((n) => `<th><button type="button" data-pick="*:${n}">N = ${big(n)}</button></th>`).join("")}</tr></thead><tbody>${laws.map((l) => `<tr><th scope="row"><button type="button" data-pick="${esc(l.id)}:*">${esc(l.name)}</button></th>${sizes.map((n) => `<td><button type="button" data-pick="${esc(keyOf(l.id, n))}" aria-label="${esc(l.name)} at N = ${big(n)}"><span></span></button></td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }
  for (const b of $("bulk").querySelectorAll("button")) {
    const keys = keysOf(b.dataset.pick); b.disabled = !keys.length || !D.admin; b.setAttribute("aria-pressed", keys.length > 0 && keys.every((key) => B.chosen.has(key)));
    if (b.firstElementChild) { const html = cellSaid(held.get(b.dataset.pick)); if (b.said !== html) { b.said = html; b.firstElementChild.innerHTML = html; } }
  }
  drawBulkActs();
}
/* the cells that a press on this button means: those with runs that have not ended */
function keysOf(pick) { const at = pick.lastIndexOf(":"), law = pick.slice(0, at), n = pick.slice(at + 1); return B.laws.filter((l) => law === "*" || l.id === law).flatMap((l) => B.sizes.filter((s) => n === "*" || String(s) === n).map((s) => keyOf(l.id, s))).filter((key) => leftOf(B.held.get(key))); }
function cellSaid(c) {
  const left = leftOf(c); if (!left) return `<b class="none">${c?.done ? `${big(c.done)} ended` : "no runs"}</b>`;
  const line = inLine(c), parts = [c.running ? `<em class="s-slot">${big(c.running)} running</em>` : "", line && c.paused ? `<em class="s-paused">${big(c.paused)} paused</em>` : "", c.done ? `${big(c.done)} ended` : ""].filter(Boolean).join(", ");
  return `<b>${line ? `${big(line)} to go` : `<em class="s-paused">${big(c.paused)} paused</em>`}</b><small>${parts || "none ended"}</small>`;
}
const runsSaid = (k) => `${big(k)} run${k === 1 ? "" : "s"}`;
/* the choice in words: whole laws by their name, else with their sizes */
function choiceSaid(keys) {
  const all = keysOf("*:*"); if (keys.length === all.length && B.laws.length > 1) return "every law at every size";
  const by = B.laws.map((l) => [l, B.sizes.filter((n) => keys.includes(keyOf(l.id, n)))]).filter(([, sizes]) => sizes.length), whole = ([l, sizes]) => sizes.length === keysOf(`${l.id}:*`).length;
  return by.map((one) => (whole(one) && one[1].length > 1 ? one[0].name : `${one[0].name} at N = ${one[1].map(big).join(", ")}`)).join("; ");
}
function drawBulkActs() {
  const keys = [...B.chosen], sum = (of) => keys.reduce((k, key) => k + of(B.held.get(key)), 0), pause = sum(inLine), go = sum((c) => c.paused), stop = sum(leftOf), box = $("bulkdo");
  box.classList.toggle("asking", !!B.asking);
  const html = B.asking ? `<p>${B.asking.said}</p><button type="button" class="go small" data-bulk="sure">Stop ${runsSaid(B.asking.runs)}</button><button type="button" data-bulk="keep">Keep them</button>`
    : keys.length ? `${pause ? `<button type="button" data-bulk="pause">Pause ${runsSaid(pause)}</button>` : ""}${go ? `<button type="button" data-bulk="go">Go on with ${runsSaid(go)}</button>` : ""}<button type="button" data-bulk="stop">Stop ${runsSaid(stop)}</button><span>${esc(choiceSaid(keys))}</span>`
      : `<span>${keysOf("*:*").length ? "Press a law, a size or a cell to choose its runs. Press more to add them." : "No runs wait."}</span>`;
  if (box.said !== html) { const held = document.activeElement?.dataset?.bulk; box.said = html; box.innerHTML = html; if (held) box.querySelector(`[data-bulk="${held}"]:not(:disabled)`)?.focus(); }
}
$("bulk").addEventListener("click", (e) => {
  const b = e.target.closest("[data-pick]"); if (!b) return; const keys = keysOf(b.dataset.pick), on = keys.every((key) => B.chosen.has(key));
  for (const key of keys) if (on) B.chosen.delete(key); else B.chosen.add(key);
  B.asking = null; $("bulksaid").textContent = ""; drawBulk();
});
$("bulkdo").addEventListener("click", async (e) => {
  const what = e.target.closest("[data-bulk]")?.dataset.bulk, said = $("bulksaid"); if (!what || B.busy) return;
  if (what === "keep") { B.asking = null; drawBulkActs(); return; }
  B.busy = true; said.className = "said"; said.textContent = "";
  try {
    if (what === "stop") {
      const keys = [...B.chosen], q = await ask(`/api/line?cells=${encodeURIComponent(keys)}`), name = esc(choiceSaid(keys));
      B.asking = { keys, name, runs: q.runs, said: `Stop ${runsSaid(q.runs)} of ${name}? ${q.begun ? `${q.begun === 1 ? "One has" : `${big(q.begun)} have`} begun: the ${span(q.seconds)} spent on ${q.begun === 1 ? "it" : "them"} would be lost. ` : "None has begun. "}Runs that have ended stay.` }; drawBulkActs(); $("bulkdo").querySelector("[data-bulk=sure]").focus();
    } else {
      const sure = what === "sure", keys = sure ? B.asking.keys : [...B.chosen], name = sure ? B.asking.name : esc(choiceSaid(keys)), cells = keys.map((key) => { const at = key.lastIndexOf(":"); return [key.slice(0, at), +key.slice(at + 1)]; });
      const { runs: moved } = await ask("/api/line", { do: sure ? "stop" : what, cells }); B.asking = null; if (sure) B.chosen.clear();
      said.innerHTML = `${sure ? "Stopped" : what === "pause" ? "Paused" : "Back in line:"} ${runsSaid(moved)} of ${name}.${what === "go" && S.state.paused ? " The whole queue is paused, so they wait until you press Go on at the top." : ""}`; S.seen = ""; await look();
    }
  } catch (w) { B.asking = null; said.className = "said wrong"; said.textContent = w.message; drawBulkActs(); } finally { B.busy = false; }
});
