# Giver

A tiny AI that really learns. It draws pictures and answers with what it has been taught. It is free and needs no API key.

- **Giver:** https://ympandalt-dotcom.github.io/giver/
- **Training page:** https://ympandalt-dotcom.github.io/giver/giver-train/

## How training works

1. The owner sends a lesson from the training page. It becomes a GitHub issue called "Train Giver".
2. GitHub checks that the issue came from the owner's account. Lessons from anyone else are ignored.
3. GitHub's computers run `learn.py`. It finds pictures and facts on the internet, then trains the neural network on them.
4. The new `brain.npz` is saved here, and the website uses it a few minutes later.

Lessons can also be added to `lessons.txt`, one per line:

```
learn: cat, dog
learn: car = automobile
reply: what is your favourite game => Chess!
forget: cat
practice
```

## Where it learns from

- Drawings: open icon sets through [Iconify](https://iconify.design): Noto Emoji (Google), Twemoji, Fluent Emoji, OpenMoji, EmojiOne, FxEmoji, Streamline Emojis and Flat Color Icons, under their own open licences.
- Photos (when there are no drawings) and facts: Wikipedia. Its text is under CC BY-SA.

## What to expect

Giver starts from scratch and is very small. Its pictures are 32×32 pixels, and simple things work best.

## Files

| File | What it does |
| --- | --- |
| `giver.py` | The AI: two neural networks in Python and NumPy |
| `learn.py` | Finds pictures and trains the AI |
| `brain.npz` | What the AI has learned so far |
| `.github/workflows/train.yml` | Runs `learn.py` when a lesson arrives |
| `giver-train/` | The training page |
| `index.html`, `app.js`, `worker.js`, `style.css` | The Giver website |
