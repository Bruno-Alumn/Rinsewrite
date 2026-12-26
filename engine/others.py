"""Which language each part of a message is in, and whether Rinsewrite corrects it at all.

The model reads Catalan or Portuguese as misspelled Spanish and "corrects" it into Spanish: "estic molt
cansada avui" -> "Esta está muy cansada hoy". And it translates a message in two languages into one:
"que tal el weekend? we went to la playa" -> "How's the weekend? We went to the beach." So a message
in another language is left as it was typed, and each part of a mixed one is corrected on its own.

Both go by how common each word is in each language (words_*.tsv and others.tsv)."""
from __future__ import annotations

import os
import re
import unicodedata
from functools import lru_cache

NAMES = {"ca": "Catalan", "pt": "Portuguese", "it": "Italian", "de": "German", "nl": "Dutch", "sv": "Swedish", "da": "Danish", "nb": "Norwegian",
         "pl": "Polish", "ro": "Romanian", "tr": "Turkish", "cs": "Czech", "fi": "Finnish", "hu": "Hungarian", "id": "Indonesian"}
_NEAR = {"ca", "pt", "it", "de", "nl"}
_LETTERS = str.maketrans({"ß": "ss", "ø": "o", "ł": "l", "ı": "i", "đ": "d", "æ": "ae", "œ": "oe"})


def plain(w: str) -> str:
    """w in small letters without its accents."""
    return "".join(c for c in unicodedata.normalize("NFD", w.lower().translate(_LETTERS)) if unicodedata.category(c) != "Mn")


@lru_cache(maxsize=None)
def _others() -> dict[str, dict[str, float]]:
    words: dict[str, dict[str, float]] = {}
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "others.tsv"), encoding="utf-8") as f:
            for line in f:
                code, w, z = line.rstrip("\n").split("\t")
                words.setdefault(code, {})[w] = float(z)
    except FileNotFoundError:
        pass
    return words


_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_KNOWN = ("en", "es", "fr")
_NONE = 2.0  # how common a word is that no list has
_SURE, _SURE_FAR = 1.0, 3.0  # how much better another language must fit; more if it's a distant one
_SWITCH = 3.0  # what a change of language costs, so one borrowed word isn't one
_LATIN = re.compile(r"[a-zà-öø-ÿāăąćčďđēęěğīıłńňōőœřśşšťūůűźżžșț]", re.I)


def _parts(w: str, known: dict[str, float]) -> float:
    """How common w is among known; for "l'ecole", its two parts together."""
    parts = [p for p in plain(w).split("'") if p] or [""]
    return max(sum(max(known.get(p, 0.0), _NONE) for p in parts) / len(parts), known.get("".join(parts), 0.0))


def _fits(w: str) -> list[float]:
    """How common w is in English, Spanish and French, however it's typed: "cest", "llegue", "tmrw"."""
    import prompts
    import verbs

    k = plain(w).replace("'", "")
    fits = [max(_parts(w, prompts._bare_freqs(code)), 4.5 if k in prompts.MEANS[code] else 0.0, 3.0 if k in prompts._rare(code) else 0.0) for code in _KNOWN]
    if k in prompts._SLANG and max(fits) < 4:
        fits = [4.0] * 3
    if fits[1] < 3 and verbs.infinitives(k):  # "despertate"
        fits[1] = 3.0
    if fits[2] < 4 and "'" not in w and prompts._contraction(w):  # "jadore"
        fits[2] = 4.0
    return fits


def _elsewhere(words: list[str]) -> tuple[str, float]:
    """(the other language that fits words best, how much better than English, Spanish and French do)."""
    fits = [_fits(w) for w in words]
    ours = max(max(map(sum, zip(*fits))), sum(map(max, fits)) - _SWITCH)
    theirs = {code: sum(_parts(w, known) for w in words) - ours - (0 if code in _NEAR else _SURE_FAR - _SURE) for code, known in _others().items()}
    best = max(theirs, key=theirs.__getitem__, default="")
    return best, theirs.get(best, 0.0)


def name(text: str) -> str | None:
    """The language of text, if it's one that Rinsewrite doesn't correct."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(bool(_LATIN.match(c)) for c in letters) < 0.5 * len(letters):
        return "another alphabet"
    words = _WORD.findall(text.lower().replace("’", "'"))
    if not words:
        return None
    code, by = _elsewhere(words)
    return NAMES[code] if by > _SURE else None


_LONG = {"en": "English", "es": "Spanish", "fr": "French"}
_TURN, _TURN_IN_CLAUSE = 2.5, 4.0  # what it costs to go on in another language, after punctuation and without


def parts(text: str, main: str | None) -> list[tuple[str, str | None]]:
    """text cut where its language changes: [("vale pues nos vemos ", "Spanish"), ("at the station", "English")].
    None stands for a language that stays as typed. A single borrowed word ("el meeting") is no change."""
    words = [m for m in _WORD.finditer(text) if len(m[0]) > 1 or m[0].lower() in "aeiouyà"]
    if len(words) < 3:
        return [(text, main)]
    typed = [m[0].lower().replace("’", "'") for m in words]
    fits = [_fits(w) for w in typed]
    other, _ = _elsewhere(typed)
    known = _others().get(other, {}) if other in _NEAR else {}
    states = [*_KNOWN, other] if known else [*_KNOWN]
    if known:
        fits = [[*f, _parts(w, known) - 0.3] for f, w in zip(fits, typed)]
    # A capital inside a sentence is a name, in any language.
    for i, m in enumerate(words):
        if i and m[0][0].isupper() and not text.isupper() and not re.search(r"[.!?\n]\W*$", text[: m.start()]):
            fits[i] = [0.0] * len(states)
    best, back = list(fits[0]), []
    for i in range(1, len(words)):
        turn = _TURN if re.search(r"[^\w\s'’]|\n", text[words[i - 1].end() : words[i].start()]) else _TURN_IN_CLAUSE
        top = max(range(len(states)), key=best.__getitem__)
        came = [s if best[s] >= best[top] - turn else top for s in range(len(states))]
        best = [best[c] - (turn if c != s else 0.0) + fits[i][s] for s, c in enumerate(came)]
        back.append(came)
    s = max(range(len(states)), key=lambda s: best[s] + 0.5 * (_LONG.get(states[s]) == main))
    path = [s]
    for came in reversed(back):
        path.append(came[path[-1]])
    path.reverse()
    # One word of another language is a borrowed one, or a name: "Che, papá está furioso".
    for i, s in enumerate(path):
        around = {*path[max(i - 1, 0) : i], *path[i + 1 : i + 2]}
        if s >= len(_KNOWN) and s not in around:
            path[i] = min(around)
    cuts = [0, *(i for i in range(1, len(path)) if path[i] != path[i - 1]), len(path)]
    if len(cuts) == 2:
        return [(text, main)]
    out: list[tuple[str, str | None]] = []
    for a, b in zip(cuts, cuts[1:]):
        start = words[a].start() if a else 0
        # quotes and brackets go with the words they open
        while a and start and text[start - 1] in "\"'“‘«([¿¡":
            start -= 1
        out.append((start, _LONG.get(states[path[a]])))
    return [(text[start : out[i + 1][0] if i + 1 < len(out) else len(text)], lang) for i, (start, lang) in enumerate(out)]


def line_language(line: str, main: str | None) -> str | None:
    """The language of one line of a longer text: main, unless another of the three clearly fits better."""
    words = [w for w in _WORD.findall(line.lower().replace("’", "'")) if len(w) > 1]
    if main not in _LONG.values() or len(words) < 3:
        return main
    fits = dict(zip(_LONG.values(), map(sum, zip(*map(_fits, words)))))
    best = max(fits, key=fits.__getitem__)
    return best if fits[best] - fits[main] >= _TURN_IN_CLAUSE else main


def join(typed: list[str], out: list[str]) -> str:
    """The corrected parts of a line in one again. The model writes each as a sentence of its own, so
    where the writer went on, the added capital and period go."""
    text = ""
    for i, (was, now) in enumerate(zip(typed, out)):
        lead, trail = was[: len(was) - len(was.lstrip())], was[len(was.rstrip()) :]
        was, now = was.strip(), now.strip()
        if i + 1 < len(typed) and was and was[-1].isalnum():
            now = now.rstrip(".!?…:;, ") or now
        goes_on = i and not re.search(r"[.!?…\n][\s\"'”’»)]*$", text)
        if goes_on and was[:1].islower() and now[:1].isupper() and not re.match(r"I\b", now):
            now = now[0].lower() + now[1:]
        text += lead + now + trail
    return text


@lru_cache(maxsize=4096)
def is_borrowed(w: str, code: str) -> bool:
    """w, in small letters, is another language's word, as people drop them into a message: "homework" in Spanish."""
    import minimal
    import prompts

    k = plain(w)
    if len(k) < 4 or "'" in w or k in prompts._MISSPELLED[code]:
        return False
    ours = max(prompts._bare_freqs(code).get(k, 0.0), 2.5 if k in prompts._rare(code) else 0.0)
    if any(k in prompts._TEXTED[c] or k in prompts._MISSPELLED[c] for c in _KNOWN if c != code) and ours < 2:  # "checkin", "roomate"
        return True
    theirs = max([prompts._bare_freqs(c).get(k, 0.0) for c in _KNOWN if c != code] + [_others().get(c, {}).get(k, 0.0) - 0.5 for c in _NEAR])
    if theirs < 3.5 or theirs - ours < 1.5 or ours >= 4:  # "come" is Spanish too
        return False
    return not any(k == plain(c) or minimal._slip(k, plain(c)) for c in prompts._word_cands(w, code) if c != w and prompts._freqs(code).get(c, 0.0) >= 4.0)


def borrowed(text: str, code: str) -> set[int]:
    """Where in text another language's words start: "homework" in Spanish, "tired" in "je suis so tired"."""
    found, last = set(), ""
    for m in _WORD.finditer(text.replace("’", "'")):
        w = m[0].lower()
        if is_borrowed(w, code) or last in _WITH[code] and _elsewhere_too(w, code):
            found.add(m.start())
        last = w
    return found


def _elsewhere_too(w: str, code: str) -> bool:
    """After "la" in English or "so" in Spanish, it's enough that w is much more common there."""
    import prompts

    k = plain(w)
    return len(k) > 3 and max(prompts._bare_freqs(c).get(k, 0.0) for c in _KNOWN if c != code) >= max(3.5, prompts._bare_freqs(code).get(k, 0.0) + 0.7)


_WITH = {"en": set("la el los las una mi les des mon ma".split()), "es": set("the my your so very".split()), "fr": set("the my your so very".split())}
# Small words that come along with a borrowed one: "a la playa", "at the station".
SMALL = {"en": set("la el los las un una mi tu su de con por para y pero que muy le les du des et mais avec".split()),
         "es": set("the a an my your of at in on to for with and but so very is".split()),
         "fr": set("the a an my your of at in on to for with and but so very is".split())}
