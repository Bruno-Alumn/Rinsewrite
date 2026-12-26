"""Correct text must come through the corrections made without the model (accents.settle) as it is.
Runs them over macOS's own translations, about 500,000 sentences; needs no model. Then takes the
accents out of those sentences and counts how many come back, and how many come back wrong.

  test_clean.py                prints what changed; expected: English 18 (all "a apple"), Spanish 102
                               and French 127 (mistakes and English or Latin lines in macOS's text). Accents: about
                               0.1% of the Spanish ones wrong, 0.7% of the French ("évènement")
  test_clean.py tatoeba/       the same for everyday sentences: fra.tsv, spa.tsv and eng.tsv from
                               downloads.tatoeba.org, 120,000 of each; expected: 12, 216 and 95,
                               nearly all typos in Tatoeba
  test_clean.py Lexique.tsv    also every word in Lexique (lexique.org); expected: 12, all meant
  -v                           also lists the accents that came back wrong
"""
import csv
import os
import plistlib
import random
import re
import sys
import unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import accents
import prompts

ROOTS = ["/System/Library/PrivateFrameworks", "/System/Library/Frameworks", "/System/Applications", "/System/Library/CoreServices"]
LANGS = {"English": ("en", "en_GB"), "Spanish": ("es", "es_419"), "French": ("fr", "fr_CA")}


def settle(text: str, lang: str) -> str:
    return accents.settle(text, lang)


def strings(node, into: set[str]) -> None:
    if isinstance(node, str):
        if node.count(" ") >= 2 and len(node) < 400 and not re.search(r"\||;;|\$\{", node):  # sentences, not lists of names
            into.add(re.sub(r"%[\d$]*[@a-z]+", "X", node))
    elif isinstance(node, dict):
        for child in node.values():
            strings(child, into)


def everyday(folder: str, lang: str) -> set[str]:
    with open(os.path.join(folder, {"English": "eng", "Spanish": "spa", "French": "fra"}[lang] + ".tsv"), encoding="utf-8") as f:
        lines = [line.rstrip("\n").split("\t")[2] for line in f]
    return set(random.Random(1).sample(lines, 120_000))


def check(lang: str) -> str:
    texts: set[str] = set()
    folder = sys.argv[-1] if os.path.isdir(sys.argv[-1]) else None
    if folder:
        texts = everyday(folder, lang)
    for root in () if folder else ROOTS:
        for folder, _, files in os.walk(root):
            for name in files:
                if name.endswith(".loctable"):
                    try:
                        with open(os.path.join(folder, name), "rb") as f:
                            table = plistlib.load(f)
                    except (OSError, plistlib.InvalidFileException, ValueError):
                        continue
                    for code in LANGS[lang]:
                        strings(table.get(code, {}), texts)
    lines = []
    for text in sorted(texts):
        if (new := settle(text, lang)) != text:
            a, b = text.split(), new.split()
            at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), 0)
            lines.append(f"  {' '.join(a[max(0, at - 3) : at + 4])[:90]!r} -> {' '.join(b[max(0, at - 3) : at + 4])[:90]!r}")
    lines.append(f"{lang}: {len(lines)} of {len(texts)} sentences changed")
    if lang != "English":
        lines.append(back(sorted(texts), lang))
    return "\n".join(lines)


def back(texts: list[str], lang: str) -> str:
    """How the accents come back in text typed without them."""
    right = missing = 0
    wrong: Counter = Counter()
    for text in texts:
        typed = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
        for meant, plain, got in zip(text.split(), typed.split(), settle(typed, lang).split()):
            if got == meant:
                right += meant != plain
            elif got == plain:
                missing += 1
            elif prompts._norm(got) == prompts._norm(meant):
                wrong[f"{meant} -> {got}"] += 1
    if "-v" in sys.argv:
        print(lang, wrong.most_common(150))
    return f"{lang} without accents: {right} put back right, {sum(wrong.values())} wrong, {missing} left to the model"


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        print(*pool.map(check, LANGS), sep="\n")
    if sys.argv[-1].endswith(".tsv"):
        with open(sys.argv[-1], encoding="utf-8") as f:
            words = {row["ortho"] for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)}
        changed = sorted(w for w in words if w.isalpha() and settle("pour " + w, "French") != "pour " + w)
        print(f"Lexique: {len(changed)} of {len(words)} words changed: {' '.join(changed)}")
