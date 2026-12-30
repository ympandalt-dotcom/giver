"use strict";
const REPO = "ympandalt-dotcom/giver";
const API = `https://api.github.com/repos/${REPO}/`;
const $ = (id) => document.getElementById(id);

/* Lessons are sent as GitHub issues, so GitHub's own login proves who you are. */
const make = {
  learn: () => "learn: " + $("words").value,
  reply: () => `reply: ${$("say").value} => ${$("answer").value}`,
  forget: () => "forget: " + $("gone").value,
  word: () => "word: " + $("meanings").value,
  practice: () => "practice: 30",
};
for (const f of document.forms) {
  f.onsubmit = (e) => {
    e.preventDefault();
    const q = new URLSearchParams({ title: "Train Giver", body: make[f.dataset.make]() });
    open(`https://github.com/${REPO}/issues/new?${q}`, "_blank", "noopener");
  };
}

async function api(path) {
  const r = await fetch(API + path, { cache: "no-cache" });
  if (!r.ok) throw new Error(r.status);
  return r.json();
}
async function progress() {
  const f = await api("contents/giver-train/progress.json");
  const bytes = Uint8Array.from(atob(f.content.replace(/\s/g, "")), (c) => c.charCodeAt(0));
  const p = JSON.parse(new TextDecoder().decode(bytes));
  $("knows").textContent = p.words.length
    ? `Draws ${p.words.length.toLocaleString()} things. Knows ${(p.meanings || 0).toLocaleString()} meanings and ${p.replies.length} replies. Practice steps so far: ${p.steps.toLocaleString()}.`
    : "No lessons yet.";
  $("all").textContent = p.words.join(", ");
  $("history").replaceChildren(...p.history.map((h) => {
    const li = document.createElement("li"), d = document.createElement("div"), s = document.createElement("small");
    d.textContent = h.notes.join(" ");
    s.textContent = new Date(h.when).toLocaleString();
    d.append(s);
    li.append(d);
    return li;
  }));
  if (p.latest.length) {
    const img = await api("contents/giver-train/latest.png");
    $("latest").src = "data:image/png;base64," + img.content.replace(/\s/g, "");
    $("latest").hidden = false;
    $("caption").textContent = "Rows from the top: " + p.latest.join(", ") + ".";
  }
}

let seen;
async function check() {
  try {
    const run = (await api("actions/workflows/train.yml/runs?per_page=1&exclude_pull_requests=true")).workflow_runs[0];
    const busy = run && run.status !== "completed";
    $("state").textContent = busy ? "Learning now…"
      : run && run.conclusion === "failure" ? "Last lesson failed" : "Ready for a lesson";
    const key = run ? run.id + run.status : "none";
    if (key !== seen) await progress();
    seen = key;
  } catch {
    $("state").textContent = "Can't reach GitHub";
  }
}
// GitHub allows 60 free checks an hour, so look gently and only while visible.
check();
setInterval(() => { if (!document.hidden) check(); }, 90000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) check(); });
