"use strict";
/* The Custom Hamiltonian tab: GSD's own law card (web/card/, copied unchanged), opened on the known degree-4 law, with every part of it to be set. The card and its
   editor are GSD's; here is what goes around them: where a law comes from, what the lab says of it, and the press that runs it. */
const CARD_OPS = [["edge_count"], ["degree_anchor", 1], ["degree_anchor_abs", 1], ["degree_square_sum"], ["degree_cube_sum"], ["degree_fourth_sum"], ["degree_neighbor_gradient"], ["wedge_count"], ["triangle_count"], ["triangle_edge_overlap"], ["square_count"], ["induced_square_count"], ["square_edge_overlap"], ["ollivier_curvature"]];
const CARD_RULES = {
  operators: CARD_OPS.map(([op, anchored]) => ({ op, params: anchored ? { k: [1, 64] } : {} })), scales: ["one", "log_N", "inv_log_N", "inv_N", "inv_sqrt_N", "power"], beta_scales: ["one", "plus_log_N", "power", "log_N", "inv_log_N", "inv_sqrt_N", "inv_N"],
  limits: { c0: 1000, power: [-2, 2], rise: 100, beta: 100, locality: 1 },
};
window.GSD_SYSTEM = { route: (to) => { const law = to.split(/[=/]/).at(-1); return `#${to.startsWith("/custom") ? "custom" : "law"}=${law}`; }, classOf: () => null };
const C = { draft: null, base: null, from: "", look: null, turn: 0, timer: null, card: null, stale: true, kept: "", drawn: "", busy: false };
const copyOf = (x) => JSON.parse(JSON.stringify(x));
const byHash = (hash) => S.state?.laws.find((l) => l.card.law === hash), anyByHash = (hash) => byHash(hash) || S.state?.examples.find((l) => l.card.law === hash);
const inFour = (hash) => window.GSD_BADGE.inFour(hash);

/* what the seeds of a law ended as, in the words the card has for it */
function seenOf(law) {
  const cells = (S.summary?.cells || []).filter((c) => c.law === law.id && c.runs), sizes = cells.map((c) => ({ n: c.n, kinds: c.ends.filter(([end]) => end !== "still going").map(([end, runs]) => ({ kind: ["apart", "none", "open", "space"].includes(classOf(end)) ? classOf(end).replace("open", "none") : "closed", name: label(end), starts: { [S.start]: runs } })) }));
  return { ran: { ended: Object.fromEntries(cells.map((c) => [c.n, c.runs])), under_way: (S.summary?.cells || []).some((c) => c.law === law.id && (c.asked || c.going)) ? 1 : 0, from_the_grid: S.start === "square" ? cells.reduce((sum, c) => sum + c.runs, 0) : 0 }, surfaces: { sizes } };
}
function tellCards() { if (S.state && S.summary) window.GSD_BADGE.tellAll(Object.fromEntries(S.state.laws.map((l) => [l.card.law, seenOf(l)]))); }
const cardOf = (law) => window.GSD_BADGE.html(law.card.spec, { law: law.card.law });

/* the law on the card */
function putOnCard(spec, from, name = "") {
  C.base = copyOf(spec); C.draft = copyOf(spec); C.from = from; C.look = null; C.stale = true; $("c-name").value = C.given = name;
  if (!C.card) C.card = window.GSD_BADGE.edit($("c-card"), { spec: () => C.draft, was: () => C.base, rules: () => CARD_RULES, name: () => ({ law: C.look?.law || "", stale: C.stale || !C.look?.law }), changed: lookAtCard });
  C.card.draw(); lookAtCard(); fillFrom();
}
function lookAtCard() {
  C.stale = true; clearTimeout(C.timer); const mine = ++C.turn; $("c-go").disabled = true;
  C.timer = setTimeout(async () => {
    let found; try { found = await ask("/api/law/look", { spec: C.draft }); } catch (w) { found = { problems: [w.message] }; }
    if (mine !== C.turn) return;
    if (C.given && [C.given, ""].includes($("c-name").value)) $("c-name").value = found.law === C.from ? C.given : ""; /* a changed law is another one, and its name is not that of the first */
    C.look = found; C.stale = false; const here = found.law && byHash(found.law);
    if (found.law) window.GSD_BADGE.tellAll({ [found.law]: here ? seenOf(here) : { ran: { ended: {}, under_way: 0 } } });
    C.card.draw(); drawLook(); countCustom();
  }, 160);
}
function drawLook() {
  const q = C.look; if (!q) return;
  if (q.problems.length) { $("c-look").innerHTML = `<p class="said wrong">Not a law yet: ${esc(q.problems.join("; "))}.</p>`; return; }
  const here = byHash(q.law), sizes = Object.keys(q.betas).map(Number), warm = q.melts ? sizes.filter((n) => q.melts[n] > q.betas[n]) : [], floors = Object.values(q.floors), known = floors.every((v) => v != null);
  const rows = q.frozen ? "" : `<div class="scroll"><table class="plain bysize"><thead><tr><th></th>${sizes.map((n) => `<th class="n">N = ${big(n)}</th>`).join("")}</tr></thead><tbody><tr><th scope="row">\u03b2 of a run</th>${sizes.map((n) => `<td class="n"><b>${+q.betas[n].toPrecision(4)}</b></td>`).join("")}</tr><tr><th scope="row">temperature</th>${sizes.map((n) => `<td class="n">${+(1 / q.betas[n]).toPrecision(3)}</td>`).join("")}</tr>${q.melts ? `<tr><th scope="row">a sheet melts below \u03b2</th>${sizes.map((n) => `<td class="n${q.melts[n] > q.betas[n] ? " bad" : ""}">${q.melts[n]}</td>`).join("")}</tr>` : ""}${known && q.floor == null ? `<tr><th scope="row">lowest energy a node</th>${sizes.map((n) => `<td class="n">${num(q.floors[n], 3)}</td>`).join("")}</tr>` : ""}</tbody></table></div>`;
  $("c-look").innerHTML = `<p>${here ? `This is <a href="#law=${esc(q.law)}"><code>${hashOf(here)}</code></a>${isNamed(here) ? `, ${esc(here.name)}` : ""}, which is in the grid already. Any change makes another law, with its own hash and its own seeds.` : "Not in the grid yet."} ${known ? `${q.floor != null ? `No graph goes below ${num(q.floor, Number.isInteger(q.floor) ? 0 : 3)} a node under it, and a run` : "A run"} ends the moment it gets ${q.floor != null ? "there" : "to the lowest energy a graph of its size can have"}.` : "Its lowest energy is not known, so its runs end by GSD\u2019s own rule: when they have settled."}${warm.length ? ` <span class="bad">Too warm for N = ${warm.map(big).join(" and ")}: a sheet of that size melts. Let \u03b2 follow N on the thermometer.</span>` : ""}</p>${rows}`;
}

/* where it comes from */
function fillFrom() {
  const st = S.state; if (!st) return; const ids = st.laws.map((l) => l.id + l.name).join() + C.from; const others = st.examples.filter((l) => !byHash(l.card.law)), option = (l) => `<option value="${esc(l.card.law)}" ${l.card.law === C.from ? "selected" : ""}>${esc(lawSaid(l))}</option>`; if (C.kept === ids) return; C.kept = ids;
  $("c-from").innerHTML = `${st.laws.map(option).join("")}${others.length ? `<optgroup label="Not in the grid">${others.map(option).join("")}</optgroup>` : ""}${anyByHash(C.from) ? "" : `<option value="" selected>${esc(C.from)}</option>`}`;
}
function lawsIn(found) {
  const one = (x) => [x, x?.spec, x?.candidate, x?.candidate?.spec].find((y) => y && Array.isArray(y.terms) && y.dynamics && typeof y.dynamics === "object"), whole = one(found);
  const rows = whole ? [{ spec: whole, name: found.label || found.name || "" }] : (Array.isArray(found) ? found : found?.laws || []).map((row) => ({ spec: one(row), name: row?.label || row?.name || "" }));
  return rows.filter((row) => row.spec).map((row) => ({ name: String(row.name || ""), spec: { dsl_version: 1, init: "empty", terms: row.spec.terms.map((t) => ({ op: t.op, params: t.params || {}, coeff: { scale: "one", ...t.coeff } })), dynamics: row.spec.dynamics } }));
}
$("c-from").onchange = (e) => { const law = anyByHash(e.target.value); if (law) putOnCard(law.card.spec, law.card.law, isNamed(law) ? law.name : ""); };
$("c-was").onclick = () => { C.draft = copyOf(C.base); C.card.draw(); lookAtCard(); };
$("c-open").onclick = () => $("c-file").click();
$("c-file").onchange = async (e) => {
  const file = e.target.files[0], said = $("c-told"); e.target.value = ""; if (!file) return; said.className = "said"; said.textContent = "";
  try { const [first, ...rest] = lawsIn(JSON.parse(await file.text())); if (!first) throw new Error("it holds no law: a law has terms and dynamics"); putOnCard(first.spec, file.name, /^[0-9a-f~]+$/.test(first.name) ? "" : first.name); if (rest.length) said.textContent = `${file.name} holds ${rest.length + 1} laws. The first is on the card.`; }
  catch (w) { said.className = "said wrong"; said.textContent = `${file.name}: ${w.message}`; }
};

/* the press that keeps and runs it */
function countCustom() { const ready = C.look && !C.stale && !C.look.problems.length, there = !!C.look?.here; $("c-go").disabled = C.busy || !ready; $("c-go").textContent = there ? "Set its seeds" : "Add it and set its seeds"; $("c-keep").disabled = C.busy || !ready || there; }
async function keepCustom(go) {
  const said = $("c-told"); said.className = "said"; C.busy = true; countCustom();
  try {
    const kept = await ask("/api/law/keep", { spec: C.draft, name: $("c-name").value });
    S.seen = ""; await look(); const law = S.state.laws.find((l) => l.id === kept.id); if (law) { C.from = law.card.law; C.base = copyOf(C.draft); }
    said.innerHTML = law ? `${kept.new ? "Added to the grid" : "It is in the grid already"}, as <a href="#law=${esc(law.card.law)}"><code>${hashOf(law)}</code></a>.` : ""; lookAtCard();
    if (go && law) { pickLaw(law.id); location.hash = "run"; }
  } catch (w) { said.className = "said wrong"; said.textContent = w.message; } finally { C.busy = false; countCustom(); }
}
$("c-ask").addEventListener("input", countCustom);
$("c-ask").addEventListener("submit", (e) => { e.preventDefault(); keepCustom(true); });
$("c-keep").onclick = () => keepCustom(false);

/* the laws in the grid */
function drawOwn() {
  const row = (l) => { const cells = S.summary.cells.filter((c) => c.law === l.id && c.asked).sort((a, b) => a.n - b.n);
    return `<article class="ownlaw">${cardOf(l)}<div><h3>${hashLink(l)}</h3><p class="hint">${isNamed(l) ? `${esc(l.name)}: ` : ""}${esc(l.formula)}, ${esc(heatOf(l))}</p>${cells.length ? `<ul>${cells.map((c) => `<li><button type="button" class="link" data-go="${esc(l.card.law)}" data-n="${c.n}">N = ${big(c.n)}</button> ${c.runs ? `${big(c.runs)} of ${big(c.asked)} seeds ended${l.floor != null ? `, ${big(c.reached)} at the lowest energy` : ""}: ${byClass(c.ends.filter(([end]) => end !== "still going")).slice(0, 3).map((one) => `${esc(one.said)} ${one.runs}`).join(", ")}` : `${big(c.asked)} seeds${c.going ? `, ${big(c.going)} on their way` : " waiting"}`}</li>`).join("")}</ul>` : `<p class="hint">No seeds yet.</p>`}${lawActs(l)}</div></article>`; };
  const html = S.state.laws.map(row).join(""); if (C.drawn === html) return; unlessPressed(() => { C.drawn = html; $("c-own").innerHTML = html; tellCards(); });
}
$("c-own").addEventListener("click", (e) => { const { go, n } = e.target.dataset, law = go && byHash(go); if (law) { choose(law.id, +n); location.hash = "compare"; } });

/* a line of betas found on the Optimizations tab, put on the control's card */
function lineOnCard(beta, r) { const control = S.state.laws.find((l) => l.control), spec = copyOf(control.card.spec); spec.dynamics.beta = +beta.toPrecision(5); spec.dynamics.beta_scale = { scale: "plus_log_N", r: +r.toPrecision(4) }; C.asked = "custom"; location.hash = "custom"; putOnCard(spec, "the coupling under Optimizations"); }

function drawCustom() {
  const st = S.state, wanted = location.hash.slice(1).split("=")[1] || "";
  if (!C.draft || (wanted && C.asked !== location.hash)) { C.asked = location.hash; const law = anyByHash(wanted) || lawAt(FIRST_LAW); putOnCard(law.card.spec, law.card.law, isNamed(law) ? law.name : ""); }
  fillFrom(); if (S.summary) drawOwn();
}
