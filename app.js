import { MODELS, IMAGE_MODELS, EFFORT, persona, route } from "./models.js";
import { render } from "./markdown.js";
import { getCloud, addKey, deleteKey, keyUsage } from "./cloud.js";

const $ = (id) => document.getElementById(id);
const P = window.puter;
const NAMES = { fast: "Fast", balanced: "Balanced", thinking: "Thinking" };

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
  toastTimer = setTimeout(() => ($("toast").hidden = true), 5000);
}
const reason = (e) => e?.message || e?.error?.message || (typeof e === "string" ? e : "something went wrong");
const guard = (fn) => async (...a) => { try { await fn(...a); } catch (e) { toast("That didn't work: " + reason(e)); } };
const broke = (e) => /insufficient_funds|usage.?limit/i.test(`${e?.code} ${e?.error?.code} ${reason(e)}`) || e?.status === 402;
const id = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
const signedIn = () => !!P?.auth.isSignedIn();
const local = {
  get(k, d) { try { return localStorage.getItem("giver-" + k) || d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("giver-" + k, v); } catch { /* private mode */ } },
};

/* ---------- state ---------- */
let model = local.get("model", "auto"), imageModel = local.get("image", "giver-image"), effort = local.get("effort", "fast");
if (!MODELS[model]) model = "auto";
if (!IMAGE_MODELS[imageModel]) imageModel = "giver-image";
if (!EFFORT[effort]) effort = "fast";
let chat = blank(), chats = [], about = "", imageMode = false, attached = [], stop = null;
function blank() { return { id: id(), title: "", messages: [] }; }

/* ---------- account ---------- */
async function signIn(guest) {
  await P.auth.signIn(guest ? { attempt_temp_user_creation: true } : undefined);
  $("signin").close();
  await loadAccount();
}
function needAccount() {
  if (signedIn()) return false;
  if (!P) toast("Giver couldn't reach its account service. Check your internet and reload.");
  else $("signin").showModal();
  return true;
}
async function loadAccount() {
  if (!signedIn()) {
    $("account").textContent = "Sign in";
    chats = [];
    showRecent();
    return;
  }
  const user = await P.auth.getUser();
  $("account").textContent = user.is_temp ? "Guest. Tap to create an account" : user.username;
  $("account").dataset.guest = user.is_temp ? "1" : "";
  [chats, about] = [(await P.kv.get("chats")) || [], (await P.kv.get("about")) || ""];
  $("about").value = about;
  showRecent();
}
const cancelled = (e) => /auth_window_closed/.test(e?.code || e?.error || "");
const trySign = (guest) => async () => {
  try { await signIn(guest); }
  catch (e) { if (!cancelled(e)) toast("Sign in didn't finish: " + reason(e)); }
};
$("dosign").onclick = trySign(false);
$("guest").onclick = trySign(true);
$("nosign").onclick = () => $("signin").close();
$("sketch").onclick = () => { $("signin").close(); setModel("giver-sketch"); };
$("account").onclick = () => {
  if (!signedIn()) needAccount();
  else if ($("account").dataset.guest) window.open("https://puter.com", "_blank", "noopener");
  else show("settings");
};
$("signout").onclick = guard(async () => {
  if (signedIn()) await P.auth.signOut();
  chat = blank();
  await loadAccount();
  show("chat");
});

/* ---------- views ---------- */
function show(view) {
  if (["images", "cloud", "usage"].includes(view) && needAccount()) return;
  for (const v of document.querySelectorAll(".view")) v.hidden = v.id !== view;
  for (const b of document.querySelectorAll(".nav[data-view]")) b.dataset.view === view ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
  side(false);
  if (view === "chat") showChat();
  if (view === "images") showImages();
  if (view === "cloud") showCloud();
  if (view === "usage") showUsage();
}
function side(open) {
  $("side").classList.toggle("open", open);
  $("shade").hidden = !open;
}
$("openside").onclick = () => side(true);
$("closeside").onclick = $("shade").onclick = () => side(false);
for (const b of document.querySelectorAll(".nav[data-view]")) b.onclick = () => (b.id === "newchat" ? newChat() : show(b.dataset.view));
$("new2").onclick = () => newChat();
function newChat() {
  stop?.abort();
  chat = blank();
  show("chat");
}
function showRecent() {
  $("recent").replaceChildren(...chats.map((c) => {
    const row = el("div"), open = el("button", c.title || "New chat", "nav"), del = el("button", "✕", "icon");
    open.onclick = guard(async () => {
      stop?.abort();
      chat = (await P.kv.get("chat:" + c.id)) || { ...c, messages: [] };
      show("chat");
    });
    del.setAttribute("aria-label", "Delete " + c.title);
    del.onclick = guard(async () => {
      if (!confirm(`Delete “${c.title}”?`)) return;
      await P.kv.del("chat:" + c.id);
      chats = chats.filter((x) => x.id !== c.id);
      await P.kv.set("chats", chats);
      if (chat.id === c.id) newChat();
      showRecent();
    });
    row.append(open, del);
    return row;
  }));
}
async function save(c) {
  if (!signedIn()) return;
  await P.kv.set("chat:" + c.id, c);
  chats = [{ id: c.id, title: c.title }, ...chats.filter((x) => x.id !== c.id)].slice(0, 100);
  await P.kv.set("chats", chats);
  showRecent();
}

/* ---------- choosing models ---------- */
function setModel(m) {
  model = m;
  local.set("model", m);
  $("modelname").textContent = MODELS[m].name;
  $("effort").hidden = $("attach").hidden = $("imagemode").hidden = m === "giver-sketch";
  if (m === "giver-sketch") setImageMode(false);
}
function setEffort(e) {
  effort = e;
  local.set("effort", e);
  $("effort").textContent = NAMES[e];
  $("effort").classList.toggle("on", e === "thinking");
  $("effort").setAttribute("aria-label", "Thinking level: " + NAMES[e]);
}
function setImageMode(on) {
  imageMode = on;
  $("imagemode").setAttribute("aria-pressed", on);
  $("box").placeholder = on ? "Describe an image" : "Message Giver";
}
$("effort").onclick = () => setEffort({ fast: "balanced", balanced: "thinking", thinking: "fast" }[effort]);
$("imagemode").onclick = () => setImageMode(!imageMode);
$("model").onclick = () => {
  const option = (key, m, on, pick) => {
    const b = el("button", null, "option");
    b.append(el("b", m.name), el("small", m.about || "Runs on " + m.maker));
    b.setAttribute("aria-pressed", on);
    b.onclick = () => { pick(key); $("models").close(); };
    return b;
  };
  $("modellist").replaceChildren(
    ...Object.entries(MODELS).map(([k, m]) => option(k, m, k === model, setModel)),
    el("h2", "For images"),
    ...Object.entries(IMAGE_MODELS).map(([k, m]) => option(k, m, k === imageModel, (v) => { imageModel = v; local.set("image", v); })));
  $("models").showModal();
};
for (const d of document.querySelectorAll("dialog")) d.onclick = (e) => { if (e.target === d) d.close(); };

/* ---------- showing messages ---------- */
const urls = new Map();
async function fileUrl(path) {
  if (!urls.has(path)) urls.set(path, P.fs.read(path).then((b) => URL.createObjectURL(b)));
  try { return await urls.get(path); } catch (e) { urls.delete(path); throw e; }
}
function picture(path, alt) {
  const img = el("img");
  img.alt = alt || "";
  img.onload = () => down();
  fileUrl(path).then((u) => (img.src = u), () => (img.alt = "This image couldn't be loaded"));
  return img;
}
function pixels(b64) {
  const c = el("canvas"), rgb = Uint8Array.from(atob(b64), (x) => x.charCodeAt(0));
  c.width = c.height = 32;
  const ctx = c.getContext("2d"), img = ctx.createImageData(32, 32);
  for (let i = 0, j = 0; i < rgb.length; i += 3, j += 4) img.data.set([rgb[i], rgb[i + 1], rgb[i + 2], 255], j);
  ctx.putImageData(img, 0, 0);
  return c;
}
// Keep the newest words in view, unless the person has scrolled up to read.
let follow = true;
const down = () => { if (follow) $("log").scrollTop = $("log").scrollHeight; };
const atEnd = () => $("log").scrollHeight - $("log").scrollTop - $("log").clientHeight < 90;
// Only a person's own scrolling turns following off: images growing must not.
for (const e of ["wheel", "touchmove"]) $("log").addEventListener(e, () => (follow = false), { passive: true });
$("log").onscroll = () => { if (atEnd()) follow = true; };
function button(text, fn) {
  const b = el("button", text);
  b.onclick = guard(fn);
  return b;
}
function draw(m, box, live) {
  box.replaceChildren();
  if (m.role === "user") {
    for (const f of m.files || []) box.append(f.path ? picture(f.path, f.name) : el("small", "📄 " + f.name));
    if (m.text) box.append(el("p", m.text));
    return;
  }
  if (m.think) {
    const d = el("details", null, "think");
    d.open = !!live && !m.text;
    d.append(el("summary", live && !m.text ? "Thinking…" : m.took ? `Thought for ${m.took} seconds` : "Thoughts"), el("div", m.think));
    box.append(d);
  }
  if (m.text) {
    const b = el("div", null, "body");
    b.append(render(m.text));
    box.append(b);
  }
  if (m.image) box.append(picture(m.image.path, m.image.prompt));
  if (m.pics) {
    const g = el("div", null, "pics");
    m.pics.forEach((p) => g.append(pixels(p)));
    box.append(g);
  }
  if (live) {
    if (m.wait || (!m.text && !m.think)) box.append(el("p", m.wait || "…", "wait"));
    return;
  }
  if (m.error) box.append(el("p", m.error));
  const meta = el("div", null, "meta");
  if (m.text) meta.append(button("Copy", async () => { await navigator.clipboard.writeText(m.text); toast("Copied."); }));
  if (m.image) meta.append(button("Download", async () => {
    const a = el("a");
    a.href = await fileUrl(m.image.path);
    a.download = "giver-image.png";
    a.click();
  }));
  if (m.broke) meta.append(button("See your credits", async () => show("usage")));
  if (m === chat.messages.at(-1)) meta.append(button("Try again", async () => { chat.messages.pop(); showChat(); await answer(); }));
  if (m.model) meta.append(el("span", (MODELS[m.model] || IMAGE_MODELS[m.model])?.name));
  box.append(meta);
}
function showChat() {
  $("chat").classList.toggle("empty", !chat.messages.length);
  $("log").replaceChildren(...chat.messages.map((m) => {
    const box = el("div", null, "msg " + m.role);
    draw(m, box);
    return box;
  }));
  follow = true;
  down();
}

/* ---------- making images ---------- */
async function makeImage(prompt, shape, from) {
  const options = { model: IMAGE_MODELS[imageModel].runs, aspect_ratio: shape || "1:1" };
  if (from?.length) options.input_images = from;
  const img = await P.ai.txt2img(prompt, options);
  // Copy it into the person's own storage: links from the image maker expire.
  const blob = await (await fetch(img.src)).blob();
  const file = await P.fs.write(`images/${id()}.png`, blob, { createMissingParents: true });
  const image = { path: file.path, prompt };
  P.kv.get("images").then((all) => P.kv.set("images", [image, ...(all || [])].slice(0, 200))).catch(() => {});
  return image;
}
const lastImages = () => {
  for (const m of [...chat.messages].reverse()) {
    if (m.image) return [m.image.path];
    const files = (m.files || []).filter((f) => f.path).map((f) => f.path);
    if (files.length) return files;
  }
  return [];
};
const IMAGE_TOOL = [{
  type: "function",
  function: {
    name: "make_image",
    description: "Create or edit an image. Use it whenever the person asks for a picture, drawing, photo, logo, poster or a change to an image. Write a rich prompt in English: subject, setting, composition, light, colours, style, and any exact text to show.",
    parameters: {
      type: "object",
      properties: {
        prompt: { type: "string", description: "The full image description, or the exact change to make" },
        shape: { type: "string", enum: ["1:1", "3:4", "4:3", "9:16", "16:9"] },
        edit: { type: "boolean", description: "True to change the newest image in this chat" },
      },
      required: ["prompt"],
    },
  },
}];

/* ---------- Giver Sketch: the homemade brain, in Python, in the browser ---------- */
let brain;
function sketch(message) {
  if (!brain) {
    const worker = new Worker("worker.js?v=4"), waiting = new Map();
    let n = 0;
    worker.onmessage = ({ data }) => {
      const w = waiting.get(data.id);
      waiting.delete(data.id);
      data.error ? w.no(new Error(data.error)) : w.yes(data.result);
    };
    const call = (msg) => new Promise((yes, no) => { waiting.set(++n, { yes, no }); worker.postMessage({ id: n, message: msg }); });
    brain = (async () => {
      const r = await fetch("https://raw.githubusercontent.com/ympandalt-dotcom/giver/main/brain.npz", { cache: "no-cache" });
      const bytes = new Uint8Array(await r.arrayBuffer());
      let s = "";
      for (let i = 0; i < bytes.length; i += 8192) s += String.fromCharCode(...bytes.subarray(i, i + 8192));
      await call({ op: "load", data: btoa(s) });
      return call;
    })();
    brain.catch(() => (brain = null));
  }
  return brain.then((call) => call({ op: "ask", text: message }));
}
async function define(word) {
  try {
    const r = await fetch("https://api.dictionaryapi.dev/api/v2/entries/en/" + encodeURIComponent(word));
    if (!r.ok) return null;
    const [entry] = await r.json();
    return `**${entry.word}**\n\n` + entry.meanings.slice(0, 2).map((m) => `- (${m.partOfSpeech}) ${m.definitions[0].definition}`).join("\n") + "\n\nFrom Wiktionary";
  } catch { return null; }
}

/* ---------- conversation ---------- */
function history(messages) {
  return messages.slice(-30).map((m) => {
    if (m.role === "assistant") {
      const made = m.image ? `[You made an image: ${m.image.prompt}]` : m.pics ? "[You showed small drawings]" : "";
      return { role: "assistant", content: [m.text, made].filter(Boolean).join("\n") || "(no answer)" };
    }
    const docs = (m.files || []).filter((f) => f.content != null).map((f) => `File “${f.name}”:\n${f.content}`);
    const text = [...docs, m.text].filter(Boolean).join("\n\n");
    const images = (m.files || []).filter((f) => f.path);
    if (!images.length) return { role: "user", content: text };
    return { role: "user", content: [...images.map((f) => ({ type: "file", puter_path: f.path })), { type: "text", text: text || "Look at this." }] };
  });
}

async function talk(c, m, update, signal) {
  const spec = MODELS[m.model];
  const system = persona(spec) + `\nToday is ${new Date().toDateString()}.` + (about ? `\n\nWhat the person told you about themselves:\n${about}` : "");
  const messages = [{ role: "system", content: system }, ...history(c.messages.slice(0, -1))];
  const started = Date.now();
  let call = null;
  const run = async (extra) => {
    const stream = await P.ai.chat(messages, false, { model: spec.runs, stream: true, tools: IMAGE_TOOL, signal, ...extra });
    for await (const part of stream) {
      if (signal.aborted) return;
      if (part.type === "error") throw part;
      if (part.type === "reasoning") m.think = (m.think || "") + (part.text ?? part.reasoning ?? "");
      else if (part.type === "tool_use") call = part;
      else if (part.text) {
        if (m.think && !m.took) m.took = Math.max(1, Math.round((Date.now() - started) / 1000));
        m.text += part.text;
      }
      update();
    }
  };
  try { await run({ reasoning_effort: EFFORT[effort] }); }
  catch (e) {
    // Some models don't take a thinking level: try once without it.
    if (signal.aborted || broke(e) || m.text || !/reason|effort|think|param|unsupported|invalid/i.test(reason(e))) throw e;
    m.think = "";
    await run({});
  }
  if (call?.name === "make_image" && !signal.aborted) {
    m.wait = "Painting…";
    update();
    const a = typeof call.input === "string" ? JSON.parse(call.input) : call.input;
    m.image = await makeImage(a.prompt, a.shape, a.edit ? lastImages() : []);
  }
}

async function answer() {
  const c = chat, asked = c.messages.at(-1), files = asked.files || [];
  const m = { role: "assistant", text: "", model: "" };
  const wantsImage = asked.image_mode;
  m.model = wantsImage ? imageModel : model === "auto" ? (effort === "thinking" ? "giver-1-pro" : route(asked.text, files.length)) : model;
  c.messages.push(m);
  const box = el("div", null, "msg assistant"), log = $("log");
  log.append(box);
  let timer = 0;
  const paint = () => {
    timer = 0;
    const stay = follow;
    draw(m, box, true);
    follow = stay;
    down();
  };
  const update = () => { timer ||= setTimeout(paint, 70); };
  const control = new AbortController();
  stop = control;
  $("send").textContent = "■";
  $("send").setAttribute("aria-label", "Stop");
  if (wantsImage) m.wait = "Painting…";
  if (m.model === "giver-sketch" && !brain) m.wait = "Waking up. The first time is slow…";
  follow = true;
  paint();
  try {
    if (m.model === "giver-sketch") {
      const r = await sketch(asked.text);
      m.text = (r.lookup && (await define(r.lookup))) || r.text;
      if (r.pics) m.pics = r.pics;
    } else if (wantsImage) m.image = await makeImage(asked.text, "1:1", files.filter((f) => f.path).map((f) => f.path));
    else await talk(c, m, update, control.signal);
    if (!m.text && !m.image && !m.pics) m.error = control.signal.aborted ? "Stopped." : "No answer came back. Try again.";
  } catch (e) {
    if (control.signal.aborted) m.error = m.text ? "" : "Stopped.";
    else if (broke(e)) {
      m.broke = true;
      m.error = "You've used this month's free credits. They reset next month, or you can get more.";
    } else m.error = /moderation/i.test(`${e?.code} ${reason(e)}`) ? "The image maker turned that request down. Try describing it differently." : "Something went wrong: " + reason(e);
  } finally {
    clearTimeout(timer);
    delete m.wait;
    if (stop === control) {
      stop = null;
      $("send").textContent = "↑";
      $("send").setAttribute("aria-label", "Send");
    }
    if (chat === c) {
      const stay = follow;
      draw(m, box);
      follow = stay;
      down();
    }
  }
  await save(c).catch(() => toast("This chat couldn't be saved."));
}

$("composer").onsubmit = guard(async (e) => {
  e.preventDefault();
  if (stop) return stop.abort();
  const text = $("box").value.trim();
  if (!text && !attached.length) return;
  if (model !== "giver-sketch" && needAccount()) return;
  if (attached.some((f) => f.busy)) return toast("Your file is still uploading.");
  const m = { role: "user", text };
  if (attached.length) m.files = attached.map(({ name, path, content }) => ({ name, path, content }));
  if (imageMode) m.image_mode = true;
  chat.messages.push(m);
  chat.title ||= (text || m.files[0].name).slice(0, 48);
  attached = [];
  showFiles();
  $("box").value = "";
  grow();
  showChat();
  await answer();
});
function grow() {
  $("box").style.height = "auto";
  $("box").style.height = $("box").scrollHeight + "px";
}
$("box").oninput = grow;
$("box").onkeydown = (e) => {
  // On a keyboard, Enter sends. On a phone, it makes a new line.
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing && matchMedia("(pointer: fine)").matches) {
    e.preventDefault();
    if (!stop) $("composer").requestSubmit();
  }
};

/* ---------- files ---------- */
$("attach").onclick = () => { if (!needAccount()) $("pick").click(); };
$("pick").onchange = guard(async (e) => {
  const picked = [...e.target.files].slice(0, 5);
  e.target.value = "";
  await Promise.all(picked.map(async (f) => {
    const item = { name: f.name, busy: true };
    attached.push(item);
    showFiles();
    try {
      if (f.type.startsWith("image/")) {
        if (f.size > 15e6) throw new Error("that image is over 15 MB");
        item.path = (await P.fs.write(`uploads/${id()}-${f.name.replace(/[^\w.-]/g, "_")}`, f, { createMissingParents: true })).path;
      } else {
        if (f.size > 150000) throw new Error("that file is over 150 KB");
        item.content = await f.text();
      }
      item.busy = false;
    } catch (err) {
      attached = attached.filter((x) => x !== item);
      toast(`Couldn't add ${f.name}: ${reason(err)}`);
    }
    showFiles();
  }));
});
function showFiles() {
  $("files").replaceChildren(...attached.map((f) => {
    const b = el("button", f.busy ? `Uploading ${f.name}…` : `${f.name} ✕`);
    b.type = "button";
    b.setAttribute("aria-label", "Remove " + f.name);
    b.onclick = () => { attached = attached.filter((x) => x !== f); showFiles(); };
    return b;
  }));
}

/* ---------- images page ---------- */
const showImages = guard(async () => {
  $("gallery").replaceChildren(el("p", "Loading…", "wait"));
  const all = (await P.kv.get("images")) || [];
  $("gallery").replaceChildren(...all.map((i) => {
    const b = el("button");
    b.append(picture(i.path, i.prompt));
    b.onclick = guard(async () => {
      const a = el("a");
      a.href = await fileUrl(i.path);
      a.download = "giver-image.png";
      a.click();
    });
    return b;
  }));
  if (!all.length) $("gallery").append(el("p", "Images you make will appear here."));
});

/* ---------- plan and usage ---------- */
// Puter counts in millionths of a cent. One Giver credit is a tenth of a cent.
const CREDIT = 100000;
const showUsage = guard(async () => {
  $("meter").replaceChildren(el("p", "Loading…", "wait"));
  const { allowanceInfo: a } = await P.auth.getMonthlyUsage();
  const left = Math.max(0, a.remaining), total = Math.max(a.monthUsageAllowance, left), part = total ? left / total : 0;
  const bar = el("div", null, "bar"), fill = el("i");
  fill.style.width = part * 100 + "%";
  bar.append(fill);
  $("meter").replaceChildren(
    el("p", `${Math.floor(left / CREDIT).toLocaleString()} of ${Math.floor(total / CREDIT).toLocaleString()} credits left this month`), bar,
    el("small", "This is your real Puter allowance. Other Puter apps you use share it."));
});

/* ---------- Giver Cloud page ---------- */
const example = (url) => `curl ${url || "https://YOUR-SERVER"}/v1/chat/completions \\
  -H "Authorization: Bearer gr-YOUR-KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"model": "giver-1", "messages": [{"role": "user", "content": "Hello!"}]}'`;
async function drawKeys(state) {
  $("example").replaceChildren(render("```bash\n" + example(state.url) + "\n```\n\nModels: " + Object.entries(MODELS).filter(([, m]) => m.runs).map(([k]) => "`" + k + "`").join(", ")
    + ". Add `\"effort\": \"thinking\"` to think longer. For images, send a `prompt` to `/v1/images/generations` with " + Object.keys(IMAGE_MODELS).map((k) => "`" + k + "`").join(" or ") + "."));
  const list = (used) => $("keys").replaceChildren(...state.keys.map((k) => {
    const row = el("div", null, "row"), d = el("div", k.name), b = el("button", "Delete");
    d.append(el("small", `${k.start}… · ${used[k.id] ?? "–"} of ${k.limit} requests this month`));
    b.onclick = guard(async () => {
      if (!confirm(`Delete “${k.name}”? Apps using it will stop working.`)) return;
      b.disabled = true;
      await drawKeys(await deleteKey(k.id));
      $("fresh").hidden = true;
    });
    row.append(d, b);
    return row;
  }));
  list({});
  if (!state.keys.length) $("keys").replaceChildren(el("p", "No keys yet."));
  else list(await keyUsage(state));
}
const showCloud = guard(async () => { $("fresh").hidden = true; await drawKeys(await getCloud()); });
$("keyform").onsubmit = guard(async (e) => {
  e.preventDefault();
  const b = e.target.querySelector("button");
  b.disabled = true;
  b.textContent = "Creating…";
  try {
    const { key, state } = await addKey($("keyname").value.trim(), Number($("keylimit").value));
    $("freshkey").textContent = key;
    $("fresh").hidden = false;
    $("keyname").value = "";
    toast("Key created. It starts working in about 30 seconds.");
    await drawKeys(state);
  } catch (err) {
    if (/verif|email/i.test(reason(err))) throw new Error("API keys need a full account with a confirmed email address");
    throw err;
  } finally {
    b.disabled = false;
    b.textContent = "Create API key";
  }
});
$("copykey").onclick = guard(async () => { await navigator.clipboard.writeText($("freshkey").textContent); toast("Key copied."); });

/* ---------- settings ---------- */
$("aboutform").onsubmit = guard(async (e) => {
  e.preventDefault();
  if (needAccount()) return;
  about = $("about").value.trim();
  await P.kv.set("about", about);
  toast("Saved.");
});
$("credits").replaceChildren(...[...Object.values(MODELS), ...Object.values(IMAGE_MODELS)].filter((m) => m.maker).map((m) => {
  const r = el("div", null, "row"), d = el("div", m.name);
  d.append(el("small", "Runs on " + m.maker));
  r.append(d);
  return r;
}));
$("wipe").onclick = guard(async () => {
  if (needAccount() || !confirm("Delete all your chats? This can't be undone.")) return;
  for (const c of chats) await P.kv.del("chat:" + c.id);
  chats = [];
  await P.kv.set("chats", chats);
  showRecent();
  newChat();
  toast("All chats deleted.");
});

/* ---------- start ---------- */
const hour = new Date().getHours();
$("greet").textContent = hour < 5 ? "Up late?" : hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
setModel(model);
setEffort(effort);
show("chat");
guard(loadAccount)();
