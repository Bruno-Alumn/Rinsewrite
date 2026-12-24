"""Dev-only, on a Mac: write engine/rare_<language>.txt, real words too rare for words_<language>.tsv
("trowel", "dévaluer", "escayola"), so prompts.typo_hints doesn't take them for typos.

  uv run --no-project --with wordfreq --with pyobjc-framework-Cocoa python engine/build_rare_words.py

The words come from wordfreq; macOS's spelling dictionaries say which are real."""
import os
from concurrent.futures import ProcessPoolExecutor

from wordfreq import iter_wordlist, zipf_frequency

import prompts

HERE = os.path.dirname(os.path.abspath(__file__))
DICTIONARIES = {"en": ("en_US", "en_GB"), "es": ("es",), "fr": ("fr",)}
RAREST = 1.2  # zipf: about once in 60 million words


# Texting and speech spellings the dictionaries accept, but people want written out.
INFORMAL = set("tonite nite thru becuz cuz coz luv pleez plz thanx thx kinda sorta dunno gimme lemme whatcha gotcha".split())

REALLY_IN = {"bobbin", "gratin", "puffin", "statin", "tannin"}


def slips(code: str) -> dict[str, float]:
    """The likely slips for common words, with the frequency of the word they are for. Two letters
    swapped or one left out happens to a given word about once in a thousand times; the wrong or
    an extra letter is rarer still. A rare word below that frequency is more likely the slip."""
    alpha = prompts._ALPHA[code].replace("'", "")
    out: dict[str, float] = {}
    # Also of the word without its accents, as many people type it: "pares" for "après".
    common = [(form, z) for c, z in prompts._freqs(code).items() if z >= RAREST + 3.0 for form in {c, prompts._norm(c)}]
    for c, z in common:
        near = {c[:i] + c[i + 1 :] for i in range(len(c))}
        near |= {c[:i] + c[i + 1] + c[i] + c[i + 2 :] for i in range(len(c) - 1)}
        for w in near - {c}:
            out[w] = max(out.get(w, 0.0), z - 3.0)
        if z >= RAREST + 4.0:
            for w in prompts._edits1(c, alpha) - near - {c}:
                out[w] = max(out.get(w, 0.0), z - 4.0)
    return out


def informal(w: str, code: str) -> bool:
    """"rlly" for "really", "dsps" for "después", "cookin" for "cooking"; but not "kbps" or "pygmy"."""
    freq = prompts._freqs(code)
    if not set(prompts._norm(w)) & set("aeiou"):
        return any(c[0] == w[0] and c[-1] == w[-1] and prompts._within(w, c) for c, _ in prompts._common(code)[0].get(w[0], ()))
    return w in INFORMAL or code == "en" and w.endswith("in") and w + "g" in freq and w not in REALLY_IN


def build(code: str) -> str:
    from AppKit import NSSpellChecker

    checker, freq = NSSpellChecker.sharedSpellChecker(), prompts._freqs(code)

    def real(w: str) -> bool:
        return not checker.hasLearnedWord_(w) and any(
            checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_(
                w, 0, dictionary, False, 0, None)[0].length == 0 for dictionary in DICTIONARIES[code])

    words, slip = [], slips(code)
    for w in iter_wordlist(code):
        z = zipf_frequency(w, code)
        if z < RAREST:
            break
        if len(w) < 4 or not w.isalpha() or freq.get(w, 0.0) >= 2.8 or slip.get(w, 0.0) > z or informal(w, code) or not real(w):
            continue
        # Only an accent, an apostrophe or a texting spelling away from the usual word.
        if w in prompts._unaccented(code) or prompts._respelled(w, code) or code == "fr" and prompts._contraction(w):
            continue
        words.append(w)
    with open(os.path.join(HERE, f"rare_{code}.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(words)) + "\n")
    return f"{code}: {len(words)} words"


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        print(*pool.map(build, DICTIONARIES), sep="\n")
