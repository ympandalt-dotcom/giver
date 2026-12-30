"""
Giver's teacher. GitHub runs this (see .github/workflows/train.yml) when the
owner sends a lesson. It finds pictures on the internet, trains the neural
network on them, and saves the result to brain.npz.

A lesson is plain text, one instruction per line:
    learn: cat, dog
    learn: car = automobile      (call it car, search for automobile)
    reply: what is your favourite game => Chess!
    word: serendipity, brave    (learn what they mean, without drawing)
    forget: cat
    practice
    practice: 60                (minutes)
    learn: everything           (over 1,000 things from the icon packs)
"""
import datetime
import io
import json
import os
import re
import subprocess
import tarfile
import time
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image, ImageOps

import giver

ICON_SETS = ["noto", "twemoji", "fluent-emoji-flat", "openmoji", "noto-v1", "emojione",
             "emojione-v1", "fxemoji", "streamline-emojis", "flat-color-icons"]
PICTURES = 12               # most pictures to study for one word
PACKS = ["noto", "twemoji", "fluent-emoji-flat", "emojione", "noto-v1", "openmoji"]
GROUPS = ["Animals & Nature", "Food & Drink", "Objects", "Travel & Places", "Activities",
          "Smileys & Emotion", "People & Body", "Flags"]
MOST = 1200                 # most things to learn from the packs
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


def npm(package):
    """Download a free data package and return its folder."""
    folder = "/tmp/packs/" + package.replace("/", "_")
    if not os.path.exists(folder):
        os.makedirs(folder)
        name = subprocess.run(["npm", "pack", "--silent", package], cwd=folder, check=True,
                              capture_output=True, text=True).stdout.split()[-1]
        with tarfile.open(os.path.join(folder, name)) as t:
            t.extractall(folder, filter="data")
    return folder + "/package/"


def read_pack(name):
    folder = npm("@iconify-json/" + name)
    with open(folder + "icons.json", encoding="utf-8") as f:
        pack = json.load(f)
    with open(folder + "metadata.json", encoding="utf-8") as f:
        pack["categories"] = json.load(f).get("categories", {})
    return pack


def pack_svg(pack, name):
    name = pack.get("aliases", {}).get(name, {}).get("parent", name)
    icon = pack["icons"].get(name)
    if not icon:
        return None
    w = icon.get("width", pack.get("width", 16))
    h = icon.get("height", pack.get("height", 16))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{w}" height="{h}" viewBox="{icon.get("left", 0)} {icon.get("top", 0)} {w} {h}">'
            f'{icon["body"]}</svg>')


def render(svg):
    import cairosvg
    try:
        return shrink(cairosvg.svg2png(svg.encode(), output_width=96, output_height=96))
    except Exception:
        return None


def everything(packs, known):
    """Choose what to learn: things that at least 3 packs have drawn."""
    chosen = []
    for group in GROUPS:
        for name in packs["noto"]["categories"].get(group, []):
            word = giver.tidy(name)
            if ("skin-tone" in name or word in known or word in chosen
                    or sum(pack_svg(p, name) is not None for p in packs.values()) < 3):
                continue
            chosen.append(word)
    return chosen[:MOST]


def pack_pictures(packs, words):
    from multiprocessing import Pool
    jobs = [(w, svg) for w in words for p in packs.values()
            if (svg := pack_svg(p, w.replace(" ", "-")))]
    with Pool() as pool:
        drawn = pool.map(render, [svg for _, svg in jobs], chunksize=20)
    pics = {}
    for (w, _), d in zip(jobs, drawn):
        if d is not None:
            pics.setdefault(w, []).append(d)
    return {w: np.stack(v) for w, v in pics.items()}


# Which kinds of meaning (WordNet file numbers) fit each group of pictures.
KINDS = {"Animals & Nature": ["05", "20", "17", "19", "13"], "Food & Drink": ["13", "20", "06"],
         "Objects": ["06", "10", "27", "08"], "Travel & Places": ["06", "17", "15", "19", "28"],
         "Activities": ["06", "04", "10"], "Smileys & Emotion": ["18", "08", "06"],
         "People & Body": ["18", "08", "04", "06"], "Flags": ["15"]}
RUDE = re.compile(r"slur|offensive|disparag|derogat|slang|obscen|vulgar|sexual|contempt", re.I)
BETTER = {
    "hammer": "a hand tool with a heavy head and a handle, used for hitting nails",
    "black cat": "a cat with black fur, said in some stories to bring luck, good or bad",
    "peacock": "a male peafowl, a bird with a huge, colourful fan of tail feathers",
    "dolphin": "a clever sea mammal with a beak-like snout that breathes air",
    "jellyfish": "a soft, umbrella-shaped sea animal with stinging tentacles",
    "banana": "a long curved fruit with yellow skin and soft sweet flesh",
    "bikini": "a two-piece swimsuit",
    "coral": "tiny sea animals whose hard skeletons build up into reefs",
}


def wordnet(groups):
    """Meanings for words (word -> picture group) from WordNet, a free
    dictionary by Princeton University, choosing the sense that fits the picture."""
    folder = npm("wordnet-db") + "dict/"
    want = {w.replace(" ", "_"): w for w in groups}
    found = {w: f"{w.capitalize()}: {t}." for w, t in BETTER.items() if w in groups}
    with open(folder + "index.noun", encoding="utf-8") as f, open(folder + "data.noun", "rb") as data:
        for line in f:
            part = line.split()
            if line[0] == " " or part[0] not in want or want[part[0]] in found:
                continue
            word, senses = want[part[0]], []
            for at in part[6 + int(part[3]):]:
                data.seek(int(at))
                info, gloss = data.readline().decode().split(" | ", 1)
                kind = info.split()[1]
                gloss = re.split(r'[;:] "', gloss)[0].strip()
                if kind in KINDS[groups[word]] and not RUDE.search(gloss):
                    senses.append((KINDS[groups[word]].index(kind), len(senses), gloss))
            if senses:
                found[word] = f"{word.capitalize()}: {min(senses)[2]}."
    return found


def learn_meanings(brain):
    """Meanings for every word whose pictures come from the packs."""
    groups = {giver.tidy(n): g for g, names in read_pack("noto")["categories"].items()
              for n in names if g in KINDS}
    facts = wordnet({w: groups[w] for w in brain.packs if w in groups})
    brain.facts.update(facts)
    return len(facts)


def dictionary(word):
    data = json.loads(get("https://api.dictionaryapi.dev/api/v2/entries/en/"
                          + urllib.parse.quote(word)))
    m = data[0]["meanings"][0]
    return (f"{word.capitalize()} ({m['partOfSpeech']}): "
            f"{m['definitions'][0]['definition']} (from Wiktionary)")


def find_fact(word):
    pages = get_json("https://en.wikipedia.org/w/api.php", action="query", format="json",
                     formatversion=2, prop="extracts|pageprops", exintro=1, explaintext=1,
                     exsentences=1, redirects=1, titles=word)["query"]["pages"]
    text = pages[0].get("extract", "").strip()
    if not text or "disambiguation" in pages[0].get("pageprops", {}):
        return None
    return text[:400] + " (from Wikipedia)"


def study(brain, own, lesson):
    """Carry out one lesson. Returns notes, words to focus on, and minutes to train."""
    p, notes, new, minutes = brain.painter, [], [], 0
    photos = PHOTO.findall(lesson)
    for line in lesson.splitlines():
        kind, _, rest = line.strip().partition(":")
        kind, rest = kind.strip().lower(), rest.strip()
        if kind == "learn" and rest.lower() == "everything":
            packs = {n: read_pack(n) for n in PACKS}
            words = everything(packs, p.labels)
            for w in words:
                p.add_label(w)
            brain.packs += words
            meanings = learn_meanings(brain)
            minutes = max(minutes, 45)
            notes.append(f"Studied {len(words):,} new things from {len(PACKS)} icon packs, "
                         f"and {meanings:,} meanings from the dictionary.")
        elif kind == "learn":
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
                    own[word] = np.stack(pics)
                    if word in brain.packs:
                        brain.packs.remove(word)
                    new.append(word)
                    notes.append(f"Studied {len(pics)} {where} of “{word}”.")
                else:
                    notes.append(f"Found no pictures of “{word}”.")
                try:
                    fact = find_fact(word) or dictionary(word)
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
        elif kind == "word":
            for word in filter(None, map(giver.tidy, rest.split(",")[:50])):
                try:
                    brain.facts[word] = dictionary(word)
                    notes.append(f"Learned what “{word}” means.")
                except Exception as e:
                    print(f"  dictionary: {word}: {e}")
                    notes.append(f"“{word}” isn't in the dictionary.")
        elif kind == "forget":
            word = giver.tidy(rest)
            if word in p.labels and len(p.labels) > 1:
                p.forget(word)
                own.pop(word, None)
                if word in brain.packs:
                    brain.packs.remove(word)
                notes.append(f"Forgot how to draw “{word}”.")
            brain.facts.pop(word, None)
            pairs = brain.talker.pairs
            kept = [x for x in pairs if giver.tidy(x[0]) != word]
            if len(kept) < len(pairs):
                pairs[:] = kept
                notes.append(f"Forgot the reply to “{rest}”.")
        elif kind == "practice":
            asked = int(rest) if rest.isdecimal() else 15
            minutes = min(max(asked, 1), 240)
            notes.append(f"Practised everything for {minutes} minutes.")
            if brain.packs:
                notes.append(f"Checked {learn_meanings(brain):,} meanings.")
    if new:
        minutes = max(minutes, 6)
    return notes or ["Nothing to learn in that lesson."], new, minutes


def all_pictures(brain, own):
    """Every picture Giver studies, for every word it can draw."""
    pics = {w: np.stack([(giver.starter_picture(w) * 255).astype(np.uint8) for _ in range(60)])
            for w in giver.STARTERS if w in brain.painter.labels}
    if brain.packs:
        pics.update(pack_pictures({n: read_pack(n) for n in PACKS}, brain.packs))
    pics.update(own)
    for w in [w for w in brain.painter.labels if w not in pics]:
        print("  no pictures any more for", w)
        brain.painter.forget(w)
    return pics


def train(brain, pictures, minutes, focus=(), start=0.001):
    """The real learning: thousands of small corrections to the network."""
    p = brain.painter
    p.study(pictures)
    print(f"{len(p.pool):,} pictures of {len(p.labels):,} things, {minutes} minutes", flush=True)
    focus = [p.labels.index(w) for w in focus if w in p.labels]
    p.opt = giver.Adam(start)
    begin, i, part, miss = time.time(), 0, 0, None
    while part < 1:
        part = (time.time() - begin) / (minutes * 60)
        # Big corrections first, tiny ones at the end.
        p.opt.lr = start * (0.03 + 0.97 * (1 + np.cos(np.pi * min(part, 1))) / 2)
        m = p.step(focus)
        miss = m if miss is None else miss * 0.99 + m * 0.01
        if i % 1000 == 0:
            print(f"step {i}: average miss {miss:.4f}", flush=True)
        i += 1
    p.learn_styles()
    brain.steps += i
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
    own = {}
    if os.path.exists("pictures.npz"):
        with np.load("pictures.npz", allow_pickle=False) as f:
            own = {k: f[k] for k in f.files}
    before = len(brain.painter.labels)
    lessons, done, new, minutes = waiting_lessons(), [], [], 0
    if not lessons:
        return print("No lessons waiting.")
    for number, text in lessons:
        notes, words, wants = study(brain, own, text)
        print("\n".join(notes))
        done.append({"issue": number, "notes": notes})
        new += words
        minutes = max(minutes, wants)
    miss = None
    if minutes:
        much_new = len(brain.painter.labels) > before + 100
        miss = train(brain, all_pictures(brain, own), minutes, new, 0.002 if much_new else 0.001)
        np.savez_compressed("pictures.npz", **own)
    brain.talker.train()

    labels = brain.painter.labels
    show = [w for w in dict.fromkeys(new) if w in labels][-8:] or list(giver.rng.choice(labels, 8, replace=False))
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
                    meanings=len(brain.facts),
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
