"""How often a short message in another language is recognized as one, and how often one in English, Spanish or
French is taken for one: typed as it should be, without accents, with a slip, and with accents that are wrong.
Needs no model, but Tatoeba's sentences.

  test_others.py <folder with eng.tsv, spa.tsv, fra.tsv, cat.tsv, por.tsv, ita.tsv and deu.tsv from downloads.tatoeba.org> [seed] [-v]"""
import os
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import others

HOW_MANY = 6000
TURNED = str.maketrans("àèìòùáéíóú", "áéíóúàèìòù")
AT_THE_END = {"a": "àá", "e": "éè", "i": "íì", "o": "óò", "u": "úù"}
WRONG = {"é": "èée", "è": "é", "ê": "é", "à": "a", "á": "àa", "í": "ìi", "ó": "òo", "ú": "ùu", "ñ": "n", "ç": "c"}


def sentences(folder: str, code: str, seed: int, words: tuple[int, int], count: int) -> list[str]:
    with open(os.path.join(folder, code + ".tsv"), encoding="utf-8") as f:
        found = sorted({t for line in f if words[0] <= len((t := line.rstrip("\n").split("\t")[-1].replace("’", "'")).split()) <= words[1]})
    random.Random(seed).shuffle(found)
    return found[:count]


def typed(text: str, how: str, rnd: random.Random) -> str:
    if how == "as it should be":
        return text
    if how == "wrong accents":
        return "".join(rnd.choice(WRONG[c]) if c in WRONG and rnd.random() < 0.5 else c for c in text.lower())
    if how == "accents turned":
        return text.lower().translate(TURNED)
    if how == "an accent at the end":
        at = [m.start() for m in re.finditer(r"[aeiou](?!\w)", text.lower())]
        i = rnd.choice(at) if at else 0
        return text.lower()[:i] + rnd.choice(AT_THE_END[text[i].lower()]) + text.lower()[i + 1 :] if at else text
    text = re.sub(r"[¿¡.!?«»\"']+", "", others.plain(text)).strip()
    words = text.split()
    long = [i for i, w in enumerate(words) if len(w) > 3]
    if how == "with a slip" and long:
        i = rnd.choice(long)
        w, k, kind = words[i], rnd.randrange(1, len(words[i]) - 1), rnd.random()
        words[i] = w[:k] + (w[k + 1] + w[k] + w[k + 2 :] if kind < 0.5 else w[k + 1 :] if kind < 0.8 else w[k] + w[k:])
        return " ".join(words)
    return text


def taken(job: tuple) -> tuple[int, list[tuple[str, str]]]:
    folder, code, seed, words, count, how = job
    rnd = random.Random(1)
    tries = [typed(t, how, rnd) for t in sentences(folder, code, seed, words, count)]
    return len(tries), [(t, name) for t in tries if (name := others.name(t))]


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "-v"]
    folder, seed = args[0], int(args[1]) if len(args) > 1 else 5
    theirs = [(folder, c, seed, words, 2000, how) for c in ("cat", "por", "ita", "deu") for words, how in
              (((2, 3), "as it should be"), ((2, 3), "without accents"), ((4, 7), "without accents"))]
    ours = [(folder, c, seed, words, HOW_MANY, how) for c in ("eng", "spa", "fra") for how in
            ("as it should be", "without accents", "with a slip", "wrong accents", "accents turned", "an accent at the end") if c != "eng" or how in ("as it should be", "with a slip", "an accent at the end") for words in ((2, 3), (4, 8))]
    with ProcessPoolExecutor(8) as pool:
        for job, (n, found) in zip(theirs + ours, pool.map(taken, theirs + ours)):
            _, code, _, words, _, how = job
            print(f"{code} {words[0]}-{words[1]} words, {how}: " + (f"{len(found) / n:.1%} recognized" if job in theirs else f"{len(found)} of {n} taken for another language"))
            if "-v" in sys.argv and job in ours:
                print("   ", " | ".join(f"{t} [{name}]" for t, name in found[:12]))
