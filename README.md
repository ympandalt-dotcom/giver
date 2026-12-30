# Giver

A tiny AI you train yourself. It draws pictures and learns replies. It is free, needs no API key, and runs entirely in your browser.

**Website:** https://ympandalt-dotcom.github.io/giver/

## Turn the website on

1. In this repository, open **Settings → Pages**.
2. Under **Source**, choose **Deploy from a branch**.
3. Choose branch **main** and folder **/ (root)**, then **Save**.
4. Wait a minute or two and open the link above.

## Teach it

- **Pictures:** open Teach, type a name, draw it or add photos (5 or more is best), then press Train.
- **Replies:** open Teach, choose "A reply", and fill in both boxes. It learns right away.
- **Mix things:** ask for two at once, like `draw sun and flower`.

## Share your trained Giver

What you teach stays in your own browser. To give it to everyone, open Brain, press **Download brain**, and upload the file here as `brain.npz`, replacing the old one. That file includes the pictures you taught it, so leave out private photos.

## What to expect

Giver starts from scratch and is very small, so its pictures are 32×32 pixels and it only knows what it has been taught. It is not like ChatGPT or Midjourney, which are trained on huge amounts of data. Simple shapes with bold colours work best.

## Files

| File | What it does |
| --- | --- |
| `giver.py` | The AI: two neural networks in Python and NumPy |
| `brain.npz` | What the AI has learned so far |
| `worker.js` | Runs the Python in the browser with [Pyodide](https://pyodide.org) |
| `index.html`, `style.css`, `app.js` | The website |

To rebuild the starter brain on a computer: `pip install numpy`, then `python giver.py`.
