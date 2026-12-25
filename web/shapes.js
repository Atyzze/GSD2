"use strict";
/* One colour for each type of shape, the same everywhere. */
const OPEN = "no shape yet";
const kindOf = (name) => {
  if (!name || name === OPEN || name === "above the floor" || name === "still going") return 0;
  if (/pinched|no closed sheet/.test(name)) return 4;
  if (/tangle/.test(name)) return /one-sided/.test(name) ? 6 : 4;
  if (/ladder|sheet or tube|sheets or tubes/.test(name)) return 5;
  if (/cube/.test(name)) return 3;
  const torus = /tor(us|i)\b/.test(name), klein = /Klein/.test(name), one = /one-sided/.test(name), two = /two-sided/.test(name), many = /^\d+[ \u00d7]| \+ /.test(name);
  if ((torus && klein) || (one && two)) return 4;
  if (klein || one) return many ? 6 : 2;
  if (torus || two) return many ? 3 : 1;
  return 5;
};
const kindHue = (name) => `var(--k${kindOf(name)})`;
const label = (name) => (name === "floor, no closed sheet" ? "pinched sheet" : name === "settled, no closed sheet" ? "settled, no sheet" : (name || OPEN).replace(/^(\u03c7 = \S+), (\S+)$/, "$2 surface, $1"));

const MEANS = { "sheet or tube": "Two-sided, and it has not closed round on itself yet.", "one-sided tangle": "One-sided, but its Euler number fits no flat shape yet.", "two-sided tangle": "Two-sided, but its Euler number fits no flat shape yet.", "torn torus": "A torus once its last holes are closed, if nothing else changes.", "torn Klein bottle": "A Klein bottle once its last holes are closed, if nothing else changes.", [OPEN]: "Less than half of its nodes are right so far.", "pinched sheet": "Closed pieces that touch in single links, so not one surface." };

/* the page's colours as numbers, for the canvases */
const COLOURS = { ink: [0, 0, 0], rest: [0, 0, 0], bad: [0, 0, 0], back: [0, 0, 0], kinds: [], of: (name) => COLOURS.kinds[kindOf(name)] };
function readColours() {
  const style = getComputedStyle(document.documentElement), rgb = (name) => { const h = style.getPropertyValue(name).trim().replace("#", ""); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); };
  Object.assign(COLOURS, { ink: rgb("--ink"), rest: rgb("--rest"), bad: rgb("--bad"), back: rgb("--sunk"), kinds: [0, 1, 2, 3, 4, 5, 6].map((k) => rgb("--k" + k)) });
  for (const p of players) p.changed = true;
}
