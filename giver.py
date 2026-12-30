"""
Giver's brain. Pure Python + NumPy, no AI services and no API keys.

It holds two small neural networks, both written from scratch here:

  Painter   a conditional variational autoencoder (VAE). It learns what each
            word looks like, then paints new 32x32 pictures of it.
  Talker    a text classifier. It learns which reply fits which message.

The website runs this file in the browser (through Pyodide) to draw and reply.
learn.py runs it on GitHub's computers to train. It also has a calculator, and
asks the website to look in an online dictionary for words it doesn't know.
"""
import ast
import base64
import io
import json
import math
import operator
import re
import zlib

import numpy as np

SIZE = 32                  # pictures are SIZE x SIZE pixels
PIX = SIZE * SIZE * 3
SMALL = (SIZE // 2) ** 2 * 3
Z = 16                     # numbers that describe one picture's "style"
EMB = 48                   # numbers that describe one word
HID = 512                  # brain cells in the first layers
WIDE = 768                 # brain cells in the last layer
BATCH = 64
KEEP = 6                   # example styles remembered for each word
FEATS = 1024               # size of the text fingerprint
rng = np.random.default_rng()


# ---------------------------------------------------------------- maths bits

def relu(x):
    return np.maximum(x, 0)


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


def weights(a, b):
    return (rng.standard_normal((a, b)) * np.sqrt(2 / a)).astype(np.float32)


def zeros(n):
    return np.zeros(n, np.float32)


class Adam:
    """The optimiser: nudges every weight a little to reduce the mistakes."""

    def __init__(self, lr):
        self.lr, self.t, self.m, self.v = lr, 0, {}, {}

    def step(self, params, grads):
        self.t += 1
        fix = self.lr * np.sqrt(1 - 0.999 ** self.t) / (1 - 0.9 ** self.t)
        for k, g in grads.items():
            m = self.m.setdefault(k, np.zeros_like(params[k]))
            v = self.v.setdefault(k, np.zeros_like(params[k]))
            m *= 0.9
            m += 0.1 * g
            v *= 0.999
            v += 0.001 * g * g
            params[k] -= np.float32(fix) * m / (np.sqrt(v) + np.float32(1e-7))


# ------------------------------------------------------------ starter shapes

_yy, _xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) + 0.5


def _col(r, g, b, jitter=0.08):
    return np.clip(np.array([r, g, b]) + rng.uniform(-jitter, jitter, 3), 0, 1)


def _paint(img, dist, colour):
    """Fill where dist < 0, with a soft one-pixel edge."""
    a = np.clip(0.5 - dist, 0, 1)[..., None]
    img[:] = img * (1 - a) + a * colour


def _circle(cx, cy, r):
    return np.hypot(_xx - cx, _yy - cy) - r


def _box(x0, y0, x1, y1):
    return np.maximum.reduce([x0 - _xx, _xx - x1, y0 - _yy, _yy - y1])


def _triangle(cx, top, base, half):
    slope = half / (base - top)
    side = (np.abs(_xx - cx) - (_yy - top) * slope) / np.hypot(1, slope)
    return np.maximum(side, _yy - base)


def starter_picture(label):
    """Draw one random example of a starter word."""
    u = rng.uniform
    cx, cy = 16 + u(-1.5, 1.5), 16 + u(-1.5, 1.5)
    img = np.ones((SIZE, SIZE, 3), np.float32)
    ang = np.arctan2(_yy - cy, _xx - cx)
    dist = np.hypot(_xx - cx, _yy - cy)
    if label == "sun":
        img[:] = _col(0.55, 0.82, 0.97)
        r = u(6, 8)
        _paint(img, dist - (r + 3 + 2.5 * np.cos(ang * 8)), _col(1, 0.7, 0.15))
        _paint(img, _circle(cx, cy, r), _col(1, 0.87, 0.2))
    elif label == "flower":
        img[:] = _col(0.9, 0.97, 0.88, 0.03)
        _paint(img, _box(cx - 1, cy, cx + 1, 31), _col(0.2, 0.6, 0.25))
        petals = [(0.95, 0.3, 0.45), (0.6, 0.35, 0.85), (0.98, 0.55, 0.2)]
        _paint(img, np.hypot(_xx - cx, _yy - cy + 4)
               - (7 + 2.4 * np.cos(np.arctan2(_yy - cy + 4, _xx - cx) * 5 + 1.57)),
               _col(*petals[rng.integers(3)]))
        _paint(img, _circle(cx, cy - 4, 2.8), _col(1, 0.85, 0.25))
    elif label == "house":
        img[:] = _col(0.7, 0.87, 0.97)
        _paint(img, _yy * -1 + 26, _col(0.4, 0.72, 0.35))
        w = u(7.5, 9.5)
        _paint(img, _box(cx - w, 14, cx + w, 28), _col(0.96, 0.87, 0.7))
        _paint(img, _triangle(cx, u(3, 5.5), 15, w + 2.5), _col(0.82, 0.27, 0.22))
        _paint(img, _box(cx - 2, 20, cx + 2, 28), _col(0.45, 0.28, 0.18))
        _paint(img, _box(cx + 3.8, 17, cx + 6.6, 20), _col(0.35, 0.6, 0.85))
    elif label == "tree":
        img[:] = _col(0.75, 0.9, 0.98)
        _paint(img, _yy * -1 + 28, _col(0.45, 0.75, 0.35))
        _paint(img, _box(cx - 1.8, 16, cx + 1.8, 29), _col(0.45, 0.3, 0.18))
        leaf = _col(0.18, 0.55, 0.25)
        for dx, dy, r in ((-4.5, -2, 5.5), (4.5, -2, 5.5), (0, -6, 6.5)):
            _paint(img, _circle(cx + dx, cy + dy, r + u(-0.6, 0.6)), leaf)
    elif label == "heart":
        img[:] = _col(1, 0.93, 0.94, 0.03)
        s = u(8.5, 11)
        x, y = (_xx - cx) / s, -(_yy - cy) / s + 0.1
        f = (x * x + y * y - 0.75) ** 3 - x * x * y ** 3 * 1.4
        _paint(img, np.sign(f) * np.abs(f) ** (1 / 3) * s * 0.8, _col(0.9, 0.15, 0.3))
    elif label == "star":
        img[:] = _col(0.12, 0.14, 0.35, 0.05)
        turn = np.mod(ang + np.pi / 2 + np.pi / 5, 2 * np.pi / 5) - np.pi / 5
        r = u(11, 13.5)
        px, py = dist * np.cos(turn), dist * np.abs(np.sin(turn))
        ex, ey = r * 0.42 * np.cos(np.pi / 5), r * 0.42 * np.sin(np.pi / 5)
        nx, ny = ey, r - ex
        _paint(img, ((px - r) * nx + py * ny) / np.hypot(nx, ny), _col(1, 0.85, 0.25))
    elif label == "smile":
        img[:] = _col(0.85, 0.9, 1, 0.04)
        r = u(10, 12.5)
        _paint(img, _circle(cx, cy, r), _col(1, 0.83, 0.2))
        ink = np.array([0.2, 0.13, 0.08])
        _paint(img, _circle(cx - r * .36, cy - r * .25, 1.6), ink)
        _paint(img, _circle(cx + r * .36, cy - r * .25, 1.6), ink)
        _paint(img, np.maximum(np.abs(dist - r * .58) - 0.9, cy + r * .15 - _yy), ink)
    elif label == "fish":
        img[:] = _col(0.3, 0.68, 0.88)
        c = _col(*[(1, 0.5, 0.15), (0.98, 0.8, 0.2), (0.9, 0.3, 0.4)][rng.integers(3)])
        tail = np.maximum(np.abs(_yy - cy) - (_xx - cx - 5) * 0.85, _xx - cx - 12)
        _paint(img, tail, c * 0.85)
        _paint(img, (np.hypot((_xx - cx + 2) / 9.5, (_yy - cy) / 6.2) - 1) * 6.2, c)
        _paint(img, _circle(cx - 7, cy - 1.5, 1.4), np.array([0.05, 0.08, 0.15]))
    return np.clip(img, 0, 1).reshape(-1).astype(np.float32)


STARTERS = ["sun", "flower", "house", "tree", "heart", "star", "smile", "fish"]

STARTER_REPLIES = [
    ("hi", "Hi! I'm Giver. Tell me to draw something."),
    ("hello there", "Hi! I'm Giver. Tell me to draw something."),
    ("hey giver", "Hi! I'm Giver. Tell me to draw something."),
    ("who are you", "I'm Giver, a tiny AI. I only know what I've been taught."),
    ("what is your name", "I'm Giver, a tiny AI. I only know what I've been taught."),
    ("how are you", "Happy, and ready to learn!"),
    ("are you ok", "Happy, and ready to learn!"),
    ("how do i teach you", "Only my owner can teach me, on the giver-train page."),
    ("how can i train you", "Only my owner can teach me, on the giver-train page."),
    ("thank you", "You're welcome!"),
    ("thanks", "You're welcome!"),
    ("bye", "Bye! Come back soon."),
    ("goodbye", "Bye! Come back soon."),
]


# ------------------------------------------------------------------- painter

class Painter:
    def __init__(self):
        self.labels = []
        self.styles = np.zeros((0, KEEP, Z), np.float32)
        self.p = {
            "e1": weights(SMALL, HID), "e1b": zeros(HID),
            "mu": weights(HID, Z) * 0.3, "mub": zeros(Z),
            "lv": weights(HID, Z) * 0.1, "lvb": zeros(Z),
            "emb": np.zeros((0, EMB), np.float32),
            "d1": weights(Z + EMB, HID), "d1b": zeros(HID),
            "d2": weights(HID, WIDE), "d2b": zeros(WIDE),
            "d3": weights(WIDE, PIX) * 0.3, "d3b": zeros(PIX),
        }
        self.opt = None

    def add_label(self, label):
        if label not in self.labels:
            self.labels.append(label)
            new = rng.standard_normal((1, EMB)).astype(np.float32)
            self.p["emb"] = np.vstack([self.p["emb"], new])
            blank = np.zeros((1, KEEP, Z), np.float32)
            self.styles = np.vstack([self.styles, blank])
            self.opt = None

    def forget(self, label):
        i = self.labels.index(label)
        self.labels.pop(i)
        self.p["emb"] = np.delete(self.p["emb"], i, 0)
        self.styles = np.delete(self.styles, i, 0)
        self.opt = None

    def study(self, pictures):
        """Lay the pictures (word -> array of uint8 pictures) out for training."""
        self.labels_count = np.array([len(pictures[w]) for w in self.labels])
        self.first = np.cumsum(self.labels_count) - self.labels_count
        self.pool = np.concatenate([pictures[w] for w in self.labels])

    def pick(self, ids):
        """One random picture for each chosen word."""
        at = self.first[ids] + rng.integers(0, self.labels_count[ids])
        return self.pool[at].astype(np.float32) / 255

    def encode(self, x):
        im = x.reshape(-1, SIZE // 2, 2, SIZE // 2, 2, 3).mean((2, 4))
        s = im.reshape(len(x), -1) - 0.5
        h = relu(s @ self.p["e1"] + self.p["e1b"])
        mu = h @ self.p["mu"] + self.p["mub"]
        lv = np.clip(h @ self.p["lv"] + self.p["lvb"], -8, 4)
        return s, h, mu, lv

    def decode(self, z, emb):
        p = self.p
        inp = np.concatenate([z, emb], 1).astype(np.float32)
        h1 = relu(inp @ p["d1"] + p["d1b"])
        h2 = relu(h1 @ p["d2"] + p["d2b"])
        return inp, h1, h2, sigmoid(h2 @ p["d3"] + p["d3b"])

    def step(self, focus=None):
        """Look at a handful of pictures and learn from the mistakes.
        With focus, half of them show those words (by number)."""
        p, n = self.p, BATCH
        if self.opt is None:
            self.opt = Adam(0.002)
        ids = rng.integers(0, len(self.labels), n)
        if focus:
            ids[:n // 2] = rng.choice(focus, n // 2)
        x = self.pick(ids)
        s, h, mu, lv = self.encode(x)
        eps = rng.standard_normal(mu.shape).astype(np.float32)
        std = np.exp(lv / 2)
        inp, h1, h2, y = self.decode(mu + eps * std, p["emb"][ids])

        g = {}
        d = (y - x) * (4 / n)
        g["d3"], g["d3b"] = h2.T @ d, d.sum(0)
        d = (d @ p["d3"].T) * (h2 > 0)
        g["d2"], g["d2b"] = h1.T @ d, d.sum(0)
        d = (d @ p["d2"].T) * (h1 > 0)
        g["d1"], g["d1b"] = inp.T @ d, d.sum(0)
        d = d @ p["d1"].T
        dz = d[:, :Z]
        g["emb"] = np.zeros_like(p["emb"])
        np.add.at(g["emb"], ids, d[:, Z:])
        dmu = dz + mu / n
        dlv = dz * eps * std / 2 + (np.exp(lv) - 1) / (2 * n)
        g["mu"], g["mub"] = h.T @ dmu, dmu.sum(0)
        g["lv"], g["lvb"] = h.T @ dlv, dlv.sum(0)
        d = (dmu @ p["mu"].T + dlv @ p["lv"].T) * (h > 0)
        g["e1"], g["e1b"] = s.T @ d, d.sum(0)
        self.opt.step(p, g)
        return float(np.abs(y - x).mean())

    def learn_styles(self):
        """Remember a few styles for each word, as starting points to paint."""
        for i in range(len(self.labels)):
            self.styles[i] = self.encode(self.pick(np.full(KEEP, i)))[2]

    def paint(self, labels):
        """Mix two remembered styles, add some chance, and paint the result."""
        z = np.zeros(Z)
        ids = [self.labels.index(w) for w in labels]
        for i in ids:
            a, b = self.styles[i][rng.choice(KEEP, 2, replace=False)]
            z += (a + (b - a) * rng.uniform(0, 0.4)) / len(ids)
        z += rng.standard_normal(Z) * 0.15
        emb = self.p["emb"][ids].mean(0)
        y = self.decode(z[None].astype(np.float32), emb[None])[3][0]
        return (y * 255).astype(np.uint8)


# -------------------------------------------------------------------- talker

def tidy(text):
    return " ".join(re.findall(r"\w+", text.lower()))


def fingerprint(text):
    """Turn a message into numbers: its words and its 3-letter pieces."""
    v = np.zeros(FEATS, np.float32)
    t = tidy(text)
    for w in t.split():
        v[zlib.crc32(("w" + w).encode()) % FEATS] += 1.5
        padded = f" {w} "
        for i in range(len(padded) - 2):
            v[zlib.crc32(padded[i:i + 3].encode()) % FEATS] += 0.6
    n = np.linalg.norm(v)
    return v / n if n else v


class Talker:
    def __init__(self):
        self.pairs = []
        self.replies, self.w1, self.w2 = [], None, None
        self.seen = None

    def train(self, steps=150):
        self.replies = sorted({r for _, r in self.pairs})
        if not self.replies:
            return
        x = np.stack([fingerprint(q) for q, _ in self.pairs])
        t = np.array([self.replies.index(r) for _, r in self.pairs])
        p = {"a": weights(FEATS, 32), "b": weights(32, len(self.replies))}
        opt = Adam(0.01)
        for _ in range(steps):
            h = np.tanh(x @ p["a"])
            o = h @ p["b"]
            q = np.exp(o - o.max(1, keepdims=True))
            q /= q.sum(1, keepdims=True)
            q[np.arange(len(t)), t] -= 1
            q /= len(t)
            opt.step(p, {"b": h.T @ q, "a": x.T @ ((q @ p["b"].T) * (1 - h * h))})
        self.w1, self.w2, self.seen = p["a"], p["b"], x

    def reply(self, text):
        """The best reply, and whether the message is one it knows well."""
        f = fingerprint(text)
        # If nothing it was taught looks similar, be honest about it.
        if self.seen is None or (self.seen @ f).max() < 0.45:
            return None, False
        o = np.tanh(f @ self.w1) @ self.w2
        q = np.exp(o - o.max())
        q /= q.sum()
        q[q < q.max() * 0.4] = 0
        return self.replies[rng.choice(len(q), p=q / q.sum())], (self.seen @ f).max() > 0.8


# --------------------------------------------------------------- whole brain

DRAW = re.compile(
    r"\b(draw|paint|make|create|generate|show|picture|image|img|photo|pic)\b"
    r"|ارسم|صورة|رسم", re.I)
SKIP = set("draw paint make create generate show me a an the of some picture image "
           "img photo pic please can could you u i want to and with new for".split())


ASKING = re.compile(r"\b(what|whats|who|whos|tell|about|explain|know|define|mean|means|meaning)\b", re.I)


LOOKUP = re.compile(
    r"^(?:please |can you |could you )?(?:look up|define|definition of|meaning of|dictionary"
    r"|(?:what|whats|what s)(?: is| are| does| do)?(?: the)?(?: word)?(?: meaning of| definition of)?)"
    r" (?:the word |a |an |the )?(.+?)(?: means?)?$")


# ---------------------------------------------------------------- calculator

WORDS = [(r"^([\d.]+)\s*([+-])\s*([\d.]+)\s*%$", r"\1*(1\2\3/100)"),   # 100 - 10%
         (r"\bto the power of\b|\^", "**"), (r"\bsquare root of\b|√", "sqrt "),
         (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"), (r"\bplus\b|\badd\b", "+"),
         (r"\bminus\b|−|–", "-"), (r"\bmultiplied by\b|\btimes\b|×", "*"),
         (r"\bdivided by\b|\bover\b|÷", "/"), (r"\bmod\b", " mod "),
         (r"(?<=[\d)])\s*x\s*(?=[\d(-])", "*"), (r"(?<=\d),(?=\d{3}\b)", ""),
         (r"(?:%|\bpercent\b)\s*of\b", "/100*"), (r"%|\bpercent\b", "/100"),
         (r"\bmod\b", "%"), (r"sqrt\s*(\d+(?:\.\d+)?)", r"sqrt(\1)"),
         (r"\bpi\b|π", "(3.141592653589793)")]
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow}


def work_out(node):
    if isinstance(node, ast.Expression):
        return work_out(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = work_out(node.operand)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        a, b = work_out(node.left), work_out(node.right)
        if isinstance(node.op, ast.Pow) and abs(b) * math.log10(abs(a) + 1) > 300:
            raise OverflowError
        return OPS[type(node.op)](a, b)
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "sqrt" and len(node.args) == 1:
        return math.sqrt(work_out(node.args[0]))
    raise SyntaxError


def calculate(text):
    """Answer a sum, or return None if the message isn't one."""
    t = "".join(str(int(c)) if c.isdecimal() else c for c in text.lower()[:200])
    t = re.sub(r"^\s*(?:hey |hi |please )*(?:what'?s|what is|calculate|compute|solve|work out"
               r"|how much is|how much|calculator)?\s*", "", t).rstrip(" ?=!.")
    for pattern, new in WORDS:
        t = re.sub(pattern, new, t)
    if not re.fullmatch(r"(?:sqrt|[\d.+\-*/%()\s])+", t) or not re.search(r"\d", t):
        return None
    try:
        tree = ast.parse(t.strip(), mode="eval")
        if isinstance(tree.body, (ast.Constant, ast.UnaryOp)):
            return None
        v = work_out(tree)
        if isinstance(v, complex):
            return "That has no ordinary number as its answer."
        if isinstance(v, float):
            v = float(f"{v:.10g}")
            v = int(v) if v.is_integer() and abs(v) < 1e15 else v
        return f"{v:,}"
    except ZeroDivisionError:
        return "You can't divide by zero."
    except OverflowError:
        return "That number is too big for me."
    except ValueError:
        return "That has no ordinary number as its answer."
    except (SyntaxError, RecursionError, MemoryError):
        return None


class Brain:
    def __init__(self):
        self.painter, self.talker = Painter(), Talker()
        self.facts = {}                     # word -> a sentence about it
        self.packs = []                     # words whose pictures come from icon packs
        self.steps = 0

    @classmethod
    def starter(cls):
        b = cls()
        for w in STARTERS:
            b.painter.add_label(w)
        b.talker.pairs = list(STARTER_REPLIES)
        b.talker.train()
        return b

    def save(self):
        p, t = self.painter, self.talker
        arrays = {"w_" + k: v.astype(np.float16) for k, v in p.p.items()}
        arrays["styles"] = p.styles.astype(np.float16)
        meta = {"v": 3, "facts": self.facts, "labels": p.labels, "packs": self.packs,
                "pairs": t.pairs, "steps": self.steps}
        arrays["meta"] = np.frombuffer(json.dumps(meta).encode(), np.uint8)
        out = io.BytesIO()
        np.savez_compressed(out, **arrays)
        return out.getvalue()

    @classmethod
    def load(cls, data):
        f = np.load(io.BytesIO(data), allow_pickle=False)
        meta = json.loads(f["meta"].tobytes())
        b = cls()
        p = b.painter
        p.labels, p.styles = list(meta["labels"]), f["styles"].astype(np.float32)
        b.packs = meta["packs"]
        for k, old in p.p.items():
            new = f["w_" + k].astype(np.float32)
            if k != "emb" and new.shape != old.shape:
                raise ValueError("this brain has a different size")
            p.p[k] = new
        b.talker.pairs = [tuple(x) for x in meta["pairs"]]
        b.talker.train()
        b.steps, b.facts = meta["steps"], meta["facts"]
        return b

    def find(self, text, words):
        """Which of these words does the message mention?"""
        t = f" {tidy(text)} "
        found = []
        for w in sorted(words, key=len, reverse=True):
            for form in (w, w + "s", w + "es"):
                if f" {form} " in t:
                    t = t.replace(f" {form} ", " ")
                    found.append(w)
                    break
        return found

    def answer(self, text):
        total = calculate(text)
        if total:
            return {"text": total}
        known = self.find(text, self.painter.labels)
        left = [w for w in tidy(text).split() if w not in SKIP]
        wants_picture = DRAW.search(text)
        if known and (wants_picture or len(left) <= len(known)):
            pics = [b64(self.painter.paint(known)) for _ in range(4)]
            name = " + ".join(known)
            return {"text": name, "pics": pics}
        if ASKING.search(text):
            topics = self.find(text, self.facts)
            if topics:
                return {"text": self.facts[topics[0]]}
        word = LOOKUP.match(tidy(text))
        word = word[1] if word and len(word[1].split()) <= 3 else None
        said, sure = self.talker.reply(text)
        if said and (sure or not word):
            return {"text": said}
        if wants_picture and left:
            return {"text": f"I haven't learned to draw “{' '.join(left)}” yet."}
        out = {"text": said or "I haven't learned how to answer that yet."}
        if word:
            out["lookup"] = word            # the website asks the online dictionary
        return out


# ---------------------------------------------------- messages from the site

def b64(a):
    return base64.b64encode(bytes(a)).decode()


brain = None


def handle(message):
    """The website sends JSON in and gets JSON back."""
    global brain
    m = json.loads(message)
    if m["op"] == "load":
        brain = Brain.load(base64.b64decode(m["data"]))
        return json.dumps({"labels": brain.painter.labels})
    return json.dumps(brain.answer(m["text"]))

