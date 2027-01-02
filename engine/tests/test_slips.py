"""Everyday sentences typed in a hurry, with one slip each: two letters swapped, one left out, typed twice
or the key next to it. Half of them lack their accents too. At Light every word should come back as it was
meant: counts the sentences where it does, and lists the others.

  test_slips.py eng.tsv [how many] [seed]     eng.tsv, fra.tsv or spa.tsv from downloads.tatoeba.org
"""
import os
import random
import re
import sys
import unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from engine import Engine

ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
AT = {c: (r, i) for r, row in enumerate(ROWS) for i, c in enumerate(row)}


def bare(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def beside(c: str) -> list[str]:
    """The keys around c."""
    r, i = AT.get(c, (9, 9))
    return [d for d, (s, j) in AT.items() if s == r and abs(i - j) == 1 or abs(s - r) == 1 and j - i in ((0, -1) if s > r else (0, 1))] or ["x"]


def slip(w: str, rnd: random.Random) -> str:
    i, how = rnd.randrange(1, len(w) - 1), rnd.random()
    if how < 0.35 and w[i] != w[i + 1]:
        return w[:i] + w[i + 1] + w[i] + w[i + 2 :]
    if how < 0.6:
        return w[:i] + w[i + 1 :]
    return w[: i + 1] + w[i:] if how < 0.7 else w[:i] + rnd.choice(beside(bare(w[i]))) + w[i + 1 :]


def typed(text: str, lang: str, rnd: random.Random) -> str:
    text = re.sub(r"\.$", "", text[0].lower() + text[1:])
    if rnd.random() < 0.5:
        text = bare(text)
    if lang != "eng":
        text = re.sub("[¿¡]", "", text)
    long = list(re.finditer(r"[^\W\d_]{4,}", text))
    if not long:
        return text
    m = rnd.choice(long)
    return text[: m.start()] + slip(m[0], rnd) + text[m.end() :]


def words(text: str) -> list[str]:
    return [re.sub("['’]", "", w) for w in re.findall(r"[^\W_]+(?:['’][^\W_]+)*", bare(text.lower()))]


if __name__ == "__main__":
    path, many, seed = sys.argv[1], *(sys.argv[2:4] + ["250", "7"][len(sys.argv) - 2 :])
    lang, rnd, picks = os.path.basename(path)[:3], random.Random(int(seed)), []
    with open(path, encoding="utf-8") as f:
        texts = [line.rstrip("\n").split("\t")[-1] for line in f]
    while len(picks) < int(many):
        text = rnd.choice(texts)
        if 4 <= len(text.split()) <= 12 and not re.search(r'[\d"«»:;()–—]', text) and not any(w[:1].isupper() for w in text.split()[1:]):
            picks.append(text)
    engine, right = Engine(max_modes=1), 0
    for text in picks:
        src = typed(text, lang, rnd)
        out = engine.correct(src, 0.25, 0)["text"]
        right += words(out) == words(text)
        if words(out) != words(text):
            print(f"  {src}  ->  {out}")
    print(f"{right} of {len(picks)} came back right")
