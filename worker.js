// Runs Python in the background so the page never freezes.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.28.0/full/";
let handle;

const ready = (async () => {
  importScripts(PYODIDE + "pyodide.js");
  const source = fetch("giver.py", { cache: "no-cache" }).then((r) => {
    if (!r.ok) throw new Error("giver.py is missing");
    return r.text();
  });
  const py = await loadPyodide({ indexURL: PYODIDE });
  await py.loadPackage("numpy");
  py.FS.writeFile("/home/pyodide/giver.py", await source);
  py.runPython("import sys, importlib; sys.path.insert(0, '/home/pyodide'); importlib.invalidate_caches()");
  handle = py.pyimport("giver").handle;
})();

let queue = ready;
onmessage = ({ data: { id, message } }) => {
  queue = queue.catch(() => {}).then(async () => {
    try {
      await ready;
      postMessage({ id, result: JSON.parse(handle(JSON.stringify(message))) });
    } catch (e) {
      // Python errors arrive as a long traceback; the last line is the useful one.
      const text = String(e.message || e).trim().split("\n").pop();
      postMessage({ id, error: text.replace(/^\w+(Error|Exception): /, "") });
    }
  });
};
