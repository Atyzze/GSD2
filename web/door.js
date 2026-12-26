"use strict";
/* Who looks at the page. A visitor sees everything there is to see and none of what changes the lab; who runs it signs in, by the admin link of this start, by the way in
   that the lab opened this browser with, or by the passphrase. Hiding is only for the eye: the server refuses every change that comes without the token. */
const D = { admin: false, passphrase: false, began: null, asking: false };

/* #admin=token, #once=a way in that works once, #snek=passphrase (as on GSD's pages): taken out of the address before anything else is done with it */
async function comeIn() {
  const [, way, given] = /^#(admin|once|snek)=(.+)$/.exec(location.hash) || []; if (!way) return false;
  history.replaceState(null, "", location.pathname + location.search); let refused = "";
  if (way === "admin") keyRing.keep(given); else try { await signIn(way === "once" ? { once: given } : { passphrase: decodeURIComponent(given) }); } catch (w) { refused = w.message; }
  await whoAmI(way === "admin" ? "That admin link is of an earlier start: every start writes a new one." : refused); return true;
}
async function signIn(given) {
  for (let turn = 0; ; turn++) try { keyRing.keep((await ask("/api/enter", given)).token); return; } catch (w) { if (w.code !== 429 || turn > 20) throw w; await new Promise((go) => setTimeout(go, 200 + 300 * Math.random())); }
}
async function whoAmI(ifNot = "") {
  if (D.asking) return; D.asking = true; const shown = keyRing.key();
  try { const a = await ask("/api/access"); D.passphrase = a.passphrase; if (shown && !a.admin) keyRing.drop(shown); tellWho(a.admin); if (ifNot && !a.admin) openDoor(ifNot); }
  catch { /* the lab does not answer; the page asks again when it does */ } finally { D.asking = false; }
}
function tellWho(admin) {
  const other = D.admin !== admin; D.admin = admin; document.documentElement.dataset.who = admin ? "admin" : "visitor";
  $("who").textContent = admin ? "Sign out" : "Sign in"; $("who").dataset.tip = admin ? "This browser may change the lab" : "For who runs this lab"; $("who").hidden = false;
  if (other && S.state) { S.seen = ""; turn(); }
}
const sentence = (said) => (said ? said[0].toUpperCase() + said.slice(1).replace(/\.?$/, ".") : "");
function openDoor(said = "") {
  $("doorsaid").textContent = sentence(said); $("doorform").hidden = !D.passphrase; $("doorbox").showModal(); if (D.passphrase) $("doorphrase").focus();
}
$("who").onclick = () => { if (D.admin) { keyRing.drop(keyRing.key()); tellWho(false); } else openDoor(); };
$("doorclose").onclick = () => $("doorbox").close();
$("doorbox").addEventListener("close", () => { $("doorphrase").value = ""; });
$("doorform").addEventListener("submit", async (e) => {
  e.preventDefault(); const said = $("doorsaid"), go = $("doorgo"); go.disabled = true; said.textContent = "";
  try { await signIn({ passphrase: $("doorphrase").value }); await whoAmI(); if (D.admin) $("doorbox").close(); } catch (w) { said.textContent = sentence(w.message); } finally { go.disabled = false; }
});
addEventListener("storage", (e) => { if (e.key === null || e.key.endsWith("-admin")) whoAmI(); }); /* another tab signed in or out */
