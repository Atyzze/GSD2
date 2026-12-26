"use strict";
/* What stands beside every law, wherever it is shown: its hash as the card writes it, which leads to the Custom tab, and the buttons that give it seeds, stop it and delete it. */
const FIRST_LAW = "d4n"; /* always there, on top of the grid */
const hashOf = (l) => inFour(l.card.law), isNamed = (l) => !l.name.includes("~"), lawSaid = (l) => (isNamed(l) ? `${hashOf(l)}, ${l.name}` : hashOf(l)), lawAt = (id) => S.state.laws.find((l) => l.id === id);
const heatIn = (l) => { if (l.card.spec.dynamics.zero_temperature) return "frozen"; const all = l.betas ? Object.values(l.betas) : [l.beta]; return `\u03b2 ${all[0]}${all.length > 1 ? ` to ${all.at(-1)}` : ""}`; };
const hashLink = (l) => `<a class="lawhash" data-lawopen="${esc(l.card.law)}" href="#${D.admin ? "custom" : "law"}=${esc(l.card.law)}" data-tip="${D.admin ? "Open it on the Custom tab. Any change there makes another law, with its own hash and its own seeds; this one stays." : "Its card and its seeds"}"><code>${hashOf(l)}</code></a>`;
const runsOf = (id) => S.state.line.filter((c) => c.law === id).reduce((a, c) => ({ open: a.open + c.queued + c.running, paused: a.paused + c.paused, all: a.all + allOf(c) }), { open: 0, paused: 0, all: 0 });
function lawActs(l, seeds = true) {
  if (!D.admin) return ""; const r = runsOf(l.id), sure = S.sure?.id === l.id ? S.sure : null, button = (what, said, more = "") => `<button type="button" data-lawdo="${what}" data-of="${esc(l.id)}"${more}>${said}</button>`;
  if (sure) return `<span class="lawacts sure">${sure.stays ? "Delete its" : "Delete it with its"} ${runsSaid(sure.runs)}${sure.seconds >= 1 ? ` (${span(sure.seconds)} of work)` : ""}?${sure.stays ? " The law itself stays." : ""}<span>${button("yes", "Delete", ' class="danger"')}${button("no", "Keep")}</span></span>`;
  return `<span class="lawacts">${seeds ? button("seeds", r.all ? "Seeds" : "Add seeds") : ""}${r.open ? button("stop", "Stop") : r.paused ? button("go", "Resume") : ""}${l.id === FIRST_LAW && !r.all ? "" : button("ask", "Delete")}</span>`;
}
function tellLaws() { S.seen = ""; S.at = 0; return look().then(() => { if (view() === "compare" && S.summary) drawMatrix(); }); }
async function doLaw(what, id) {
  try {
    if (what === "seeds") { pickLaw(id); location.hash = "run"; return; }
    if (what === "stop" || what === "go") { if (what === "go" && S.state.paused) await ask("/api/stop", { what: "go" }); await ask("/api/line", { do: what === "go" ? "go" : "pause", law: id }); }
    if (what === "no") S.sure = null;
    if (what === "ask") { const f = await ask("/api/law/drop", { id }); if (f.runs) S.sure = f; else what = "yes"; }
    if (what === "yes") { await ask("/api/law/drop", { id, sure: true }); S.sure = null; if (S.law === id && id !== FIRST_LAW) { S.law = FIRST_LAW; store.set("law", FIRST_LAW); S.n = S.state.rungs[0]; } S.picked = null; S.plotted = ""; }
  } catch (w) { S.sure = null; const p = $("lawsaid"); p.textContent = w.message; setTimeout(() => { p.textContent = ""; }, 8000); }
  await tellLaws();
}
document.addEventListener("click", (e) => {
  const open = e.target.closest("[data-lawopen]"), act = e.target.closest("[data-lawdo]");
  if (open && D.admin) { C.asked = ""; if (location.hash.slice(1) === `custom=${open.dataset.lawopen}`) turn(); } /* the law as it is, whatever was changed on the card since it was last opened */
  if (act) doLaw(act.dataset.lawdo, act.dataset.of);
});
/* a part of the page that is drawn anew would take a press away that is under way */
const pressed = { on: false, late: null };
addEventListener("pointerdown", () => { pressed.on = true; }, true);
for (const over of ["pointerup", "pointercancel", "blur"]) addEventListener(over, () => setTimeout(() => { pressed.on = false; const late = pressed.late; pressed.late = null; late?.(); }, 0), true);
const unlessPressed = (draw) => { if (pressed.on) pressed.late = draw; else draw(); };
