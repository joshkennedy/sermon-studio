import { land, hills, hill, threshold, ink, toward } from "./skies.js";

const $ = (q) => document.querySelector(q);
const still = matchMedia("(prefers-reduced-motion: reduce)");
const unit = (x) => Math.min(Math.max(x, 0), 1);
const smooth = (a, b, x) => { const t = unit((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const mix = (a, b, t) => a + (b - a) * t;

/* A service of 71 minutes: songs, a sermon with its pauses, Communion and a last song. */
const TOTAL = 4260;
const LOUD = (() => {
  let seed = 7;
  const noise = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const speech = (i, low, high) => (Math.sin(i * .9) + Math.sin(i * .37 + 2) > 1.15 ? .12 : mix(low, high, noise() ** .8));
  return Array.from({ length: 400 }, (_, i) => {
    const t = i / 400;
    if (t < .05) return speech(i, .2, .5);
    if (t < .30) return (.72 + .28 * noise()) * (Math.abs((t - .05) % .083 - .083) < .006 ? .3 : 1);
    if (t < .385) return speech(i, .18, .46);
    if (t < .397) return .05;
    if (t < .899) return speech(i, .26, .62 + .3 * Math.sin((t - .4) * 6.1) ** 2);
    if (t < .912) return .05;
    if (t < .945) return .1 + .16 * noise();
    return (.66 + .3 * noise()) * unit((1.004 - t) * 40);
  });
})();
/* The same service with its peaks rounded off, the shape a hill takes first. */
const SOFT = LOUD.map((_, i) => { const near = LOUD.slice(Math.max(i - 14, 0), i + 15); return near.reduce((a, b) => a + b) / near.length; });
const DAWN = [0xA83A2A, 0xDB5F38, 0xE98A3E, 0xE9A94A].map(ink), CUT = ink(0xCDD0D5), CORAL = ink(0xE4764A);
const dawn = (at) => { const x = unit(at) * 3, i = Math.min(Math.floor(x), 2); return toward(DAWN[i], DAWN[i + 1], x - i); };

const FOUND = { start: 1686, end: 3832 }, cut = { ...FOUND };
const ridge = $(".ridge"), scene = $(".scene"), strip = $(".strip");
const small = document.createElement("canvas");
const CELL = 4;

/* `p` runs from 0, a hill, to 1, the sound of the service. */
function drawRidge(p) {
  const w = ridge.clientWidth, h = ridge.clientHeight, scale = Math.min(devicePixelRatio || 1, 2);
  if (ridge.width !== w * scale || ridge.height !== h * scale) { ridge.width = w * scale; ridge.height = h * scale; }
  const cols = Math.ceil(w / CELL), rows = Math.ceil(h / CELL);
  small.width = cols; small.height = rows;
  const dots = small.getContext("2d"), art = dots.createImageData(cols, rows), pen = ridge.getContext("2d");
  const box = strip.getBoundingClientRect(), own = ridge.getBoundingClientRect();
  const left = box.left - own.left, mid = (box.top + box.height / 2 - own.top) / CELL, tall = box.height / 2 / CELL * .92;
  const settle = smooth(.1, .84, p), peaks = smooth(.5, .82, p), bars = smooth(.5, .86, p), color = smooth(.42, .84, p);
  const tops = [], edge = (own.width - $(".scene .window").clientWidth) / 2 / own.width;
  for (let x = 0; x < cols; x++) {
    const u = (x + .5) / cols, t = ((x + .5) * CELL - left) / box.width, inside = t >= 0 && t < 1;
    // Level in front of the window, so a row of the list is either in view or behind the hill.
    const level = 1 - .94 * smooth(edge - .02, edge + .03, .5 - Math.abs(u - .5));
    const slope = .092 + .07 * level * (.55 * Math.sin(u * 4.1 + 4.4) + .28 * Math.sin(u * 9.4 + 7.5) + .12 * Math.sin(u * 21 + 2.6)) + .004 * Math.sin(u * 60);
    const at = Math.floor(t * 400), loud = inside ? mix(SOFT[at], LOUD[at], peaks) * tall : 0;
    const top = mix(slope * rows, mid - loud, settle), foot = mix(rows * 1.02, mid + loud, settle);
    tops.push(top);
    const kept = t * TOTAL >= cut.start && t * TOTAL <= cut.end;
    const tone = toward(CORAL, kept ? dawn((t * TOTAL - cut.start) / (cut.end - cut.start)) : CUT, color);
    const gap = x % 3 === 2 ? 1 - bars : 1;
    for (let y = Math.max(Math.floor(top), 0); y < Math.min(foot, rows); y++) {
      const q = y - top, deep = q < 1.2 ? 1 : .2 + .66 * Math.exp(-q / 34) * (.6 + .4 * Math.sin(u * 6.6 + 9.7));
      const full = mix(deep * (1 - smooth(rows * .45, rows * .95, y)), 1, bars) * gap * (inside ? 1 : 1 - settle);
      if (full <= threshold(x, y)) continue;
      const i = (y * cols + x) * 4;
      art.data[i] = tone[0]; art.data[i + 1] = tone[1]; art.data[i + 2] = tone[2]; art.data[i + 3] = 255;
    }
  }
  dots.putImageData(art, 0, 0);
  pen.setTransform(1, 0, 0, 1, 0, 0);
  pen.globalCompositeOperation = "source-over";
  pen.clearRect(0, 0, ridge.width, ridge.height);
  pen.imageSmoothingEnabled = false;
  pen.drawImage(small, 0, 0, cols * CELL * scale, rows * CELL * scale);
  // The gaps between dots, then the ground behind them.
  pen.globalCompositeOperation = "destination-out";
  for (let x = 0; x < cols; x++) pen.fillRect((x * CELL + 3) * scale, 0, scale, ridge.height);
  for (let y = 0; y < rows; y++) pen.fillRect(0, (y * CELL + 3) * scale, ridge.width, scale);
  pen.globalCompositeOperation = "destination-over";
  pen.fillStyle = "#fff";
  tops.forEach((top, x) => pen.fillRect(x * CELL * scale, Math.floor(top) * CELL * scale, CELL * scale, ridge.height));
}

let progress = -1;
function follow() {
  const box = strip.getBoundingClientRect(), center = box.top + scrollY + box.height / 2;
  const p = still.matches ? 1 : Math.round(unit(scrollY / Math.max(center - innerHeight * .6, 1)) * 200) / 200;
  if (p === progress) return;
  progress = p;
  scene.style.setProperty("--shown", smooth(.82, .9, p));
  strip.classList.toggle("on", p > .86);
  drawRidge(p);
}

/* The two ends of the cut. */
const clock = (s) => `${s >= 3600 ? `${Math.floor(s / 3600)}:` : ""}${String(Math.floor(s / 60) % 60).padStart(s >= 3600 ? 2 : 1, "0")}:${String(s % 60).padStart(2, "0")}`;
const handles = { start: $("[data-edge=start]"), end: $("[data-edge=end]") };
const reset = $(".kept button");
reset.addEventListener("click", () => { Object.assign(cut, FOUND); reset.hidden = true; handles.start.focus({ preventScroll: true }); place(); drawRidge(progress); });
function place() {
  for (const [edge, node] of Object.entries(handles)) {
    node.style.left = `${cut[edge] / TOTAL * 100}%`;
    node.firstElementChild.textContent = clock(cut[edge]);
    node.setAttribute("aria-valuenow", cut[edge]);
    node.setAttribute("aria-valuetext", clock(cut[edge]));
  }
  // Two times that would touch move apart, and neither leaves the page.
  const wide = strip.clientWidth, half = 36, at = [cut.start, cut.end].map((s) => s / TOTAL * wide);
  const push = Math.max(half * 2 - (at[1] - at[0]), 0) / 2, to = [at[0] - push, at[1] + push];
  const slide = Math.max(half - 14 - to[0], 0) - Math.max(to[1] - wide + half - 14, 0);
  Object.values(handles).forEach((node, i) => node.style.setProperty("--nudge", `${to[i] + slide - at[i]}px`));
  $(".kept b").textContent = clock(cut.end - cut.start);
}
function move(edge, to) {
  // Handles keep a finger's width between them.
  const least = Math.max(60, 44 / strip.clientWidth * TOTAL);
  cut[edge] = Math.round(edge === "start" ? Math.min(Math.max(to, 0), cut.end - least) : Math.max(Math.min(to, TOTAL), cut.start + least));
  reset.hidden = false;
  place();
  drawRidge(progress);
}
for (const [edge, node] of Object.entries(handles)) {
  node.addEventListener("pointerdown", (e) => { node.setPointerCapture(e.pointerId); node.focus({ preventScroll: true }); e.preventDefault(); });
  node.addEventListener("pointermove", (e) => {
    if (!node.hasPointerCapture(e.pointerId)) return;
    const box = strip.getBoundingClientRect();
    move(edge, (e.clientX - box.left) / box.width * TOTAL);
  });
  // Tabbing here from above the fold brings the finished sound into view.
  node.addEventListener("focus", () => { if (progress < .9) strip.scrollIntoView({ block: "center" }); });
  node.addEventListener("keydown", (e) => {
    const by = { ArrowLeft: -5, ArrowDown: -5, ArrowRight: 5, ArrowUp: 5, PageDown: -60, PageUp: 60 }[e.key];
    if (!by) return;
    e.preventDefault();
    move(edge, cut[edge] + by * (e.shiftKey ? 6 : 1));
  });
}

/* Themes and icons. */
const THEMES = [["first-light", "First light", 1, true], ["olive-grove", "Olive grove", 2, true], ["vespers", "Vespers", 0], ["ember", "Ember", 3], ["still-waters", "Still waters", 4]];
const ACCENTS = ["#be4a2b", "#3f7a57", "#e58fd6", "#f29a55", "#5ccbb1"];
const SIGNS = ["Church window", "Sunrise", "Chapel", "Open book", "Microphone", "Sound wave", "Play", "Sun over sound"];
const yours = $(".yours"), backdrop = $(".stage canvas"), shot = $(".stage .window");
const choice = { theme: 2, sign: 0 };
function choices(box, names, on, tag, pick) {
  names.forEach((name, i) => {
    const label = document.createElement("label"), input = document.createElement("input"), face = document.createElement(tag);
    Object.assign(input, { type: "radio", name: box.className, checked: i === on });
    input.setAttribute("aria-label", name);
    label.title = name;
    if (tag === "span") face.className = "icon";
    label.append(input, face);
    input.addEventListener("change", () => pick(i));
    box.append(label);
  });
}
function dress() {
  const [id, name, sky, light] = THEMES[choice.theme];
  yours.dataset.theme = id;
  yours.toggleAttribute("data-light", Boolean(light));
  shot.src = `images/home-${id}.webp`;
  shot.previousElementSibling.srcset = `images/home-${id}-phone.webp`;
  shot.alt = `Sermon Studio in the ${name} theme.`;
  $(".big").style.cssText = `--sign:${choice.sign};--sky:${sky}`;
  document.querySelectorAll(".signs .icon").forEach((face, i) => { face.style.cssText = `--sign:${i};--sky:${sky}`; });
  document.querySelector(".skies span").textContent = name;
  document.querySelector(".signs span").textContent = SIGNS[choice.sign];
  yours.style.setProperty("--accent", ACCENTS[choice.theme]);
  land(backdrop, id);
}
choices($(".skies"), THEMES.map((t) => t[1]), choice.theme, "canvas", (i) => { choice.theme = i; dress(); });
choices($(".signs"), SIGNS, choice.sign, "span", (i) => { choice.sign = i; dress(); });
document.querySelectorAll(".skies canvas").forEach((face, i) => { face.toggleAttribute("data-light", Boolean(THEMES[i][3])); land(face, THEMES[i][0], { cell: 2, dot: 1.4, full: 200 }); });

/* Copy the command. */
const copy = $(".line button");
copy.hidden = false;
copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("code").textContent);
    copy.textContent = "Copied";
  } catch {
    getSelection().selectAllChildren($("code"));
    copy.textContent = "Press ⌘C";
  }
  setTimeout(() => { copy.textContent = "Copy"; }, 2500);
});

const FAR = hills([hill(.3, .06, 5.2, .4, 0xF3B48E, .62, .16, 120), hill(.46, .055, 6.4, 2.3, 0xEE9A6C, .70, .18, 110)], .5, 9, 1, 0, .8);
function draw() {
  land($(".far"), FAR);
  dress();
  place();
  progress = -1;
  follow();
}
draw();
let width = innerWidth, due;
addEventListener("resize", () => { if (innerWidth === width) return; width = innerWidth; clearTimeout(due); due = setTimeout(draw, 80); });
let waiting = false;
addEventListener("scroll", () => { if (waiting) return; waiting = true; requestAnimationFrame(() => { waiting = false; follow(); }); }, { passive: true });
