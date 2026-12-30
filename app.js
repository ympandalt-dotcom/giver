"use strict";
const $ = (id) => document.getElementById(id);
const SIZE = 32;
// The newest brain, straight from the repository, so training shows up here by itself.
const NEWEST = "https://raw.githubusercontent.com/ympandalt-dotcom/giver/main/brain.npz";

/* ---------- talking to Python ---------- */
const worker = new Worker("worker.js?v=3");
const waiting = new Map();
let nextId = 0;
worker.onmessage = ({ data }) => {
  const w = waiting.get(data.id);
  waiting.delete(data.id);
  data.error ? w.reject(new Error(data.error)) : w.resolve(data.result);
};
function py(op, extra = {}) {
  return new Promise((resolve, reject) => {
    const id = nextId++;
    waiting.set(id, { resolve, reject });
    worker.postMessage({ id, message: { op, ...extra } });
  });
}

/* ---------- small helpers ---------- */
function el(tag, text, cls) {
  const e = document.createElement(tag);
  if (text != null) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}
let toastTimer;
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 4000);
}
const guard = (fn) => async (e) => {
  try { await fn(e); } catch (err) { toast("That didn't work: " + err.message); }
};
function toB64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 8192) s += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(s);
}
const fromB64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
function saveFile(url, name) {
  const a = el("a");
  a.href = url;
  a.download = name;
  a.click();
}

/* ---------- the brain ---------- */
async function loadBrain() {
  for (const url of [NEWEST, "brain.npz"]) {
    try {
      const r = await fetch(url, { cache: "no-cache" });
      if (r.ok) return toB64(new Uint8Array(await r.arrayBuffer()));
    } catch { /* try the next one */ }
  }
  throw new Error("brain.npz is missing");
}

/* ---------- pictures ---------- */
function pixels(b64, animate) {
  const c = el("canvas", null, "pixel");
  c.width = c.height = SIZE;
  const ctx = c.getContext("2d"), rgb = fromB64(b64), img = ctx.createImageData(SIZE, SIZE);
  const noise = rgb.map(() => Math.random() * 255);
  const frame = (k) => {
    for (let i = 0, j = 0; i < rgb.length; i += 3, j += 4) {
      for (let n = 0; n < 3; n++) img.data[j + n] = noise[i + n] * (1 - k) + rgb[i + n] * k;
      img.data[j + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  };
  if (!animate || matchMedia("(prefers-reduced-motion: reduce)").matches) frame(1);
  else {
    const start = performance.now();
    frame(0);
    requestAnimationFrame(function go(now) {
      const k = Math.min(1, Math.max(0, now - start) / 900);
      frame(k * k);
      if (k < 1) requestAnimationFrame(go);
    });
  }
  return c;
}
function savePicture(canvas, name) {
  const big = el("canvas");
  big.width = big.height = 1024;
  const ctx = big.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(canvas, 0, 0, 1024, 1024);
  saveFile(big.toDataURL("image/png"), name.replace(/[^\p{L}\p{N}]+/gu, "-") + ".png");
}

/* ---------- ask ---------- */
function say(text, who = "giver") {
  const m = el("div", null, "msg " + who);
  m.append(el("p", text));
  $("log").append(m);
  m.scrollIntoView({ block: "end" });
  return m;
}
// Words Giver hasn't been taught are looked up in a free online dictionary.
async function define(word) {
  try {
    const r = await fetch("https://api.dictionaryapi.dev/api/v2/entries/en/" + encodeURIComponent(word));
    if (!r.ok) return null;
    const [entry] = await r.json();
    const senses = entry.meanings.slice(0, 2).map((m) => `(${m.partOfSpeech}) ${m.definitions[0].definition}`);
    return `${entry.word}: ${senses.join(" ")} From Wiktionary.`;
  } catch { return null; }
}
async function ask(text) {
  say(text, "you");
  const wait = say("…");
  let r;
  try {
    r = await py("ask", { text });
    if (r.lookup) r.text = (await define(r.lookup)) || r.text;
  } finally { wait.remove(); }
  const m = say(r.text);
  if (r.pics) {
    const grid = el("div", null, "pics");
    for (const p of r.pics) {
      const b = el("button"), c = pixels(p, true);
      b.setAttribute("aria-label", "Save this picture of " + r.text);
      b.onclick = () => savePicture(c, r.text);
      b.append(c);
      grid.append(b);
    }
    m.append(grid, el("small", "Tap a picture to save it", "hint"));
  }
  scrollTo(0, document.body.scrollHeight);
}
$("askform").onsubmit = guard(async (e) => {
  e.preventDefault();
  const text = $("askbox").value.trim();
  if (!text || !awake) return;
  $("askbox").value = "";
  await ask(text);
});

function showIdeas(labels) {
  $("ideas").replaceChildren(...[...labels].sort(() => Math.random() - 0.5).slice(0, 12).map((name) => {
    const b = el("button", "draw " + name);
    b.onclick = guard(() => ask("draw " + name));
    return b;
  }));
}

/* ---------- wake up ---------- */
let awake = false;
(async () => {
  try {
    $("state").textContent = "Waking up (first time is slow)…";
    showIdeas((await py("load", { data: await loadBrain() })).labels);
    awake = true;
    document.querySelectorAll("[disabled]").forEach((b) => (b.disabled = false));
    $("state").textContent = "Ready";
    say("Hi! I'm Giver. I can draw, do maths, and tell you what words mean.");
  } catch (e) {
    $("state").textContent = "Couldn't start";
    say("I couldn't wake up: " + e.message + ". Check your internet and reload the page.");
  }
})();
