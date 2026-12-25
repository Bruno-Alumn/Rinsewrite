"""Correct everyday sentences, typed the way people do: no capitals, accents, apostrophes (English)
or final period. They should come back as the same words; lists the ones that don't. Not all of
those are wrong ("I am" for "I'm"), but it shows what the model does to ordinary messages.

  test_plain.py eng.tsv [how many] [seed]     eng.tsv, fra.tsv or spa.tsv from downloads.tatoeba.org
"""
import os
import random
import re
import sys
import unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from engine import Engine

# Messages are mostly about "you" and "me".
ABOUT_US = {"eng": r"\b(i|you|me|my|your|we|us|i'm|you're)\b", "fra": r"\b(tu|te|toi|ton|ta|tes|je|j'|moi|on|mon|ma|m'|t'|me)\b",
            "spa": r"\b(tu|te|ti|yo|me|mi|nos|contigo|conmigo|vamos|tus|mis)\b"}


def bare(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("’", "'")) if unicodedata.category(c) != "Mn")


def words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", bare(text))


def fits(text: str, lang: str) -> bool:
    return (3 <= len(text.split()) <= 9 and re.search(ABOUT_US[lang], text.lower()) is not None and len(re.findall(r"[.!?]", text)) <= 1
            and not re.search(r"\d|\"|«| [A-Z]", re.sub(r"\bI\b", "i", text)) and not re.search(r"\b(Tom|Mary|Marie)\b", text))


if __name__ == "__main__":
    path, many, seed = (sys.argv[1:] + ["250", "1"])[:3] if len(sys.argv) < 4 else sys.argv[1:4]
    lang = os.path.basename(path)[:3]
    with open(path, encoding="utf-8") as f:
        texts = [t for line in f if fits(t := line.rstrip("\n").split("\t")[2].replace("’", "'"), lang)]
    random.Random(int(seed)).shuffle(texts)
    texts = texts[: int(many)]
    engine, changed = Engine(max_modes=1), 0
    for text in texts:
        typed = re.sub(r" *[.!?¿¡]", "", bare(text)).strip()
        out = engine.correct(typed.replace("'", "") if lang == "eng" else typed, 0.5, 0)["text"]
        if words(out) != words(text):
            changed += 1
            print(f"  {text}  ->  {out}")
    print(f"{changed} of {len(texts)} came back with other words")
