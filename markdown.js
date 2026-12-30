// A small Markdown renderer. It builds elements and never uses innerHTML,
// so nothing an AI writes can run as code inside the page.
function el(tag, text, cls) {
  const e = document.createElement(tag);
  if (text != null) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}

const INLINE = /(`+)(.+?)\1|\*\*(.+?)\*\*|__(.+?)__|~~(.+?)~~|(?<![\w*])\*(?!\s)(.+?)\*(?!\w)|(?<!\w)_(?!\s)(.+?)_(?!\w)|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s<>)\]]+[^\s<>)\].,!?:;'"])/s;

function inline(parent, text) {
  let m;
  while ((m = INLINE.exec(text))) {
    if (m.index) parent.append(text.slice(0, m.index));
    if (m[2] != null) parent.append(el("code", m[2]));
    else if (m[8] || m[10]) {
      const a = el("a", m[8] || m[10]);
      a.href = m[9] || m[10];
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      parent.append(a);
    } else {
      const tag = m[3] || m[4] ? "strong" : m[5] ? "del" : "em";
      const e = el(tag);
      inline(e, m[3] || m[4] || m[5] || m[6] || m[7]);
      parent.append(e);
    }
    text = text.slice(m.index + m[0].length);
  }
  parent.append(text);
  return parent;
}

const TOKENS = /(\/\*[\s\S]*?\*\/|<!--[\s\S]*?-->|(?<![:"'\w])\/\/[^\n]*|(?<![&\w"'(])#(?![\da-fA-F]{3,8}\b)[^\n]*)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|\b(\d+(?:\.\d+)?)\b|\b(const|let|var|function|return|if|else|elif|for|while|class|import|from|export|default|new|def|async|await|try|except|catch|finally|with|as|in|of|not|and|or|is|lambda|None|True|False|true|false|null|undefined|this|self|public|private|static|void|int|float|string|bool|struct|enum|match|switch|case|break|continue|raise|throw|yield|SELECT|FROM|WHERE|JOIN|INSERT|UPDATE|CREATE)\b/g;

function codeBlock(code, lang) {
  const box = el("div", null, "code"), bar = el("div", null, "codebar"), pre = el("pre"), c = el("code");
  let last = 0;
  if (code.length < 40000) {
    for (const m of code.matchAll(TOKENS)) {
      c.append(code.slice(last, m.index), el("span", m[0], m[1] ? "tc" : m[2] ? "ts" : m[3] ? "tn" : "tk"));
      last = m.index + m[0].length;
    }
  }
  c.append(code.slice(last));
  pre.append(c);
  const copy = el("button", "Copy");
  copy.onclick = async () => {
    await navigator.clipboard.writeText(code);
    copy.textContent = "Copied";
    setTimeout(() => (copy.textContent = "Copy"), 1500);
  };
  bar.append(el("span", lang || "text"));
  if (/^(html|svg)$/i.test(lang)) {
    const run = el("button", "Run");
    let frame;
    run.onclick = () => {
      if (frame) { frame.remove(); frame = null; run.textContent = "Run"; return; }
      frame = el("iframe");
      frame.title = "Running code";
      // Sandboxed: the code can't reach this page, the account or the chats.
      frame.setAttribute("sandbox", "allow-scripts");
      frame.srcdoc = code;
      box.append(frame);
      run.textContent = "Stop";
    };
    bar.append(run);
  }
  bar.append(copy);
  box.append(bar, pre);
  return box;
}

function list(lines) {
  // Nested lists, by how far each line is indented.
  const first = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/.exec(lines[0]);
  const base = first[1].length, out = el(/\d/.test(first[2]) ? "ol" : "ul");
  if (out.tagName === "OL") out.start = parseInt(first[2], 10);
  for (let i = 0; i < lines.length; ) {
    const m = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/.exec(lines[i]);
    const li = el("li"), inner = [];
    i++;
    while (i < lines.length) {
      const n = /^(\s*)([-*+]|\d+[.)])\s+/.exec(lines[i]);
      if (n && n[1].length <= base) break;
      inner.push(lines[i++]);
    }
    inline(li, (m ? m[3] : "").replace(/^\[([ xX])\]\s/, (_, x) => (x === " " ? "☐ " : "☑ ")));
    if (inner.length) {
      const least = Math.min(...inner.filter((x) => x.trim()).map((x) => /^\s*/.exec(x)[0].length));
      li.append(render(inner.map((x) => x.slice(least)).join("\n")));
    }
    out.append(li);
  }
  return out;
}

const cells = (row) => row.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
const LIST = /^\s*([-*+]|\d+[.)])\s+/;

export function render(source) {
  const out = document.createDocumentFragment(), lines = source.replace(/\r/g, "").split("\n");
  for (let i = 0; i < lines.length; ) {
    const line = lines[i];
    let m;
    if (!line.trim()) i++;
    else if ((m = /^\s*(```+|~~~+)\s*([\w+#.-]*)/.exec(line))) {
      const body = [];
      for (i++; i < lines.length && !lines[i].trim().startsWith(m[1]); i++) body.push(lines[i]);
      i++;
      out.append(codeBlock(body.join("\n"), m[2]));
    } else if ((m = /^(#{1,6})\s+(.*?)\s*#*$/.exec(line))) {
      out.append(inline(el("h" + Math.min(6, m[1].length + 2)), m[2]));
      i++;
    } else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      out.append(el("hr"));
      i++;
    } else if (line.startsWith(">")) {
      const body = [];
      while (i < lines.length && lines[i].startsWith(">")) body.push(lines[i++].replace(/^>\s?/, ""));
      const q = el("blockquote");
      q.append(render(body.join("\n")));
      out.append(q);
    } else if (line.includes("|") && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(lines[i + 1] || "") && lines[i + 1].includes("-")) {
      const wrap = el("div", null, "table"), table = el("table"), head = el("tr");
      cells(line).forEach((c) => head.append(inline(el("th"), c)));
      table.append(head);
      for (i += 2; i < lines.length && lines[i].includes("|"); i++) {
        const tr = el("tr");
        cells(lines[i]).forEach((c) => tr.append(inline(el("td"), c)));
        table.append(tr);
      }
      wrap.append(table);
      out.append(wrap);
    } else if (LIST.test(line)) {
      const body = [];
      while (i < lines.length && (LIST.test(lines[i]) || /^\s{2,}\S/.test(lines[i]) || (!lines[i].trim() && (LIST.test(lines[i + 1] || "") || /^\s{2,}\S/.test(lines[i + 1] || ""))))) body.push(lines[i++]);
      out.append(list(body));
    } else {
      const body = [];
      while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|>|\s*(```|~~~))/.test(lines[i]) && !(body.length && LIST.test(lines[i]))) body.push(lines[i++]);
      const p = el("p");
      body.forEach((t, n) => { if (n) p.append(el("br")); inline(p, t); });
      out.append(p);
    }
  }
  return out;
}
