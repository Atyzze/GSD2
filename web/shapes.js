"use strict";
/* What a graph is, in the classes and the colours of GSD's law card (ENDS in web/card/law_badge.js): one surface that has a name, another closed sheet, a flat space of three dimensions, several sheets apart, or no closed sheet.
   The card has none for a graph that is not done; those are pale here. tools/check_outcomes.py holds the two against each other. */
const OPEN = "no shape yet", CLASSES = ["open", "torus", "Klein bottle", "sphere", "projective plane", "other", "space", "apart", "none", "tube", "one-sided", "two-sided"], CLASS_SAID = { other: "other closed sheet", space: "flat 3D space", apart: "several sheets", none: "no closed sheet" };
function classOf(name) {
  if (!name || name === OPEN || name === "above the floor" || name === "still going") return "open";
  const whole = name.replaceAll("torn ", ""); if (["torus", "Klein bottle", "sphere", "projective plane"].includes(whole)) return whole;
  if (/tangle/.test(whole)) return /one-sided/.test(whole) ? "one-sided" : "two-sided";
  if (/sheets? or tubes?/.test(whole)) return "tube";
  if (/^3-torus$|flat 3D spaces?$/.test(whole)) return "space";
  if (/^\d+ (tori|Klein bottles|spheres|projective planes|cubes|(one|two)-sided surfaces|\u03c7 = .*)$| \+ |^cubes$/.test(whole)) return "apart";
  return /^\u03c7 = \S+, \S+$|^(one|two)-sided surface$/.test(whole) ? "other" : "none";
}
const kindOf = (name) => CLASSES.indexOf(classOf(name)), kindHue = (name) => `var(--s${kindOf(name)})`;
/* the ends of many runs by their class, in the card's order; a class that holds one name only goes by that name */
function byClass(ends) {
  const held = new Map(); for (const [end, runs, thin = 0] of ends) { const c = end === "still going" ? end : classOf(end); if (!held.has(c)) held.set(c, []); held.get(c).push([end, runs, thin]); }
  const place = (c) => (c === "still going" ? 99 : c === "open" ? 98 : CLASSES.indexOf(c));
  return [...held].map(([c, of]) => ({ class: c, name: of[0][0], said: of.length > 1 && CLASS_SAID[c] || label(of[0][0]), runs: of.reduce((k, [, runs]) => k + runs, 0), thin: of.reduce((k, [, , thin]) => k + thin, 0) })).sort((x, y) => place(x.class) - place(y.class));
}
const label = (name) => (name === "floor, no closed sheet" ? "pinched sheet" : name === "settled, no closed sheet" ? "settled, no sheet" : (name || OPEN).replace(/^(\u03c7 = \S+), (\S+)$/, "$2 surface, $1"));

const MEANS = { "sheet or tube": "Two-sided, and it has not closed round on itself yet.", "one-sided tangle": "One-sided, but its Euler number fits no flat shape yet.", "two-sided tangle": "Two-sided, but its Euler number fits no flat shape yet.", "torn torus": "A torus once its last holes are closed, if nothing else changes.", "torn Klein bottle": "A Klein bottle once its last holes are closed, if nothing else changes.", [OPEN]: "Less than half of its nodes are right so far.", "pinched sheet": "Closed pieces that touch in single links, so not one surface." };

/* the page's colours as numbers, for the canvases */
const COLOURS = { ink: [0, 0, 0], rest: [0, 0, 0], bad: [0, 0, 0], back: [0, 0, 0], kinds: [], of: (name) => COLOURS.kinds[kindOf(name)] };
function readColours() {
  const style = getComputedStyle(document.documentElement), rgb = (name) => { const h = style.getPropertyValue(name).trim().replace("#", ""); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); };
  Object.assign(COLOURS, { ink: rgb("--ink"), rest: rgb("--rest"), bad: rgb("--bad"), back: rgb("--sunk"), kinds: CLASSES.map((_, k) => rgb("--s" + k)) });
  for (const p of players) p.changed = true;
}

/* an energy above the lowest, as a height over the level line, on a log scale: the highest is `top`, the least one step of the energy, 1 in the whole graph. No log scale reaches the lowest energy itself, so the line lies a little under that step, and only what is there touches it. */
const UNDER = 0.13, THERE = 1e-5; /* the share of the height that lies under the last step; a node, less than what the curves are rounded to */
const heightOf = (above, n, top, high) => (above < THERE ? 0 : high * (UNDER + (1 - UNDER) * Math.min(1, Math.log(Math.max(1, above * n)) / Math.log(Math.max(10, top * n)))));
const decadesOf = (n, top) => { const out = []; for (let p = Math.ceil(-Math.log10(n)); 10 ** p <= top; p++) out.push(+(10 ** p).toPrecision(1)); return out; };

/* what an ended graph is made of: [what it is, nodes, steps round, how long], the largest piece first (lab/pieces.py) */
const THIN_SAID = "Drawn thin: its largest piece is more than four times as long as it is round, so the probes read it as a line.";
const measuresOf = (made) => { const by = ([, , round, long]) => (round ? `${round} \u00d7 ${Math.round(long)}` : ""); return !made?.length ? "" : made.length === 1 ? by(made[0]) : made.map((one) => [one[0] === "Klein bottle" ? "Klein" : one[0], one[1], by(one) && `(${by(one)})`].filter(Boolean).join(" ")).join(" + "); };
const wholeOf = (made) => made.map((one) => `a ${one.is.startsWith("\u03c7") ? `surface with ${one.is}` : one.is} of ${big(one.nodes)} nodes${one.round ? `, ${one.round} steps round and ${num(one.long, 1)} long${one.thin ? ": thin" : ""}` : ""}`).join("; ");
