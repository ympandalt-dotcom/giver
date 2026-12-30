"""
Giver's brain. Pure Python + NumPy, no AI services and no API keys.

It holds two small neural networks, both written from scratch here:

  Painter   a conditional variational autoencoder (VAE). It learns what each
            word looks like, then paints new 32x32 pictures of it.
  Talker    a text classifier. It learns which reply fits which message.

The website runs this file in the browser (through Pyodide). On a computer,
`python giver.py` rebuilds brain.npz, the starter brain.
"""
import base64
import io
import json
import re
import zlib

import numpy as np

SIZE = 32                  # pictures are SIZE x SIZE pixels
PIX = SIZE * SIZE * 3
SMALL = (SIZE // 2) ** 2 * 3
Z = 12                     # numbers that describe one picture's "style"
EMB = 16                   # numbers that describe one word
HID = 192
BATCH = 24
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
            m += 0.1 * (g - m)
            v += 0.001 * (g * g - v)
            params[k] -= (fix * m / (np.sqrt(v) + 1e-7)).astype(np.float32)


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
    ("hi", "Hi! I'm Giver. Tell me to draw something, or teach me something new."),
    ("hello there", "Hi! I'm Giver. Tell me to draw something, or teach me something new."),
    ("hey giver", "Hi! I'm Giver. Tell me to draw something, or teach me something new."),
    ("who are you", "I'm Giver, a tiny AI. I only know what I've been taught."),
    ("what is your name", "I'm Giver, a tiny AI. I only know what I've been taught."),
    ("how are you", "Happy, and ready to learn!"),
    ("are you ok", "Happy, and ready to learn!"),
    ("how do i teach you", "Open Teach, give me pictures or replies, then press Train."),
    ("how can i train you", "Open Teach, give me pictures or replies, then press Train."),
    ("thank you", "You're welcome!"),
    ("thanks", "You're welcome!"),
    ("bye", "Bye! Come back and teach me more."),
    ("goodbye", "Bye! Come back and teach me more."),
]


# ------------------------------------------------------------------- painter

class Painter:
    def __init__(self):
        self.labels = []
        self.own = {}                       # label -> list of uint8 pictures
        self.stats = np.zeros((0, 2, Z), np.float32)
        self.p = {
            "e1": weights(SMALL, HID), "e1b": zeros(HID),
            "mu": weights(HID, Z) * 0.3, "mub": zeros(Z),
            "lv": weights(HID, Z) * 0.1, "lvb": zeros(Z),
            "emb": np.zeros((0, EMB), np.float32),
            "d1": weights(Z + EMB, HID), "d1b": zeros(HID),
            "d2": weights(HID, HID), "d2b": zeros(HID),
            "d3": weights(HID, PIX) * 0.3, "d3b": zeros(PIX),
        }
        self.opt = None

    def add_label(self, label):
        if label not in self.labels:
            self.labels.append(label)
            new = rng.standard_normal((1, EMB)).astype(np.float32)
            self.p["emb"] = np.vstack([self.p["emb"], new])
            blank = np.stack([np.zeros((1, Z)), np.ones((1, Z))], 1)
            self.stats = np.vstack([self.stats, blank]).astype(np.float32)
            self.opt = None

    def forget(self, label):
        i = self.labels.index(label)
        self.labels.pop(i)
        self.own.pop(label, None)
        self.p["emb"] = np.delete(self.p["emb"], i, 0)
        self.stats = np.delete(self.stats, i, 0)
        self.opt = None

    def example(self, label):
        mine = self.own.get(label)
        if not mine:
            return starter_picture(label)
        x = mine[rng.integers(len(mine))].reshape(SIZE, SIZE, 3) / 255
        # Small nudges and brightness changes, so it learns more from less.
        x = np.pad(x, ((1, 1), (1, 1), (0, 0)), mode="edge")
        a, b = rng.integers(0, 3, 2)
        x = x[a:a + SIZE, b:b + SIZE] * rng.uniform(0.94, 1.06)
        return np.clip(x, 0, 1).reshape(-1).astype(np.float32)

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

    def step(self):
        """Look at a handful of pictures and learn from the mistakes."""
        p, n = self.p, BATCH
        if self.opt is None:
            self.opt = Adam(0.002)
        ids = rng.integers(0, len(self.labels), n)
        x = np.stack([self.example(self.labels[i]) for i in ids])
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
        """Remember which styles belong to each word, for painting later."""
        for i, label in enumerate(self.labels):
            x = np.stack([self.example(label) for _ in range(24)])
            mu = self.encode(x)[2]
            self.stats[i] = mu.mean(0), mu.std(0) + 0.05

    def paint(self, labels, wild=1.0):
        ids = [self.labels.index(w) for w in labels]
        mean, std = self.stats[ids].mean(0)
        z = mean + std * rng.standard_normal(Z) * wild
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
        f = fingerprint(text)
        # If nothing it was taught looks similar, be honest about it.
        if self.seen is None or (self.seen @ f).max() < 0.45:
            return None
        o = np.tanh(f @ self.w1) @ self.w2
        q = np.exp(o - o.max())
        q /= q.sum()
        q[q < q.max() * 0.4] = 0
        return self.replies[rng.choice(len(q), p=q / q.sum())]


# --------------------------------------------------------------- whole brain

DRAW = re.compile(
    r"\b(draw|paint|make|create|generate|show|picture|image|img|photo|pic)\b"
    r"|ارسم|صورة|رسم", re.I)
SKIP = set("draw paint make create generate show me a an the of some picture image "
           "img photo pic please can could you u i want to and with new for".split())


class Brain:
    def __init__(self):
        self.painter, self.talker = Painter(), Talker()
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
        arrays["stats"] = p.stats
        counts = {k: len(v) for k, v in p.own.items()}
        for i, k in enumerate(p.own):
            arrays[f"own_{i}"] = np.stack(p.own[k])
        meta = {"v": 1, "labels": p.labels, "own": counts,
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
        p.labels, p.stats = list(meta["labels"]), f["stats"]
        for k, old in p.p.items():
            new = f["w_" + k].astype(np.float32)
            if k != "emb" and new.shape != old.shape:
                raise ValueError("this brain has a different size")
            p.p[k] = new
        for i, k in enumerate(meta["own"]):
            p.own[k] = list(f[f"own_{i}"])
        b.talker.pairs = [tuple(x) for x in meta["pairs"]]
        b.talker.train()
        b.steps = meta["steps"]
        return b

    def find_labels(self, text):
        t = f" {tidy(text)} "
        found = []
        for w in sorted(self.painter.labels, key=len, reverse=True):
            for form in (w, w + "s", w + "es"):
                if f" {form} " in t:
                    t = t.replace(f" {form} ", " ")
                    found.append(w)
                    break
        return found

    def answer(self, text):
        known = self.find_labels(text)
        left = [w for w in tidy(text).split() if w not in SKIP]
        wants_picture = DRAW.search(text)
        if known and (wants_picture or len(left) <= len(known)):
            pics = [b64(self.painter.paint(known)) for _ in range(4)]
            name = " + ".join(known)
            return {"text": name, "pics": pics}
        said = self.talker.reply(text)
        if said:
            return {"text": said}
        if wants_picture and left:
            return {"text": f"I haven't learned to draw “{' '.join(left)}” yet. "
                            "Show me a few in Teach, then press Train.",
                    "teach": "picture", "word": " ".join(left)}
        return {"text": "I don't know how to answer that yet. "
                        "Want to teach me a reply?", "teach": "reply", "word": text}

    def status(self):
        p = self.painter
        return {"labels": [{"name": w, "mine": len(p.own.get(w, []))} for w in p.labels],
                "pairs": self.talker.pairs, "steps": self.steps}


# ---------------------------------------------------- messages from the site

def b64(a):
    return base64.b64encode(bytes(a)).decode()


brain = None


def handle(message):
    """The website sends JSON in and gets JSON back."""
    global brain
    m = json.loads(message)
    op, out = m["op"], {}
    if op == "load":
        brain = Brain.load(base64.b64decode(m["data"]))
    elif op == "save":
        out["data"] = b64(brain.save())
    elif op == "ask":
        return json.dumps(brain.answer(m["text"]))
    elif op == "add_pictures":
        name = tidy(m["name"])
        if not name:
            raise ValueError("give the picture a name first")
        p = brain.painter
        p.add_label(name)
        for data in m["pics"]:
            pic = np.frombuffer(base64.b64decode(data), np.uint8)
            if pic.size != PIX:
                raise ValueError("that picture has the wrong size")
            p.own.setdefault(name, []).append(pic)
        out["name"] = name
    elif op == "add_reply":
        q, r = m["say"].strip(), m["reply"].strip()
        if not tidy(q) or not r:
            raise ValueError("fill in both boxes first")
        brain.talker.pairs.append((q, r))
        brain.talker.train()
    elif op == "forget_label":
        brain.painter.forget(m["name"])
    elif op == "forget_pair":
        brain.talker.pairs.remove((m["say"], m["reply"]))
        brain.talker = _retrained(brain.talker.pairs)
    elif op == "train":
        if not brain.painter.labels:
            raise ValueError("teach me a picture first")
        miss = [brain.painter.step() for _ in range(m["steps"])]
        brain.steps += len(miss)
        out["miss"] = sum(miss) / len(miss)
        if m.get("peek") or m.get("last"):
            brain.painter.learn_styles()
            names = brain.painter.labels[-8:]
            out["peek"] = [{"name": w, "pic": b64(brain.painter.paint([w], 0.5))}
                           for w in names]
    out["status"] = brain.status()
    return json.dumps(out)


def _retrained(pairs):
    t = Talker()
    t.pairs = pairs
    t.train()
    return t


if __name__ == "__main__":
    rng = np.random.default_rng(7)
    b = Brain.starter()
    total = 6000
    for i in range(total):
        if i == int(total * 0.7):
            b.painter.opt.lr = 0.0006
        miss = b.painter.step()
        if i % 500 == 0:
            print(f"step {i}: average miss {miss:.4f}")
    b.painter.learn_styles()
    b.steps = total
    with open("brain.npz", "wb") as f:
        f.write(b.save())
    print("saved brain.npz")
