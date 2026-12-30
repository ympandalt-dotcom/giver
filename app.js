"use strict";
const $ = (id) => document.getElementById(id);
const SIZE = 32;

/* ---------- talking to Python ---------- */
const worker = new Worker("worker.js");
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
  }).then((r) => {
    if (r.status) showStatus(r.status);
    return r;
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

/* ---------- memory: the brain is kept in this browser ---------- */
function store(mode, use) {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open("giver", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("kv");
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const t = open.result.transaction("kv", mode);
      const req = use(t.objectStore("kv"));
      t.oncomplete = () => { open.result.close(); resolve(req.result); };
      t.onerror = t.onabort = () => reject(t.error);
    };
  });
}
async function remember() {
  const { data } = await py("save");
  try { await store("readwrite", (s) => s.put(data, "brain")); }
  catch { toast("This browser won't save Giver. Download the brain to keep it."); }
}
async function starterBrain() {
  const r = await fetch("brain.npz", { cache: "no-cache" });
  if (!r.ok) throw new Error("brain.npz is missing");
  return toB64(new Uint8Array(await r.arrayBuffer()));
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
function shrink(source, w, h) {
  // Cut the middle square out, then shrink in halves so it stays smooth.
  let side = Math.min(w, h), size = Math.max(SIZE, Math.min(512, side));
  let c = el("canvas");
  c.width = c.height = size;
  let ctx = c.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, size, size);
  ctx.drawImage(source, (w - side) / 2, (h - side) / 2, side, side, 0, 0, size, size);
  while (size > SIZE) {
    const next = Math.max(SIZE, Math.ceil(size / 2)), d = el("canvas");
    d.width = d.height = next;
    d.getContext("2d").drawImage(c, 0, 0, next, next);
    c = d;
    size = next;
  }
  const px = c.getContext("2d").getImageData(0, 0, SIZE, SIZE).data;
  return toB64(new Uint8Array(px.filter((_, i) => i % 4 !== 3)));
}
function savePicture(canvas, name) {
  const big = el("canvas");
  big.width = big.height = 1024;
  const ctx = big.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(canvas, 0, 0, 1024, 1024);
  saveFile(big.toDataURL("image/png"), name.replace(/[^\p{L}\p{N}]+/gu, "-") + ".png");
}

/* ---------- tabs ---------- */
function go(tab) {
  for (const b of document.querySelectorAll("nav button")) {
    const on = b.dataset.tab === tab;
    on ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
    $(b.dataset.tab).hidden = !on;
  }
  scrollTo(0, 0);
}
function kind(k) {
  for (const b of document.querySelectorAll("[data-kind]")) {
    b.setAttribute("aria-pressed", b.dataset.kind === k);
    $("kind-" + b.dataset.kind).hidden = b.dataset.kind !== k;
  }
  $("trainer").hidden = k !== "picture";
}
document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => go(b.dataset.tab)));
document.querySelectorAll("[data-kind]").forEach((b) => (b.onclick = () => kind(b.dataset.kind)));

/* ---------- ask ---------- */
function say(text, who = "giver") {
  const m = el("div", null, "msg " + who);
  m.append(el("p", text));
  $("log").append(m);
  m.scrollIntoView({ block: "end" });
  return m;
}
async function ask(text) {
  say(text, "you");
  const wait = say("…");
  let r;
  try { r = await py("ask", { text }); } finally { wait.remove(); }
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
  if (r.teach) {
    const b = el("button", "Teach it");
    b.onclick = () => {
      go("teach");
      kind(r.teach);
      $(r.teach === "picture" ? "picname" : "say").value = r.word;
    };
    m.append(b);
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

/* ---------- drawing pad ---------- */
const pad = $("pad"), pen = pad.getContext("2d", { willReadFrequently: true });
let colour = "#1a1a1a", undo = [], drawn = false, last = null;
function clearPad() {
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, 320, 320);
  drawn = false;
}
function wipe() { undo = []; clearPad(); }
wipe();
const COLOURS = { black: "#1a1a1a", red: "#e23b3b", orange: "#ff8c1a", yellow: "#ffd02e", green: "#2f9e44", blue: "#2b7de0", purple: "#8b4fd9", pink: "#ff7eb6", brown: "#8a5a33", grey: "#8d95a3", white: "#ffffff" };
for (const [name, c] of Object.entries(COLOURS)) {
  const b = el("button");
  b.style.background = c;
  b.setAttribute("aria-label", name);
  b.setAttribute("aria-pressed", c === colour);
  b.onclick = () => {
    colour = c;
    for (const o of $("colours").children) o.setAttribute("aria-pressed", o === b);
  };
  $("colours").append(b);
}
function spot(e) {
  const r = pad.getBoundingClientRect();
  return [((e.clientX - r.left) / r.width) * 320, ((e.clientY - r.top) / r.height) * 320];
}
function line(to) {
  pen.strokeStyle = colour;
  pen.lineWidth = 24;
  pen.lineCap = pen.lineJoin = "round";
  pen.beginPath();
  pen.moveTo(...last);
  pen.lineTo(...to);
  pen.stroke();
  last = to;
}
pad.onpointerdown = (e) => {
  undo.push([pen.getImageData(0, 0, 320, 320), drawn]);
  if (undo.length > 20) undo.shift();
  pad.setPointerCapture(e.pointerId);
  last = spot(e);
  drawn = true;
  line(last);
};
pad.onpointermove = (e) => { if (last) line(spot(e)); };
pad.onpointerup = pad.onpointercancel = () => (last = null);
$("undo").onclick = () => {
  const u = undo.pop();
  if (u) { pen.putImageData(u[0], 0, 0); drawn = u[1]; }
};
$("clear").onclick = wipe;

/* ---------- teach ---------- */
async function addPictures(pics) {
  const r = await py("add_pictures", { name: $("picname").value, pics });
  const n = r.status.labels.find((l) => l.name === r.name).mine;
  $("trainhint").textContent = `${n} ${n === 1 ? "picture" : "pictures"} of “${r.name}” added. ` +
    (n < 5 ? "Add a few more, or press Train." : "Press Train.");
  toast(`Added “${r.name}”. That makes ${n}.`);
  await remember();
}
function named() {
  if ($("picname").value.trim()) return true;
  toast("Give it a name first.");
  $("picname").focus();
  return false;
}
$("keep").onclick = guard(async () => {
  if (!named()) return;
  if (!drawn) return toast("Draw something on the pad first.");
  const pic = shrink(pad, 320, 320);
  wipe();
  await addPictures([pic]);
});
$("photos").onclick = (e) => { if (!named()) e.preventDefault(); };
$("photos").onchange = guard(async (e) => {
  const files = [...e.target.files], pics = [];
  e.target.value = "";
  for (const f of files) {
    const url = URL.createObjectURL(f), img = new Image();
    img.src = url;
    try {
      await img.decode();
      pics.push(shrink(img, img.naturalWidth, img.naturalHeight));
    } catch { toast(`Couldn't read ${f.name}.`); }
    URL.revokeObjectURL(url);
  }
  if (pics.length) await addPictures(pics);
});
$("kind-reply").onsubmit = guard(async (e) => {
  e.preventDefault();
  await py("add_reply", { say: $("say").value, reply: $("reply").value });
  $("say").value = $("reply").value = "";
  toast("Learned. Try it in Ask.");
  await remember();
});

let stopping = false;
async function train(total) {
  const buttons = [$("short"), $("long"), $("open"), $("reset")];
  stopping = false;
  buttons.forEach((b) => (b.disabled = true));
  $("stop").hidden = $("bar").hidden = false;
  try {
    for (let done = 0, peekAt = 0; done < total; ) {
      const steps = Math.min(5, total - done);
      done += steps;
      const end = done >= total || stopping;
      const r = await py("train", { steps, last: end, peek: done >= peekAt });
      if (r.peek) {
        peekAt = done + 40;
        $("peek").replaceChildren(...r.peek.map(({ name, pic }) => {
          const f = el("figure");
          f.append(pixels(pic), el("figcaption", name));
          return f;
        }));
      }
      $("bar").value = done / total;
      $("state").textContent = `Training ${Math.round((done / total) * 100)}%`;
      if (end) break;
    }
    $("trainhint").textContent = "Done. Try it in Ask, or train longer to make it sharper.";
    await remember();
  } finally {
    buttons.forEach((b) => (b.disabled = false));
    $("stop").hidden = $("bar").hidden = true;
    $("state").textContent = "Ready";
  }
}
$("short").onclick = guard(() => train(300));
$("long").onclick = guard(() => train(1500));
$("stop").onclick = () => (stopping = true);

/* ---------- brain ---------- */
function item(title, detail, forget) {
  const li = el("li"), d = el("div", title), b = el("button", "Forget");
  if (detail) d.append(el("small", detail));
  b.setAttribute("aria-label", "Forget " + title);
  b.onclick = guard(async () => { b.disabled = true; await forget(); await remember(); });
  li.append(d, b);
  return li;
}
function showStatus(s) {
  $("labels").replaceChildren(...s.labels.map(({ name, mine }) =>
    item(name, mine ? `${mine} of your pictures` : "built in", () => py("forget_label", { name }))));
  $("pairs").replaceChildren(...s.pairs.map(([q, a]) =>
    item(q, a, () => py("forget_pair", { say: q, reply: a }))));
  $("ideas").replaceChildren(...s.labels.slice(-8).reverse().map(({ name }) => {
    const b = el("button", "draw " + name);
    b.onclick = guard(() => ask("draw " + name));
    return b;
  }));
}
$("download").onclick = guard(async () => {
  const { data } = await py("save");
  const url = URL.createObjectURL(new Blob([fromB64(data)], { type: "application/octet-stream" }));
  saveFile(url, "brain.npz");
  setTimeout(() => URL.revokeObjectURL(url), 60000);
});
$("open").onchange = guard(async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  await py("load", { data: toB64(new Uint8Array(await f.arrayBuffer())) });
  await remember();
  toast("Brain opened.");
});
$("reset").onclick = guard(async () => {
  if (!confirm("Forget everything you taught Giver on this device?")) return;
  await py("load", { data: await starterBrain() });
  await remember();
  toast("Giver is back to the start.");
});

/* ---------- wake up ---------- */
let awake = false;
(async () => {
  try {
    $("state").textContent = "Waking up (first time is slow)…";
    const saved = await store("readonly", (s) => s.get("brain")).catch(() => null);
    try { await py("load", { data: saved || (await starterBrain()) }); }
    catch (e) {
      if (!saved) throw e;
      // Keep the saved brain on the device, in case the problem is temporary.
      await py("load", { data: await starterBrain() });
      toast("Couldn't open your saved brain, so this is the starter one.");
    }
    awake = true;
    document.querySelectorAll("[disabled]").forEach((b) => (b.disabled = false));
    $("state").textContent = "Ready";
    say("Hi! I'm Giver. I can draw a few things already, and you can teach me more.");
  } catch (e) {
    $("state").textContent = "Couldn't start";
    say("I couldn't wake up: " + e.message + ". Check your internet and reload the page.");
  }
})();
