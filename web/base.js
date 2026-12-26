"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const big = (x) => Number(x).toLocaleString("en-US", { maximumFractionDigits: 0 });
const short = (x) => { if (!x) return "0"; for (const [v, s] of [[1e12, " T"], [1e9, " G"], [1e6, " M"], [1e3, " k"]]) if (x >= v) return +(x / v).toPrecision(3) + s; return +Number(x).toPrecision(3) + ""; };
const span = (s) => { if (s == null) return "?"; if (s < 1) return s.toFixed(2) + " s"; if (s < 60) return s.toFixed(s < 10 ? 1 : 0) + " s"; if (s < 5400) return Math.round(s / 60) + " min"; return (s / 3600).toFixed(1) + " h"; };
const clock = (s) => { const t = Math.floor(s), two = (v) => String(v).padStart(2, "0"); return t < 60 ? `${t} s` : t < 3600 ? `${Math.floor(t / 60)} min ${two(t % 60)} s` : `${big(Math.floor(t / 3600))} h ${two(Math.floor(t / 60) % 60)} min`; }; /* a time that is running */
const num = (x, d = 2) => (x == null ? "\u2013" : Number(x).toFixed(d).replace("-", "\u2212"));
const REFUSED = { NO_SCALING_WINDOW: "too small to read", EXPONENTIAL_GROWTH: "grows exponentially", GROWTH_UNDECIDED: "growth undecided", WINDOW_TOO_SHORT: "window too short", WALK_SATURATED: "walk fills the graph" };
const refusal = (r) => REFUSED[r] || (r || "refused").toLowerCase().replaceAll("_", " ");
const SLOTS = { d3: "var(--d3)", d4n: "var(--d4)", d5: "var(--d5)", d6: "var(--d6)" };
const hue = (id) => SLOTS[id] || "var(--own)";
const store = { get(k, d) { try { return localStorage.getItem("gsdlab-" + k) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem("gsdlab-" + k, v); } catch { /* a private window */ } } };
const S = { state: null, summary: null, race: null, law: "d4n", n: 64, engine: "auto", start: "empty", measure: "floor", seen: "", curves: null, form: false, raceLaw: "d4n", picked: null };

/* the token of who may change the lab, kept by this browser; read each time, so that every tab has the newest */
const keyRing = { held: "", key() { return store.get("admin", "") || this.held; }, keep(key) { this.held = key; store.set("admin", key); }, drop(key) { if (this.held === key) this.held = ""; if (store.get("admin", "") === key) store.set("admin", ""); } };
/* the lab's own address, whatever path a site has put the page under */
const here = (path) => path.replace(/^\/+/, "");
async function ask(path, body) {
  const key = keyRing.key(), headers = key ? { "X-GSD-Admin": key } : {}, given = body === undefined ? { headers } : { method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const answer = await fetch(here(path), given); let found;
  try { found = await answer.json(); } catch { throw new TypeError("the lab does not answer"); } /* what stands before it did, or nothing */
  if (!answer.ok) { if (answer.status === 403 && path !== "/api/enter" && D.admin) whoAmI("This browser is signed in no more: the lab has been started again."); throw Object.assign(new Error(found.error || answer.statusText), { code: answer.status }); }
  return found;
}

/* the hint that follows the pointer */
const tip = $("tip");
document.addEventListener("pointermove", (e) => {
  const on = e.target.closest?.("[data-tip]");
  if (!on || on.closest(".law-badge")) { tip.hidden = true; return; } /* the law card has balloons of its own */
  const home = on.closest("dialog") || document.body; if (tip.parentNode !== home) home.append(tip); /* an open dialog lies above all else */
  tip.textContent = on.dataset.tip; tip.hidden = false;
  const w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = Math.min(innerWidth - w - 8, e.clientX + 14) + "px";
  tip.style.top = (e.clientY + h + 24 > innerHeight ? e.clientY - h - 12 : e.clientY + 16) + "px";
});

