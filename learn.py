"""
Giver's teacher. GitHub runs this (see .github/workflows/train.yml) when the
owner sends a lesson. It finds pictures on the internet, trains the neural
network on them, and saves the result to brain.npz.

A lesson is plain text, one instruction per line:
    learn: cat, dog
    learn: car = automobile      (call it car, search for automobile)
    reply: what is your favourite game => Chess!
    forget: cat
    practice
"""
import datetime
import io
import json
import os
import re
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image, ImageOps

import giver

ICON_SETS = ["noto", "twemoji", "fluent-emoji-flat", "openmoji", "noto-v1", "emojione",
             "emojione-v1", "fxemoji", "streamline-emojis", "flat-color-icons"]
PICTURES = 12               # most pictures to study for one word
MAX_WORDS = 8               # most new words in one training session
AGENT = "GiverTrainer/1.0 (https://github.com/ympandalt-dotcom/giver)"
PHOTO = re.compile(r"https://github\.com/user-attachments/assets/[\w-]+")
S = giver.SIZE


def get(url, headers=None, data=None, method=None):
    req = urllib.request.Request(url, data, {"User-Agent": AGENT, **(headers or {})},
                                 method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(15_000_000)


def get_json(url, **query):
    return json.loads(get(url + "?" + urllib.parse.urlencode(query)))


def shrink(data):
    """Turn any picture into the small square that Giver studies."""
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGBA")
    white = Image.new("RGBA", im.size, "white")
    im = Image.alpha_composite(white, im).convert("RGB")
    return np.asarray(ImageOps.fit(im, (S, S), Image.LANCZOS)).reshape(-1)


def collect(items, load):
    pics = []
    for item in items:
        if len(pics) == PICTURES:
            break
        try:
            pics.append(shrink(load(item)))
        except Exception as e:
            print(f"  skipped {item}: {e}")
    return pics


def find_drawings(word):
    """Free colour drawings, from open icon sets (Google's Noto and others)."""
    import cairosvg
    slug = word.replace(" ", "-")
    icons = get_json("https://api.iconify.design/search", query=word, limit=100,
                     prefixes=",".join(ICON_SETS))["icons"]
    # Exact names first, then the closest names that contain the word.
    names = [i for i in icons if f"-{slug}-" in f"-{i.split(':')[1]}-"]
    names.sort(key=lambda i: len(i.split(":")[1]))
    exact = [i for i in names if i.split(":")[1] == slug]
    if len(exact) >= 3:
        names = exact
    return collect(names, lambda i: cairosvg.svg2png(
        get(f"https://api.iconify.design/{i.replace(':', '/')}.svg?height=128")))


def find_photos(word):
    """Main photos of the Wikipedia articles that match the word."""
    pages = get_json("https://en.wikipedia.org/w/api.php", action="query", format="json",
                     formatversion=2, generator="search", gsrsearch=word, gsrlimit=PICTURES,
                     prop="pageimages", piprop="thumbnail", pithumbsize=330
                     ).get("query", {}).get("pages", [])
    pages.sort(key=lambda p: p["index"])
    return collect([p["thumbnail"]["source"] for p in pages if "thumbnail" in p], get)


def find_fact(word):
    pages = get_json("https://en.wikipedia.org/w/api.php", action="query", format="json",
                     formatversion=2, prop="extracts|pageprops", exintro=1, explaintext=1,
                     exsentences=1, redirects=1, titles=word)["query"]["pages"]
    text = pages[0].get("extract", "").strip()
    if not text or "disambiguation" in pages[0].get("pageprops", {}):
        return None
    return text[:400] + " (from Wikipedia)"


def study(brain, lesson):
    """Carry out one lesson. Returns what happened, one line per instruction."""
    p, notes, new = brain.painter, [], []
    photos = PHOTO.findall(lesson)
    for line in lesson.splitlines():
        kind, _, rest = line.strip().partition(":")
        kind, rest = kind.strip().lower(), rest.strip()
        if kind == "learn":
            search = {}
            for part in rest.split(","):
                word, _, other = part.partition("=")
                if giver.tidy(word):
                    search[giver.tidy(word)] = giver.tidy(other) or giver.tidy(word)
            words = list(search)
            for word in words[:MAX_WORDS]:
                pics, where = [], ""
                if photos:
                    pics, where = collect(photos, get), "your photos"
                    photos = []
                else:
                    for find, where in ((find_drawings, "drawings"), (find_photos, "photos")):
                        try:
                            pics = find(search[word])
                        except Exception as e:
                            print(f"  {find.__name__} failed: {e}")
                        if len(pics) >= 3:
                            break
                if pics:
                    p.add_label(word)
                    p.own[word] = pics
                    new.append(word)
                    notes.append(f"Studied {len(pics)} {where} of “{word}”.")
                else:
                    notes.append(f"Found no pictures of “{word}”.")
                try:
                    fact = find_fact(word)
                    if fact:
                        brain.facts[word] = fact
                except Exception as e:
                    print(f"  no fact for {word}: {e}")
            if len(words) > MAX_WORDS:
                notes.append(f"Left out: {', '.join(words[MAX_WORDS:])}. "
                             f"{MAX_WORDS} words at a time is the limit.")
        elif kind == "reply" and "=>" in rest:
            say, answer = (t.strip() for t in rest.split("=>", 1))
            if giver.tidy(say) and answer:
                pairs = brain.talker.pairs
                pairs[:] = [x for x in pairs if giver.tidy(x[0]) != giver.tidy(say)]
                pairs.append((say, answer))
                notes.append(f"Learned a reply to “{say}”.")
        elif kind == "forget":
            word = giver.tidy(rest)
            if word in p.labels and len(p.labels) > 1:
                p.forget(word)
                notes.append(f"Forgot how to draw “{word}”.")
            brain.facts.pop(word, None)
            pairs = brain.talker.pairs
            kept = [x for x in pairs if giver.tidy(x[0]) != word]
            if len(kept) < len(pairs):
                pairs[:] = kept
                notes.append(f"Forgot the reply to “{rest}”.")
        elif kind == "practice":
            new.append("")
            notes.append("Practised everything it knows.")
    return notes or ["Nothing to learn in that lesson."], new


def train(brain, rounds):
    """The real learning: thousands of small corrections to the network."""
    p = brain.painter
    for i in range(rounds):
        if i == int(rounds * 0.7):
            p.opt.lr = 0.0006
        miss = p.step()
        if i % 500 == 0 or i == rounds - 1:
            print(f"step {i}: average miss {miss:.4f}", flush=True)
    p.learn_styles()
    brain.steps += rounds
    return miss


def sheet(brain, words):
    """A picture of what Giver paints now: one row per word."""
    rows = [np.concatenate([brain.painter.paint([w]).reshape(S, S, 3) for _ in range(6)], 1)
            for w in words]
    im = Image.fromarray(np.concatenate(rows))
    return im.resize((im.width * 3, im.height * 3), Image.NEAREST)


def github(path, body=None, method=None):
    return json.loads(get(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{path}",
        {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
         "Accept": "application/vnd.github+json"},
        json.dumps(body).encode() if body else None, method))


def waiting_lessons():
    """Lessons in lessons.txt, plus open "Train Giver" issues from the owner only."""
    lessons = []
    with open("lessons.txt", encoding="utf-8") as f:
        text = "\n".join(x for x in f.read().splitlines() if not x.startswith("#")).strip()
    if text:
        lessons.append((None, text))
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    for i in reversed(github(f"issues?state=open&per_page=50&creator={owner}")):
        if (i["user"]["login"] == owner and "pull_request" not in i
                and i["title"].lower().startswith("train giver")):
            lessons.append((i["number"], i["body"] or ""))
    return lessons


def main():
    with open("brain.npz", "rb") as f:
        brain = giver.Brain.load(f.read())
    lessons, done, new = waiting_lessons(), [], []
    if not lessons:
        return print("No lessons waiting.")
    for number, text in lessons:
        notes, words = study(brain, text)
        print("\n".join(notes))
        done.append({"issue": number, "notes": notes})
        new += words
    miss = None
    if new:
        miss = train(brain, min(3000 + 700 * len(new), 12000))
    brain.talker.train()

    labels = brain.painter.labels
    show = [w for w in dict.fromkeys(new) if w in labels][-8:] or labels[-8:]
    sheet(brain, show).save("giver-train/latest.png")
    with open("brain.npz", "wb") as f:
        f.write(brain.save())
    path = "giver-train/progress.json"
    with open(path, encoding="utf-8") as f:
        progress = json.load(f)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    progress["history"] = ([{"when": now, "notes": d["notes"]} for d in reversed(done)]
                           + progress["history"])[:30]
    progress.update(words=labels, replies=[q for q, _ in brain.talker.pairs],
                    steps=brain.steps, latest=show)
    if miss is not None:
        progress["miss"] = round(miss, 4)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(progress, f, ensure_ascii=False, indent=1)
    with open("lessons.txt", "w", encoding="utf-8") as f:
        f.write("# Lessons waiting to be learned. Emptied after each training.\n")
    with open("/tmp/done.json", "w", encoding="utf-8") as f:
        json.dump(done, f)


def report():
    """After the new brain is safely saved, answer and close the issues."""
    if not os.path.exists("/tmp/done.json"):
        return
    with open("/tmp/done.json", encoding="utf-8") as f:
        for d in json.load(f):
            if d["issue"]:
                n = d["issue"]
                github(f"issues/{n}/comments", {"body": "\n".join(d["notes"])
                       + "\n\nGiver's brain is updated on the website."})
                github(f"issues/{n}", {"state": "closed"}, "PATCH")


if __name__ == "__main__":
    import sys
    report() if "report" in sys.argv else main()
