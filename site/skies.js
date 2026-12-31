// The landscapes and icons of the app, drawn in the browser.
// Ported from app/sky.blood and app/badge.blood. When one changes, change the other.

const sin = Math.sin, decay = (x) => Math.exp(-x);
const unit = (x) => Math.min(Math.max(x, 0), 1);
const raised = (x, by) => (x <= 0 ? 0 : x ** by);
const ink = (hex) => [hex >> 16 & 255, hex >> 8 & 255, hex & 255];
const toward = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);

// The place of a dot in an 8 by 8 ordered dither, between 0 and 1.
const DITHER = Array.from({ length: 64 }, (_, i) => {
  let n = 0;
  for (let b = 0; b < 3; b++) {
    const p = i % 8 >> b & 1, q = (i >> 3) >> b & 1;
    n = n * 4 + (p ^ q) * 2 + q;
  }
  return (n + .5) / 64;
});
const threshold = (x, y) => DITHER[y % 8 * 8 + x % 8];

const stepOf = (stops, at, th) => {
  const last = stops.length - 1;
  return ink(stops[Math.floor(Math.min(Math.max(unit(at) * last + (th - .5) * .9 + .5, 0), last))]);
};

export const hill = (base, amp, freq, phase, color, top, low, depth) => ({ base, amp, freq, phase, color, top, low, depth });
const CORAL = [hill(.60, .055, 5.2, .4, 0xF3B48E, .62, .16, 120), hill(.72, .05, 6.4, 2.3, 0xEE9A6C, .70, .18, 110), hill(.86, .05, 4.1, 4.4, 0xE4764A, .85, .22, 130)];
const GROVE = [hill(.58, .05, 4.3, 1.4, 0xB9CFAF, .62, .16, 120), hill(.71, .055, 5.6, 3.6, 0x8DB08C, .72, .18, 110), hill(.86, .045, 4.8, .2, 0x5B8A6C, .88, .22, 130)];

// `fade` is how far down they start to thin out, and `glow` how far the light reaches.
// Each returns [red, green, blue, alpha], or nothing where the ground shows.
export const hills = (layers, sunX, sunY, sunR, sun, fade = 1, glow = 74) => (s) => {
  const { u, v, th, w, h, k, cell } = s, r = sunR * k, ring = Math.max(5 * k, cell * 1.3);
  const d = Math.hypot((u - sunX) * w, (v - sunY) * h);
  let on = (d < r ? 1 : d < r + ring ? 0 : .55 * decay((d - r - ring) / (glow * k))) > th, color = sun;
  for (const l of layers) {
    const ridge = l.base + l.amp * (.55 * sin(u * l.freq + l.phase) + .28 * sin(u * l.freq * 2.3 + l.phase * 1.7) + .12 * sin(u * l.freq * 5.1 + l.phase * .6)) + .006 * sin(u * 60 + l.phase);
    const q = (v - ridge) * h;
    if (q < 0) continue;
    const shade = .45 + .55 * (.5 + .5 * sin(u * l.freq * 1.6 + l.phase * 2.2));
    on = (q < cell * 1.2 ? 1 : l.low + (l.top - l.low) * decay(q / (l.depth * k)) * shade) * (fade < 1 ? unit((1 - v) / (1 - fade)) : 1) > th;
    color = l.color;
  }
  return on && [...ink(color), 1];
};

const horizon = (sky, core, ground, from, to, bow) => ({ u, v, th, h, k }) => {
  const line = from + (to - from) * u - bow * 4 * u * (1 - u) + .012 * sin(u * 9 + 1) + .006 * sin(u * 23);
  const d = (v - line) * h / k, off = Math.abs(d);
  const light = d < 0 ? .9 * decay(off / 34) + .62 * decay(off / 250) : .95 * decay(off / 10) + .36 * decay(off / 110);
  const bright = light * (.78 + .22 * sin(u * 3.1 + .4));
  if (raised(bright, .6) <= th * .9) return;
  const base = d < 0 ? stepOf(sky, raised(off / 420, .62), th) : stepOf(ground, raised(off / 190, .7), th);
  return [...toward(base, ink(core), decay(Math.abs(d + 4) / 8)), unit(bright * 1.35 + .1)];
};

const water = (sky, sea, core) => ({ u, v, th, w, h, k }) => {
  const r = 86 * k, across = (u - .76) * w, below = (v - .46) * h, d = Math.hypot(across, below), away = Math.max(d - r, 0);
  if (below < 0) {
    const bright = d < r ? 1 : .66 * decay(away / (150 * k)) + .18 * decay(-below / 70 / k);
    return raised(bright, .7) > th && [...(d < r ? ink(core) : stepOf(sky, raised(away / 300 / k, .7), th)), unit(bright * 1.25 + .16)];
  }
  const deep = unit(below / k / 430), ripple = sin(raised(deep, .6) * 62 + sin(u * 14 + deep * 9) * 1.3);
  const reach = across / k / (70 + deep * 330), glint = decay(reach * reach) * (.55 + .45 * ripple) * (1 - .55 * deep);
  const bright = .9 * glint + .22 * unit(ripple) * (1 - deep * .6);
  return raised(bright, .7) > th && [...stepOf(sea, 1 - unit(glint * 1.2), th), unit(bright * 1.25 + .16)];
};

const LANDS = {
  "first-light": hills(CORAL, .74, .50, 92, 0xF0A24E),
  "olive-grove": hills(GROVE, .80, .47, 70, 0xE3B94F),
  vespers: horizon([0xF58ACD, 0xB04CCB, 0x6440C4, 0x3236A0, 0x253066], 0xFFE9C9, [0xD8703A, 0x8C2F35, 0x4A1F33], .80, .42, .05),
  ember: horizon([0xF2A7A0, 0x9478CC, 0x426CC2, 0x285698, 0x20406A], 0xFFD98A, [0xF08A2C, 0xA84A1A, 0x54231A], .40, .86, .04),
  "still-waters": water([0xBFF3DC, 0x4FBFA6, 0x1F7A7C, 0x1B4A5C], [0xD8FFE9, 0x54C9AE, 0x247C86, 0x1C4658], 0xEFFFF4),
};

// Fills a canvas with a landscape. A dot takes `dot` of every `cell` points, with a gap after it.
export function land(canvas, name, { cell = 4, dot = 3, full = 790 } = {}) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  const scale = Math.min(devicePixelRatio || 1, 2), cols = Math.ceil(w / cell), rows = Math.ceil(h / cell);
  canvas.width = w * scale;
  canvas.height = h * scale;
  const pen = canvas.getContext("2d"), at = LANDS[name] ?? name, k = h / full;
  pen.scale(scale, scale);
  for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
    const c = at({ u: (x + .5) / cols, v: (y + .5) / rows, th: threshold(x, y), w, h, k, cell });
    if (!c) continue;
    pen.fillStyle = `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${c[3]})`;
    pen.fillRect(x * cell, y * cell, dot, dot);
  }
}

export { threshold, ink, toward };
