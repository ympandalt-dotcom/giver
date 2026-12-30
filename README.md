# Giver

A free AI chat app: conversation, code, images, thinking, and API keys.

**Open it:** https://ympandalt-dotcom.github.io/giver/

## How it works

Giver is a website with no server of its own. People sign in with a free [Puter](https://puter.com) account. Puter runs the AI models, stores each person's chats, and gives everyone free credits each month.

| Giver model | Runs on |
| --- | --- |
| Giver 1 Fast | GPT-6 Luna by OpenAI |
| Giver 1 | GPT-6.1 Terra by OpenAI |
| Giver 1 Pro | Claude Opus 5.6 by Anthropic |
| Giver Image, Giver Image Pro | Nano Banana 2.1 and 3 by Google |
| Giver Sketch | A small neural network made for this project, in `giver.py` |

Change what a model runs on in `models.js`.

## Giver Cloud

Keys start with `gr-`. Creating the first one puts a small server in that person's own Puter account, so their keys use their own credits. Only a scrambled copy (a hash) of each key is stored.

## Training Giver Sketch

Lessons go in `lessons.txt`, one per line. Only the owner of this repository can send them.

```
learn: cat, dog
learn: car = automobile
word: serendipity
forget: cat
practice: 30
```

GitHub's computers run `learn.py`, which finds pictures, trains the network and saves `brain.npz`.

Pictures come from open icon sets through [Iconify](https://iconify.design) (Noto Emoji, Twemoji, Fluent Emoji, OpenMoji, EmojiOne, FxEmoji, Streamline Emojis, Flat Color Icons) and Wikipedia. Meanings come from [WordNet](https://wordnet.princeton.edu) by Princeton University, Wikipedia, and Wiktionary through [dictionaryapi.dev](https://dictionaryapi.dev).
