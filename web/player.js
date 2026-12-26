"use strict";
/* The film of one run, played on one canvas: from the empty graph to where the run is now. There the links stand still and the drawing goes on until the shape has relaxed, then a rest of four seconds, and again. The graph is drawn in space by springs along its links and a push between all nodes.
   The last graph is laid out beforehand, and the more of its links are there, the more every node is drawn to its place in it, so the shape opens instead of ending in a tangle. Where a node sits is only drawing; which links there are is the run. */

const REST_SECONDS = 4, RELAX_MOST = 25, PULL = 6.3; /* seconds; seconds; a second, how fast nodes go to their place in the last graph once all of it is there */
const CALM = matchMedia("(prefers-reduced-motion: reduce)").matches;

const Film = {
  /* {n, frames: [{s: sweeps, e: energy a node, share, name, pieces, came: [a, b, a, b ...], went}]} */
  parse(buffer) {
    const v = new DataView(buffer), n = v.getUint32(4, true), frames = []; let at = 12;
    while (at + 24 <= buffer.byteLength) {
      const s = v.getFloat64(at, true), e = v.getFloat32(at + 8, true), share = v.getUint8(at + 12) / 255, letters = v.getUint8(at + 13), pieces = v.getUint16(at + 14, true), came = v.getUint32(at + 16, true), went = v.getUint32(at + 20, true);
      at += 24; const name = new TextDecoder().decode(new Uint8Array(buffer, at, letters)); at += letters;
      const a = new Uint16Array(buffer.slice(at, at + 4 * came)); at += 4 * came; const b = new Uint16Array(buffer.slice(at, at + 4 * went)); at += 4 * went;
      frames.push({ s, e, share, name, pieces, came: a, went: b });
    }
    return { n, frames };
  },
};

/* links as one number, a * WIDE + b with a < b */
const WIDE = 65536;
const linkOf = (a, b) => (a < b ? a * WIDE + b : b * WIDE + a);

function linksAfter(film) { const held = new Set(); for (const f of film.frames) { for (let i = 0; i < f.went.length; i += 2) held.delete(linkOf(f.went[i], f.went[i + 1])); for (let i = 0; i < f.came.length; i += 2) held.add(linkOf(f.came[i], f.came[i + 1])); } return held; }

function piecesOf(n, links) {
  const up = Int32Array.from({ length: n }, (_, i) => i), top = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; };
  for (const l of links) { const a = top(Math.floor(l / WIDE)), b = top(l % WIDE); if (a !== b) up[a] = b; }
  const held = new Map(); for (let i = 0; i < n; i++) { const t = top(i); if (!held.has(t)) held.set(t, []); held.get(t).push(i); }
  return [...held.values()].sort((a, b) => b.length - a.length);
}

/* one laid-out graph: positions that go to rest a few steps at a time */
class Layout {
  constructor(n, links) {
    this.n = n; this.links = links; this.rest = 1.7 / Math.sqrt(n); this.p = new Float32Array(3 * n); this.f = new Float32Array(3 * n); this.heat = 1; this.left = n <= 300 ? 340 : n <= 1100 ? 560 : 110;
    this.ends = new Uint16Array(2 * links.size); let i = 0; for (const l of links) { this.ends[i++] = Math.floor(l / WIDE); this.ends[i++] = l % WIDE; }
    const near = Array.from({ length: n }, () => []); for (let j = 0; j < i; j += 2) { near[this.ends[j]].push(this.ends[j + 1]); near[this.ends[j + 1]].push(this.ends[j]); }
    const pieces = piecesOf(n, links), radius = pieces.map((p) => Math.max(0.35, Math.sqrt(p.length))), wide = 1.15 * Math.sqrt(radius.reduce((a, r) => a + 4 * r * r, 0)); let x = 0, y = 0, high = 0, seed = 7;
    const chance = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647 - 0.5; };
    pieces.forEach((piece, at) => {
      const m = piece.length, r = radius[at]; let own = Float64Array.from({ length: 3 * m }, chance);
      if (m > 3) { /* every node to between itself and its neighbours, over and over: the slowest waves are left */
        const place = new Map(piece.map((node, k) => [node, k])), beside = piece.map((node) => near[node].map((o) => place.get(o)));
        for (let step = 0; step < 300; step++) {
          const next = new Float64Array(3 * m);
          for (let k = 0; k < m; k++) { const b = beside[k], d = Math.max(1, b.length); for (let c = 0; c < 3; c++) { let sum = 0; for (const o of b) sum += own[3 * o + c]; next[3 * k + c] = 0.5 * own[3 * k + c] + 0.5 * sum / d; } }
          own = next; if (step % 6 === 5) straighten(own, m);
        }
      }
      let most = 1e-9; for (const v of own) most = Math.max(most, Math.abs(v)); for (let k = 0; k < 3 * m; k++) own[k] *= r / most;
      let dx = 0, dy = 0; if (pieces.length > 1) { if (x + 2 * r > wide && x > 0) { x = 0; y += high * 1.1; high = 0; } dx = x + r; dy = y + r; x += 2.2 * r; high = Math.max(high, 2 * r); }
      piece.forEach((node, k) => { this.p[3 * node] = own[3 * k] + dx; this.p[3 * node + 1] = own[3 * k + 1] + dy; this.p[3 * node + 2] = own[3 * k + 2]; });
    });
    this.apart = pieces.length > 1 ? 0.03 : 0; centre(this.p, n); let most = 1e-9; for (const v of this.p) most = Math.max(most, Math.abs(v)); for (let k = 0; k < 3 * n; k++) this.p[k] /= most;
  }
  step(times) { while (times-- > 0 && this.left > 0) { this.left--; push(this.p, this.f, this.n, this.ends, this.ends.length, this.rest, this.apart, this.rest * 0.6 * this.heat, this.n <= 1100); this.heat *= this.n <= 300 ? 0.988 : this.n <= 1100 ? 0.992 : 0.98; } centre(this.p, this.n); }
  size() { let far = 0; for (let i = 0; i < this.n; i++) far = Math.max(far, Math.hypot(this.p[3 * i], this.p[3 * i + 1], this.p[3 * i + 2])); return far; }
}
function centre(p, n) { const m = [0, 0, 0]; for (let i = 0; i < 3 * n; i++) m[i % 3] += p[i] / n; for (let i = 0; i < 3 * n; i++) p[i] -= m[i % 3]; }
function straighten(own, m) { for (let c = 0; c < 3; c++) { let mean = 0; for (let k = 0; k < m; k++) mean += own[3 * k + c] / m; for (let k = 0; k < m; k++) own[3 * k + c] -= mean; for (let b = 0; b < c; b++) { let dot = 0; for (let k = 0; k < m; k++) dot += own[3 * k + c] * own[3 * k + b]; for (let k = 0; k < m; k++) own[3 * k + c] -= dot * own[3 * k + b]; } let long = 0; for (let k = 0; k < m; k++) long += own[3 * k + c] ** 2; long = Math.sqrt(long) + 1e-12; for (let k = 0; k < m; k++) own[3 * k + c] /= long; } }

const ALL_PAIRS = 420;
/* one step: every pair pushes (above ALL_PAIRS nodes a sample of them, unless `all` are asked for), every link pulls to its length, nobody moves further than `most` */
function push(p, f, n, ends, count, rest, apart, most, all = n <= ALL_PAIRS) {
  f.fill(0); const few = all ? 0 : 56, k = rest * rest * rest * (few ? n / few : 1) * 0.35, soft = rest * rest * 0.02;
  if (!few) {
    for (let i = 0, a = 0; i < n; i++, a += 3) { const px = p[a], py = p[a + 1], pz = p[a + 2]; let fx = 0, fy = 0, fz = 0; for (let j = i + 1, b = a + 3; j < n; j++, b += 3) { const x = px - p[b], y = py - p[b + 1], z = pz - p[b + 2], d = x * x + y * y + z * z + soft, w = k / (d * Math.sqrt(d)); fx += x * w; fy += y * w; fz += z * w; f[b] -= x * w; f[b + 1] -= y * w; f[b + 2] -= z * w; } f[a] += fx; f[a + 1] += fy; f[a + 2] += fz; }
  } else {
    const cap = k / (rest * rest * 4);
    for (let i = 0, a = 0; i < n; i++, a += 3) for (let t = 0; t < few; t++) { const b = 3 * ((Math.random() * n) | 0), x = p[a] - p[b], y = p[a + 1] - p[b + 1], z = p[a + 2] - p[b + 2], d = x * x + y * y + z * z + soft; if (d > rest * rest * 90) continue; const w = Math.min(cap / Math.sqrt(d), k / (d * Math.sqrt(d))); f[a] += x * w; f[a + 1] += y * w; f[a + 2] += z * w; }
  }
  for (let e = 0; e < count; e += 2) { const a = 3 * ends[e], b = 3 * ends[e + 1], x = p[b] - p[a], y = p[b + 1] - p[a + 1], z = p[b + 2] - p[a + 2], d = Math.sqrt(x * x + y * y + z * z) + 1e-9, w = 0.22 * (d - rest) / d; f[a] += x * w; f[a + 1] += y * w; f[a + 2] += z * w; f[b] -= x * w; f[b + 1] -= y * w; f[b + 2] -= z * w; }
  if (apart) for (let i = 0; i < 3 * n; i++) f[i] -= apart * p[i];
  for (let i = 0; i < 3 * n; i++) p[i] += f[i] > most ? most : f[i] < -most ? -most : f[i];
}

const goals = new Map(); /* the laid-out last graphs, shared by every canvas that shows the same one */
function goalOf(key, n, links) { let g = goals.get(key); if (!g) { g = new Layout(n, links); goals.set(key, g); if (goals.size > 90) goals.delete(goals.keys().next().value); } return g; }

const mixed = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const css = ([r, g, b], a = 1) => `rgba(${r | 0},${g | 0},${b | 0},${a})`;

const players = new Set(); let playersTurn = 0, soloPlayer = null;
function playAll(now) {
  requestAnimationFrame(playAll); if (document.hidden) return;
  if (soloPlayer) { soloPlayer.frame(now); return; }
  const seen = [...players].filter((p) => p.visible && p.canvas.isConnected), begun = performance.now(); let i = 0;
  while (i < seen.length) { seen[(playersTurn + i++) % seen.length].frame(now); if (performance.now() - begun > 14) break; }
  playersTurn = seen.length ? (playersTurn + i) % seen.length : 0;
}
requestAnimationFrame(playAll);
const sight = new IntersectionObserver((seen) => { for (const s of seen) if (s.target.player) s.target.player.visible = s.isIntersecting; }, { rootMargin: "80px" });

class Player {
  /* colours: {ink, rest, bad, of(name)} as [r, g, b]; onpress: a press that was no drag; ontick: after every drawn frame */
  constructor(canvas, colours, { zoom = false, onpress = null, ontick = null, faces = true } = {}) {
    Object.assign(this, { canvas, colours, onpress, ontick, faces, film: null, at: -1, playing: true, speed: 1, spin: !CALM, a: Math.random() * 6.28, b: 0.42, zoomed: 1, held: null, visible: true, links: new Map(), live: false, scale: 0, colour: null, last: 0, resting: 0, relaxing: 0, relaxed: false, pull: 0 });
    canvas.player = this; players.add(this); sight.observe(canvas);
    canvas.addEventListener("pointerdown", (e) => { this.held = { x: e.clientX, y: e.clientY, far: 0 }; canvas.setPointerCapture(e.pointerId); });
    canvas.addEventListener("pointermove", (e) => { if (!this.held) return; const dx = e.clientX - this.held.x, dy = e.clientY - this.held.y; this.held.far += Math.abs(dx) + Math.abs(dy); if (this.held.far < 4) return; this.a += dx * 0.01; this.b = Math.max(-1.55, Math.min(1.55, this.b + dy * 0.01)); this.held.x = e.clientX; this.held.y = e.clientY; });
    canvas.addEventListener("pointerup", () => { const far = this.held?.far ?? 9; this.held = null; if (far < 4) this.onpress?.(); }); canvas.addEventListener("pointercancel", () => { this.held = null; });
    if (zoom) canvas.addEventListener("wheel", (e) => { e.preventDefault(); this.zoomed = Math.max(0.4, Math.min(8, this.zoomed * Math.exp(-e.deltaY * 0.0012))); }, { passive: false });
  }
  drop() { players.delete(this); sight.unobserve(this.canvas); if (soloPlayer === this) soloPlayer = null; this.film = null; }
  /* a film, or a longer one of the same run */
  show(key, film, { k } = {}) {
    const same = this.key === key && this.film && this.film.n === film.n && this.film.frames.length > 2, still = CALM || film.frames.length < 3; this.key = key; /* a film of one or two frames is only the last graph so far */ this.k = k; this.film = film; this.n = film.n;
    const last = film.frames.length - 1; if (last < 0) return;
    this.whole = linksAfter(film); this.goal = goalOf(`${key}/${film.frames[last].s}/${this.whole.size}`, film.n, this.whole);
    if (!same) { this.p = new Float32Array(3 * film.n); this.f = new Float32Array(3 * film.n); this.links = new Map(); this.at = -1; this.time = 0; this.resting = 0; this.colour = null; this.scatter(); if (still) { this.jump(last); this.settleNow(); } }
    else { this.jump(Math.min(this.at, last), true); }
  }
  scatter() { const r = Math.max(0.6, this.goal.size() * 0.9); for (let i = 0; i < this.n; i++) { const u = Math.random() * 2 - 1, t = Math.random() * 6.283, d = r * Math.cbrt(Math.random()), q = Math.sqrt(1 - u * u); this.p[3 * i] = d * q * Math.cos(t); this.p[3 * i + 1] = d * u; this.p[3 * i + 2] = d * q * Math.sin(t); } }
  settleNow() { this.goal.step(this.n <= ALL_PAIRS ? 400 : 40); this.p.set(this.goal.p); }
  get length() { return this.film ? this.film.frames.length : 0; }
  get lasts() { return Math.max(7, Math.min(17, this.length / 18)); }
  /* the links as they are after frame `to` */
  jump(to, again = false) {
    const fr = this.film.frames, born = performance.now();
    if (again) { const held = new Set(); for (let i = 0; i <= to; i++) this.apply(fr[i], held, null, false); for (const l of this.links.keys()) if (!held.has(l)) this.links.delete(l); for (const l of held) if (!this.links.has(l)) this.links.set(l, 0); }
    else if (to === -1) this.links.clear();
    else if (to > this.at) for (let i = this.at + 1; i <= to; i++) this.apply(fr[i], this.links, born, false);
    else for (let i = this.at; i > to; i--) this.apply(fr[i], this.links, 0, true);
    this.at = to; this.changed = true;
  }
  apply(f, held, born, back) { const off = back ? f.came : f.went, on = back ? f.went : f.came; for (let i = 0; i < off.length; i += 2) held.delete(linkOf(off[i], off[i + 1])); for (let i = 0; i < on.length; i += 2) { const l = linkOf(on[i], on[i + 1]); if (held instanceof Map) { if (!held.has(l)) held.set(l, born); } else held.add(l); } }
  seek(share) { this.live = false; this.time = Math.max(0, Math.min(1, share)) * this.lasts; this.resting = 0; this.jump(Math.round(this.time / this.lasts * (this.length - 1))); }
  /* the graph of this moment, told by the server */
  now(flat, sweeps, name, share) {
    if (!this.film) return; const held = new Set(), born = performance.now(); for (let i = 0; i < flat.length; i += 2) held.add(linkOf(flat[i], flat[i + 1]));
    for (const l of this.links.keys()) if (!held.has(l)) this.links.delete(l); for (const l of held) if (!this.links.has(l)) this.links.set(l, born);
    this.changed = true; this.moment = { s: sweeps, name, share };
  }
  /* a run watched live has ended: its last graph, from where the nodes are now */
  land() { this.live = false; this.moment = null; this.jump(this.length - 1, true); this.time = this.lasts; this.resting = this.relaxing = this.pull = 0; this.relaxed = false; }
  goLive(on) { if (on === this.live) return; this.live = on; if (on) { this.jump(this.length - 1); this.moment = null; } else { this.time = 0; this.resting = 0; this.jump(-1); this.scatter(); this.scale = 0; } }

  frame(now) {
    const dt = Math.min(0.1, (now - (this.last || now)) / 1000); this.last = now; if (!this.film || !this.length) { this.clear(); return; }
    if (!this.live && this.playing && this.length > 2) {
      if (this.at < this.length - 1) { this.time += dt * this.speed; const to = Math.min(this.length - 1, Math.floor(this.time / this.lasts * (this.length - 1))); if (to > this.at) this.jump(to); }
      else if ((this.relaxed || this.relaxing > RELAX_MOST) && (this.resting += dt) > REST_SECONDS) { this.resting = 0; this.time = 0; this.jump(-1); this.scatter(); this.scale = 0; }
    }
    if (this.changed) this.look();
    this.move(dt); if (this.spin && !this.held) this.a += 0.28 * dt; this.draw(now); this.ontick?.(this);
  }
  /* what follows from the links: their ends, the squares, who has the right degree, how much of the last graph is there */
  look() {
    this.changed = false; const m = this.links.size, n = this.n; if (!this.ends || this.ends.length < 2 * m) this.ends = new Uint16Array(2 * m + 512);
    const near = Array.from({ length: n }, () => []); let i = 0, there = 0;
    for (const l of this.links.keys()) { const a = Math.floor(l / WIDE), b = l % WIDE; this.ends[i++] = a; this.ends[i++] = b; near[a].push(b); near[b].push(a); if (this.whole.has(l)) there++; }
    this.count = i; this.there = this.whole.size ? there / Math.max(this.whole.size, m) : 0; this.off = near.map((x) => this.k != null && x.length !== this.k); this.squares = [];
    if (this.faces && n <= 1100 * (soloPlayer === this ? 4 : 1)) for (let a = 0; a < n; a++) { const x = near[a]; if (x.length > 12) continue; for (let p = 0; p < x.length; p++) for (let q = p + 1; q < x.length; q++) { const b = x[p], d = x[q]; if (b < a || d < a || near[b].includes(d)) continue; for (const c of near[b]) if (c > a && near[c].includes(d) && !x.includes(c)) this.squares.push(a, b, c, d); } } /* each once, from its lowest node */
    const f = this.live && this.moment ? this.moment : this.film.frames[Math.max(0, this.at)], want = mixed(this.colours.rest, f?.name ? this.colours.of(f.name) : this.colours.rest, f?.name ? 0.35 + 0.65 * Math.min(1, (f.share ?? 0) * 1.1) : 0); this.want = want; this.told = f;
  }
  move(dt) {
    const n = this.n, rest = this.goal.rest; if (this.goal.left > 0 && !this.live) this.goal.step(n <= 120 ? 12 : n <= ALL_PAIRS ? 4 : 2);
    const times = n <= 120 ? 3 : n <= ALL_PAIRS ? 2 : 1, ended = !this.live && this.at === this.length - 1;
    /* at the last graph the own push fades and the pull grows, from what they were: the shape opens in some seconds, without a jerk, and comes to a full rest */
    if (ended) { this.relaxing += dt; this.pull = Math.max(0.6, this.pull) + (PULL - Math.max(0.6, this.pull)) * (1 - Math.exp(-dt / 1.6)); } else { this.relaxing = 0; this.relaxed = false; this.pull = this.live ? 0 : PULL * this.there ** 3; }
    const own = ended ? 0.3 * Math.max(0, 1 - this.relaxing / 2.5) ** 2 : 0.3; if (own > 0) for (let t = 0; t < times; t++) push(this.p, this.f, n, this.ends, this.count || 0, rest, this.count ? 0.012 : 0.02, rest * own);
    if (this.pull > 0.006) { const p = this.p, q = this.goal.p, g = 1 - Math.exp(-this.pull * dt); let far = 0; for (let i = 0; i < 3 * n; i++) { const d = q[i] - p[i]; far += d * d; p[i] += g * d; } if (ended && !this.goal.left && Math.sqrt(far / n) < 0.03 * rest) this.relaxed = true; }
    centre(this.p, n); if (this.want) this.colour = this.colour ? mixed(this.colour, this.want, 0.08) : this.want;
  }
  clear() { const c = this.canvas, r = Math.min(2, devicePixelRatio || 1), w = c.clientWidth, h = c.clientHeight; if (!w) return null; if (c.width !== Math.round(w * r) || c.height !== Math.round(h * r)) { c.width = Math.round(w * r); c.height = Math.round(h * r); } const x = c.getContext("2d"); x.setTransform(r, 0, 0, r, 0, 0); x.clearRect(0, 0, w, h); return [x, w, h]; }
  draw(now) {
    const got = this.clear(); if (!got) return; const [x, w, h] = got, { p, n } = this; let far = 0;
    if (!this.X || this.X.length < n) { this.X = new Float32Array(n); this.Y = new Float32Array(n); this.Z = new Float32Array(n); }
    const size = new Float32Array(n); for (let i = 0; i < n; i++) size[i] = Math.hypot(p[3 * i], p[3 * i + 1], p[3 * i + 2]); far = size.slice().sort()[Math.floor((this.there > 0.9 ? 1 : 0.985) * (n - 1))] * 1.04 + 1e-6; /* all of a shape that is nearly there; a stray node may leave the picture before */
    const want = 0.47 * Math.min(w, h) / far; this.scale = this.scale ? this.scale + 0.06 * (want - this.scale) : want;
    const s = this.scale * this.zoomed, ca = Math.cos(this.a), sa = Math.sin(this.a), cb = Math.cos(this.b), sb = Math.sin(this.b), { X, Y, Z } = this;
    for (let i = 0; i < n; i++) { const px = p[3 * i], py = p[3 * i + 1], pz = p[3 * i + 2], u = px * ca + pz * sa, v = -px * sa + pz * ca, d = (py * sb + v * cb) / far, near = 1 + 0.16 * d; X[i] = w / 2 + u * s * near; Y[i] = h / 2 + (py * cb - v * sb) * s * near; Z[i] = d; }
    const main = this.colour || this.colours.rest, small = Math.min(w, h) < 330, q = this.squares || [];
    if (q.length) { /* the squares, far ones first, lighter where they face the eye */
      const at = []; for (let i = 0; i < q.length; i += 4) at.push([Z[q[i]] + Z[q[i + 1]] + Z[q[i + 2]] + Z[q[i + 3]], i]); at.sort((a, b) => a[0] - b[0]);
      const shades = Array.from({ length: 10 }, (_, i) => css(mixed(this.colours.back, main, 0.18 + 0.075 * i), 1));
      x.globalAlpha = n > 300 ? 0.56 : 0.5;
      for (const [z, i] of at) { const a = q[i], b = q[i + 1], c = q[i + 2], d = q[i + 3], ux = X[c] - X[a], uy = Y[c] - Y[a], vx = X[d] - X[b], vy = Y[d] - Y[b], area = Math.abs(ux * vy - uy * vx) / 2, flat = Math.min(1, area / (s * s * this.goal.rest ** 2 * 1.1 + 1e-6)); x.fillStyle = shades[Math.min(9, Math.floor(flat * 6 + (z / 4 + 1) * 1.9))]; x.beginPath(); x.moveTo(X[a], Y[a]); x.lineTo(X[b], Y[b]); x.lineTo(X[c], Y[c]); x.lineTo(X[d], Y[d]); x.fill(); }
      x.globalAlpha = 1;
    }
    const bands = 5, lots = Array.from({ length: bands }, () => []), fresh = [], line = (n > 1100 ? 0.55 : n > 300 ? 0.85 : 1.45) * (small ? 0.85 : 1); let e = 0;
    for (const [, born] of this.links) { const a = this.ends[e++], b = this.ends[e++]; if (born && now - born < 420) fresh.push(a, b); else lots[Math.max(0, Math.min(bands - 1, Math.floor(((Z[a] + Z[b]) / 2 + 1) / 2 * bands)))].push(a, b); }
    x.lineWidth = line; x.strokeStyle = css(main); lots.forEach((lot, i) => { x.globalAlpha = 0.2 + 0.8 * (i / (bands - 1)) ** 1.2; x.beginPath(); for (let j = 0; j < lot.length; j += 2) { x.moveTo(X[lot[j]], Y[lot[j]]); x.lineTo(X[lot[j + 1]], Y[lot[j + 1]]); } x.stroke(); });
    if (fresh.length) { x.globalAlpha = 0.85; x.strokeStyle = css(mixed(main, this.colours.ink, 0.6)); x.lineWidth = line * 1.25; x.beginPath(); for (let j = 0; j < fresh.length; j += 2) { x.moveTo(X[fresh[j]], Y[fresh[j]]); x.lineTo(X[fresh[j + 1]], Y[fresh[j + 1]]); } x.stroke(); }
    const most = n <= 1100 || soloPlayer === this; if (most) { /* nodes; the few of a wrong degree stand out once most are right */
      const share = this.told?.share ?? 0, r = (n > 1100 ? 0.8 : n > 300 ? 1.2 : 2.1) * (small ? 0.72 : 1);
      for (const wrong of [false, true]) { const loud = wrong && share > 0.4; x.fillStyle = css(loud ? this.colours.bad : this.colours.ink); for (let i = 0; i < n; i++) if ((this.off ? this.off[i] : true) === wrong) { x.globalAlpha = (0.35 + 0.65 * (Z[i] + 1) / 2) * (wrong && !loud ? 0.55 : 1); x.beginPath(); x.arc(X[i], Y[i], loud ? r * 1.6 : r, 0, 6.3); x.fill(); } }
    }
    x.globalAlpha = 1;
  }
}
