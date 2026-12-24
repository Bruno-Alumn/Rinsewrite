"""Dev-only: write engine/whole_fr.txt, the French words and names that look like a missing apostrophe
("sélecteur", "nautisme"), so prompts.settle leaves them whole.

  uv run --no-project --with wordfreq python engine/build_whole_fr.py Lexique383.tsv

Lexique (lexique.org) tells real words and verbs apart. Run it again after changing _contraction."""
import csv
import os
import sys
from collections import defaultdict

from wordfreq import iter_wordlist

import prompts

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "whole_fr.txt")
# Names, foreign words and slips for another word that pass the grammar check below.
NOT_ELIDED = set("""
    maler letendre daneau loof larive letre letres dere dile maile lere quele queles dhal temis liles matire defoort
    devolution netiquette laport lisu lètes laneau jofre lapel tetre deles londe lalla sils lamont mirai daigle donde laire
    mose nose tose salla talla lallier lauvergne maurais mabuse daval thais shave dallier leus sentra doral lorge nira mait
    lanus maxe thuile leurent massis moie tassis dalma mentre mayons sallier laviez maillent sharper jurine murine turine
    nétiquette lopen nabat dabat lapte tombre lamen taient labat lurine douais sira darts myes""".split())
# Elided after all, though Lexique has no names and not every form.
ELIDED = set("""
    allemagne europe afrique espagne angleterre algérie algerie alsace iphone halloween aujourd'hui aujourdhui œuvre enfin
    encontre amérique irlande italie écosse asie utilise oublie essaye""".split())
HAS_NO_ELISION = {"mirlande"}

prompts._whole_words = lambda: frozenset()
forms = defaultdict(set)  # word -> parts of speech, and for verbs the person or "inf"
for row in csv.DictReader(open(sys.argv[1], encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    word = row["ortho"].lower()
    forms[word].add(row["cgram"].split(":")[0])
    if row["cgram"] in ("VER", "AUX"):
        forms[word] |= {"inf" if f.startswith("inf") else "ing" if f.startswith("par:pre") else f[-2:]
                        for f in (row["infover"] or "").split(";") if f and not f.startswith("par:pas")}
accented = defaultdict(set)  # "etat" -> {"état"}
for form in forms:
    accented[prompts._norm(form)].add(form)
PERSONS = {"1s", "2s", "3s", "1p", "2p", "3p"}


def fits(head: str, rest: str) -> bool:
    """True if French can put head' before rest."""
    says = forms.get(rest, set())
    if head == "j":
        return bool(says & {"1s", "2s", "3s"})  # "jattend" is close enough for the model
    if head in ("m", "t"):
        return bool(says & (PERSONS | {"inf"}))
    if head == "n":
        return bool(says & PERSONS)
    if head == "s":
        return bool(says & {"3s", "3p", "inf", "ing"}) or rest in ("il", "ils")
    if head == "l":
        return bool(says & (PERSONS | {"NOM", "ADJ", "inf"}))
    if head == "d":
        return bool(says & {"NOM", "ADV", "PRO", "inf"}) or rest in ("un", "une", "autre", "autres")
    return rest in ("il", "ils", "elle", "elles", "on", "un", "une", "en", "au", "aux", "avec", "après", "avant", "à")


whole = set()
for word in set(iter_wordlist("fr")) | set(forms):
    if len(word) < 3 or not word.isalpha() or word in prompts._CONTRACTED:
        continue
    split, sound = prompts._contraction(word), prompts._respelled(word, "fr") if word in forms else None
    if sound and "k" in word:
        whole.add(word)
    if split:
        head, rest = split.split("'", 1)
        if rest in ELIDED and word not in forms and word not in HAS_NO_ELISION:
            continue
        if word in forms or word in NOT_ELIDED or not any(fits(head, r) for r in {rest} | accented.get(rest, set())):
            whole.add(word)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(sorted(whole)) + "\n")
print(len(whole), "words")
