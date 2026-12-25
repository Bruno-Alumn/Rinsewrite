"""Dev-only, on a Mac: write engine/accents_<language>.txt, the words that are no word at all without
their accents ("mère", "perdió"), and engine/nouns_fr.txt, the French nouns that are also a form of a
verb ("porte"), for accents.py.

  uv run --no-project --with wordfreq --with pyobjc-framework-Cocoa python engine/build_accents.py Lexique383.tsv

The words come from wordfreq; macOS's spelling dictionaries and Lexique (lexique.org) say which are real."""
import csv
import os
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from wordfreq import iter_wordlist, zipf_frequency

import accents
import prompts

HERE = os.path.dirname(os.path.abspath(__file__))
RAREST = 1.8  # zipf
CLEAR = 1.5  # one of two spellings an accent apart counts only if it's this much more common
FOREIGN = 0.8  # a common English word ("names") counts only if the accented one ("ñames") isn't this much rarer
NAMES = set("lena nora dana pete peter".split())


def nouns() -> str:
    """The French nouns and adjectives, not too rare, that an -er verb could be in "je porte".
    An adjective has a "+": "calme+" can follow "être", "porte" can't."""
    freq, seen, adjective = prompts._freqs("fr"), defaultdict(float), defaultdict(float)
    for row in lexique():
        if not row["cgram"].startswith(("VER", "AUX")) and not row["ortho"].endswith("é"):  # "réservé" is no noun "reserve"
            often = float(row["freqfilms2"] or 0) + float(row["freqlivres"] or 0)
            seen[prompts._norm(row["ortho"])] += often
            adjective[prompts._norm(row["ortho"])] += often * (not row["cgram"].startswith("NOM"))
    every = set(freq) | prompts._rare("fr")
    verbs = {prompts._norm(w[:-1] + end) for w in every if w.endswith("é") for end in ("e", "er") if w[:-1] + "er" in every}  # also "conseiller"
    words = sorted(w + "+" * (adjective[w] >= 1.0) for w in verbs if seen[w] >= 1.5)
    with open(os.path.join(HERE, "nouns_fr.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(words) + "\n")
    return f"{len(words)} nouns"


def lexique():
    return csv.DictReader(open(sys.argv[1], encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE)


def build(code: str) -> str:
    from AppKit import NSSpellChecker

    checker = NSSpellChecker.sharedSpellChecker()

    def real(w: str) -> bool:
        return not checker.hasLearnedWord_(w) and checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_(
            w, 0, code, False, 0, None)[0].length == 0

    known = set()
    if code == "fr":
        known = {row["ortho"] for row in lexique()}
    forms = defaultdict(dict)
    for w in iter_wordlist(code):
        z = zipf_frequency(w, code)
        if z < RAREST:
            break
        plain = prompts._norm(w)
        if plain != w and w.isalpha() and len(w) >= 3 and real(w):
            forms[plain][w] = z
    words = []
    for plain, spelled in forms.items():
        if plain in known or plain in NAMES or real(plain):
            continue
        english = zipf_frequency(plain, "en")
        if english >= 3.3 and english - max(spelled.values()) > FOREIGN:
            continue
        # French "arrête" and "arrêté" both stay: the word before tells them apart.
        kinds = defaultdict(list)
        for w in spelled:
            kinds[code == "fr" and accents.is_participle(w)].append(w)
        for same in kinds.values():
            same.sort(key=lambda w: -spelled[w])
            if len(same) == 1 or spelled[same[0]] - spelled[same[1]] >= CLEAR:
                words.append(same[0])
    with open(os.path.join(HERE, f"accents_{code}.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(words)) + "\n")
    return f"{code}: {len(words)} words"


if __name__ == "__main__":
    print(nouns())
    with ProcessPoolExecutor(2) as pool:
        print(*pool.map(build, ("es", "fr")), sep="\n")
