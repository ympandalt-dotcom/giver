// Giver Cloud: real API keys. Each person's keys live on a small server in their
// own Puter account, so everything a key does counts against their own credits.
import { MODELS, IMAGE_MODELS, EFFORT, persona } from "./models.js";

const hex = (bytes) => [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
const random = (n) => hex(crypto.getRandomValues(new Uint8Array(n)));
const hash = async (s) => hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s))));
const month = () => new Date().toISOString().slice(0, 7);

/* The server's code. Keys are stored only as hashes: a lost key can't be read back. */
function server(state) {
  const models = {};
  for (const [id, m] of Object.entries(MODELS)) if (m.runs) models[id] = { runs: m.runs, persona: persona(m) };
  const images = Object.fromEntries(Object.entries(IMAGE_MODELS).map(([id, m]) => [id, m.runs]));
  return `// Made by Giver Cloud. Changes made here are replaced when you edit your keys.
const KEYS = ${JSON.stringify(state.keys.map(({ id, hash, limit }) => ({ id, hash, limit })))};
const ADMIN = ${JSON.stringify(state.adminHash)};
const MODELS = ${JSON.stringify(models)};
const IMAGES = ${JSON.stringify(images)};
const EFFORT = ${JSON.stringify(EFFORT)};
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const fail = (status, message) => json({ error: { message } }, status);
const useKey = (id) => "giver_use_" + new Date().toISOString().slice(0, 7) + "_" + id;
async function digest(request) {
  const token = (request.headers.get("Authorization") || "").replace(/^Bearer\\s+/i, "").trim();
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
async function enter(request) {
  const h = await digest(request), key = KEYS.find((k) => k.hash === h);
  if (!key) return fail(401, "This API key isn't valid.");
  const used = await me.puter.kv.incr(useKey(key.id));
  if (key.limit && used > key.limit) return fail(429, "This key has reached its monthly limit.");
  return null;
}
const problem = (e) => {
  const code = e?.code || e?.error?.code || "";
  if (code === "insufficient_funds" || e?.status === 402) return fail(402, "The owner of this key is out of credits.");
  return fail(502, e?.message || e?.error?.message || "The model didn't answer.");
};
router.post("/v1/chat/completions", async ({ request }) => {
  const no = await enter(request);
  if (no) return no;
  let body;
  try { body = await request.json(); } catch { return fail(400, "Send JSON."); }
  const id = body.model || "giver-1", model = MODELS[id];
  if (!model) return fail(400, "Unknown model. Use one of: " + Object.keys(MODELS).join(", "));
  if (!Array.isArray(body.messages) || !body.messages.length) return fail(400, "messages is missing.");
  if (body.stream) return fail(400, "Streaming isn't supported yet. Leave out stream.");
  const options = { model: model.runs, normalize: true };
  if (EFFORT[body.effort]) options.reasoning_effort = EFFORT[body.effort];
  if (body.max_tokens) options.max_tokens = body.max_tokens;
  try {
    const r = await me.puter.ai.chat([{ role: "system", content: model.persona }, ...body.messages], false, options);
    const c = r.message.content;
    const text = typeof c === "string" ? c : (c || []).map((p) => p.text || "").join("");
    return json({ id: "chat-" + crypto.randomUUID(), object: "chat.completion", created: Math.floor(Date.now() / 1000), model: id,
      choices: [{ index: 0, message: { role: "assistant", content: text }, finish_reason: r.finish_reason || "stop" }] });
  } catch (e) { return problem(e); }
});
router.post("/v1/images/generations", async ({ request }) => {
  const no = await enter(request);
  if (no) return no;
  let body;
  try { body = await request.json(); } catch { return fail(400, "Send JSON."); }
  const model = IMAGES[body.model || "giver-image"];
  if (!model) return fail(400, "Unknown model. Use one of: " + Object.keys(IMAGES).join(", "));
  if (!body.prompt) return fail(400, "prompt is missing.");
  try {
    const r = await me.puter.ai.txt2img(body.prompt, { model, aspect_ratio: body.aspect_ratio || "1:1" });
    return json({ created: Math.floor(Date.now() / 1000), data: [{ url: r.src }] });
  } catch (e) { return problem(e); }
});
router.get("/v1/models", async () => json({ object: "list", data: [...Object.keys(MODELS), ...Object.keys(IMAGES)].map((id) => ({ id, object: "model" })) }));
router.get("/v1/usage", async ({ request }) => {
  if ((await digest(request)) !== ADMIN) return fail(401, "Not allowed.");
  const out = {};
  for (const k of KEYS) out[k.id] = (await me.puter.kv.get(useKey(k.id))) || 0;
  return json(out);
});
router.get("/*page", async () => fail(404, "Not found. Try /v1/chat/completions."));
`;
}

export async function getCloud() {
  return (await puter.kv.get("cloud")) || { keys: [] };
}

async function deploy(state) {
  const code = server(state);
  if (state.name) {
    let path = state.path;
    try { path = (await puter.workers.get(state.name))?.file_path || path; } catch { /* use the saved path */ }
    await puter.fs.write(path, code, { overwrite: true });
  } else {
    const file = await puter.fs.write("giver-cloud.js", code, { overwrite: true });
    const name = "giver-" + random(6), made = await puter.workers.create(name, file.path || "giver-cloud.js");
    Object.assign(state, { name, url: made.url.replace(/\/$/, ""), path: file.path || "giver-cloud.js" });
  }
  await puter.kv.set("cloud", state);
}

export async function addKey(name, limit) {
  const state = await getCloud();
  if (state.keys.length >= 10) throw new Error("You can have up to 10 keys. Delete one first.");
  if (!state.admin) {
    state.admin = random(24);
    state.adminHash = await hash(state.admin);
  }
  const key = "gr-" + random(24);
  state.keys.push({ id: random(5), name, limit, hash: await hash(key), start: key.slice(0, 7), made: Date.now() });
  await deploy(state);
  return { key, state };
}

export async function deleteKey(id) {
  const state = await getCloud();
  state.keys = state.keys.filter((k) => k.id !== id);
  await deploy(state);
  return state;
}

export async function keyUsage(state) {
  if (!state.url || !state.keys.length) return {};
  try {
    const r = await fetch(state.url + "/v1/usage", { headers: { Authorization: "Bearer " + state.admin } });
    return r.ok ? await r.json() : {};
  } catch { return {}; }
}
export { month };
