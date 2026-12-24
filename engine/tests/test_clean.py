"""Correct text must come through the corrections made without the model (prompts.settle and
verbs.settle) as it is. Runs them over macOS's own translations, about 500,000 sentences; needs
no model.

  test_clean.py                prints what changed; expected: English 0, Spanish 3 (mistakes in
                               macOS's text), French 7
  test_clean.py Lexique.tsv    also every word in Lexique (lexique.org); expected: 8, all meant
"""
import csv
import os
import plistlib
import re
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import prompts
import verbs

ROOTS = ["/System/Library/PrivateFrameworks", "/System/Library/Frameworks", "/System/Applications", "/System/Library/CoreServices"]
LANGS = {"English": ("en", "en_GB"), "Spanish": ("es", "es_419"), "French": ("fr", "fr_CA")}


def settle(text: str, lang: str) -> str:
    return verbs.settle(prompts.settle(text, lang), lang)


def strings(node, into: set[str]) -> None:
    if isinstance(node, str):
        if node.count(" ") >= 2 and len(node) < 400:
            into.add(re.sub(r"%[\d$]*[@a-z]+", "X", node))
    elif isinstance(node, dict):
        for child in node.values():
            strings(child, into)


def check(lang: str) -> str:
    texts: set[str] = set()
    for root in ROOTS:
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
    return "\n".join([*lines, f"{lang}: {len(lines)} of {len(texts)} sentences changed"])


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        print(*pool.map(check, LANGS), sep="\n")
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as f:
            words = {row["ortho"] for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)}
        changed = sorted(w for w in words if w.isalpha() and settle("il " + w, "French") != "il " + w)
        print(f"Lexique: {len(changed)} of {len(words)} words changed: {' '.join(changed)}")
