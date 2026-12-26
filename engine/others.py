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

import keep

NAMES = {"ca": "Catalan", "pt": "Portuguese", "it": "Italian", "de": "German", "nl": "Dutch", "sv": "Swedish", "da": "Danish", "nb": "Norwegian",
         "pl": "Polish", "ro": "Romanian", "tr": "Turkish", "cs": "Czech", "fi": "Finnish", "hu": "Hungarian", "id": "Indonesian"}
_NEAR = {"ca", "pt", "it", "de", "nl"}
_LETTERS = str.maketrans({"ß": "ss", "ø": "o", "ł": "l", "ı": "i", "đ": "d", "æ": "ae", "œ": "oe"})


def plain(w: str) -> str:
    """w in small letters without its accents."""
    if w.isascii():
        return w.lower()
    return "".join(c for c in unicodedata.normalize("NFD", w.lower().translate(_LETTERS)) if unicodedata.category(c) != "Mn")


@lru_cache(maxsize=None)
def _others() -> dict[str, dict[str, float]]:
    import prompts

    words: dict[str, dict[str, float]] = {}
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "others.tsv"), encoding="utf-8") as f:
            for line in f:
                code, w, z = line.rstrip("\n").split("\t")
                w, z = prompts.shared(w, z)
                words.setdefault(code, {})[w] = z
    except FileNotFoundError:
        pass
    return words


_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_KNOWN = ("en", "es", "fr")
_NONE = 2.0  # how common a word is that no list has
_SURE, _SURE_FAR = 1.0, 3.0  # how much better another language must fit; more if it's a distant one
_SURE_OURS = ((3.8, 2.5), (3.0, 1.5))  # and more if every word is that common in one of ours: "a que hora cenas"
_SURE_SHORT = 0.3  # and less for two or three words, if none of ours has one of them: they can't fit much better
_KNOWN_BARE = 4.5  # how common they all have to be for that
_KNOWN_HERE = 4.0  # from here on, a word is one of ours too, and says little about another language: "hi", "david"
_SWITCH = 3.0  # what a change of language costs, so one borrowed word isn't one
_LATIN = re.compile(r"[a-zà-öø-ÿāăąćčďđēęěğīıłńňōőœřśşšťūůűźżžșț]", re.I)


# The letters with an accent that each language has: "ò" is in none of ours, "è" isn't Spanish.
_ACCENTED = {"en": "", "es": "áéíóúüñ", "fr": "àâæçéèêëîïôœùûüÿ", "ca": "àèéíïòóúüç", "pt": "áàâãçéêíóôõú", "it": "àèéìíîòóùú", "de": "äöüß", "nl": "áéèëïóöúü"}
_TURNED = str.maketrans("àèìòùáéíóú", "áéíóúàèìòù")
_MISSPELLED = 1.5  # what an accent costs a language that writes the word without it, or with another
_RARE = 3.0  # how common the words of rare_ca.txt and the like count as


@lru_cache(maxsize=None)
def _rare(code: str):
    import prompts

    return prompts._WordList(f"rare_{code}.txt", frozenset())


def _part(p: str, known: dict[str, float], code: str) -> float:
    """How common p is among known, the words of a language. An accent has to fit it too: "és" is Catalan, not Spanish."""
    import prompts

    k = plain(p)
    z = max(known.get(k, 0.0), _NONE)
    if z <= _NONE and code in _NEAR and k in _rare(code) and not _meant(p):
        z = _RARE
    if k == p or code not in _ACCENTED:
        return z
    spelled = prompts._freqs(code) if code in _KNOWN else known
    turned = spelled.get(p.translate(_TURNED), 0.0) - _MISSPELLED  # "està" for "está"
    if p in spelled or turned > _NONE:
        return max(spelled.get(p, 0.0), turned, _NONE)
    if len(p) == 1 or any(plain(c) != c and c not in _ACCENTED[code] for c in p):
        return min(z - _MISSPELLED, _NONE + 1) if z > _NONE else z - 1
    return z - _MISSPELLED if z > _NONE else z


def _parts(w: str, known: dict[str, float], code: str = "") -> float:
    """How common w is among known; for "l'ecole", its two parts together."""
    if "'" not in w:
        return _part(w, known, code)
    parts = [p for p in w.split("'") if p] or [""]
    return max(sum(_part(p, known, code) for p in parts) / len(parts), known.get("".join(map(plain, parts)), 0.0) if plain(w) == w else 0.0)


@lru_cache(maxsize=4096)
def _fits(w: str) -> tuple[float, ...]:
    """How common w is in English, Spanish and French, however it's typed: "cest", "llegue", "tmrw"."""
    import prompts
    import verbs

    k = plain(w).replace("'", "")
    fits = [max(_parts(w, prompts._bare_freqs(code), code), 4.5 if k in prompts.MEANS[code] else 0.0, 3.0 if k in prompts._rare(code) else 0.0) for code in _KNOWN]
    if k in prompts._SLANG and max(fits) < 4:
        fits = [4.0] * 3
    if fits[1] < 3 and verbs.infinitives(k):  # "despertate"
        fits[1] = 3.0
    if "'" not in w and prompts._contraction(w):  # "jadore", and "mas" is no Spanish there
        fits[2] = max(fits[2], 5.5 if w in prompts._CONTRACTED else 4.0)
    return tuple(fits)


_LOANED, _MUCH_LESS = 4.3, 1.3  # a word less common than that, and by that much less than elsewhere, is quoted


def _own(fits: list[float]) -> list[float]:
    """fits, without what is only there because people quote English: "happy" is in every list."""
    best = max(fits)
    return [_NONE if z < _LOANED and best - z >= _MUCH_LESS else z for z in fits]


@lru_cache(maxsize=4096)
def _meant(w: str) -> tuple[float, ...] | None:
    """_fits of a word no list has, by what it's one slip from: "gaem", "tonihgt"."""
    import prompts

    if len(w) < 4 or "'" in w:
        return None
    near = [prompts._freqs(code).get(prompts.one_slip(w, code), 0.0) for code in _KNOWN]
    return tuple(max(_NONE, z - 0.5) for z in near) if any(near) else None


@lru_cache(maxsize=64)
def _elsewhere(words: tuple[str, ...]) -> tuple[str, float]:
    """(the other language that fits words best, how much better than English, Spanish and French do)."""
    fits = [_fits(w) for w in words]
    ours = max(max(map(sum, zip(*fits))), sum(map(max, fits)) - _SWITCH)
    most = [max(f) + 0.5 if max(f) >= _KNOWN_HERE else 9.0 for f in fits]
    theirs = {code: sum(min(_parts(w, known, code), m) for w, m in zip(words, most)) - ours - (0 if code in _NEAR else _SURE_FAR - _SURE) for code, known in _others().items()}
    best = max(theirs, key=theirs.__getitem__, default="")
    return best, theirs.get(best, 0.0)


_GREETING = set("hi hey hello hola salut bonjour coucou dear thanks thx gracias merci ok bye".split())


def _went(words: list[str]) -> list[str]:
    """words with "went" for "we goed", which isn't Dutch."""
    return ["went" if w == "goed" and before in ("i", "you", "he", "she", "we", "they") else w for before, w in zip(["", *words], words)]


def name(text: str) -> str | None:
    """The language of text, if it's one that Rinsewrite doesn't correct."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(bool(_LATIN.match(c)) for c in letters) < 0.5 * len(letters):
        return "another alphabet"
    words = _went(_WORD.findall(text.lower().replace("’", "'")))
    if not words or len(words) == 2 and words[0] in _GREETING:  # and a name: "salut joan"
        return None
    code, by = _elsewhere(tuple(words))
    # An accent alone doesn't decide: "es portuguès", "ça vá".
    if by > 0 and _ours_without_accents(words) >= _KNOWN_BARE:
        code, by = _elsewhere(tuple(map(plain, words)))
        words = [*map(plain, words)]
    ours = max(map(min, zip(*map(_fits, words))))  # how common the rarest is, in the one of ours that has them all
    sure = next((sure for common, sure in _SURE_OURS if ours >= common), _SURE)
    return NAMES[code] if by > sure or by > _SURE_SHORT and ours <= _NONE and _short_in(code, words) else None


def _ours_without_accents(words: list[str]) -> float:
    """How common the rarest word is without its accents, in the one of ours that has them all; 0 if none has an accent."""
    if all(map(str.isascii, words)):
        return 0.0
    return max(map(min, zip(*(_fits(plain(w)) for w in words))))


def _short_in(code: str, words: list[str]) -> bool:
    """Whether two or three words could all be of that language, and one of them clearly is: "mi" and "il" alone aren't."""
    known = _others().get(code, {})
    theirs, ours = [_parts(w, known, code) for w in words], [max(_fits(w)) for w in words]
    return (1 < len(words) < 4 and any(a >= b + 1 for a, b in zip(theirs, ours))
            and all(a > _NONE or b <= _NONE and _meant(w) is None for w, a, b in zip(words, theirs, ours)))


_LONG = {"en": "English", "es": "Spanish", "fr": "French"}
_TURN, _TURN_IN_CLAUSE = 1.5, 3.0  # what it costs to go on in another language, at a new clause and inside one
_JOINS = set("and but or so because cause cuz if when y o pero porque pq si cuando aunque et ou mais parce quand donc car".split())


def go_on(out: str, src: str, after_comma: bool = False) -> str:
    """out without its new capital, if it goes on with the sentence before it: "and tired"."""
    first = re.match(r"[^\W\d_]+", src)
    if first and first[0] != "i" and (after_comma or first[0] in _JOINS) and out.startswith(first[0].capitalize()):
        return first[0] + out[len(first[0]) :]
    return out


def parts(text: str, main: str | None) -> list[tuple[str, str | None]]:
    """text cut where its language changes: [("vale pues nos vemos ", "Spanish"), ("at the station", "English")].
    None stands for a language that stays as typed. A single borrowed word ("el meeting") is no change.
    Links have stand-ins by now (keep.py), and are never cut."""
    import verbs

    links = [m.span() for m in keep.STAND_IN.finditer(text)]
    words = [m for m in _WORD.finditer(text) if (len(m[0]) > 1 or m[0].lower() in "aeiouyà") and not any(a <= m.start() < b for a, b in links)]
    if len(words) < 3:
        return [(text, main)]
    typed = _went([m[0].lower().replace("’", "'") for m in words])
    if main in ("English", "Spanish"):
        typed = ["a" if w == "à" else w for w in typed]
    fits = [_fits(w) for w in typed]
    other, _ = _elsewhere(tuple(typed))
    known = _others().get(other, {}) if other in _NEAR else {}
    fits = [_own(list(_meant(w) or f) if max(f) < 2.5 and plain(w) not in known else f) for f, w in zip(fits, typed)]
    states = [*_KNOWN, other] if known else [*_KNOWN]
    if known:
        fits = [[*f, _parts(w, known, other) - 0.3] for f, w in zip(fits, typed)]
    for i, (before, w) in enumerate(zip(typed, typed[1:]), 1):
        if w == "las" and before != "a" and (fits[i - 1][2] >= fits[i - 1][1] - 0.5 or "tu" in typed[i + 1 : i + 2]):  # "tu l'as vu" or "te las doy"
            fits[i][2] = fits[i][1]
    if main == "Spanish":  # "le envie una foto", "me case", "si me vais a venir": Spanish verbs, though other languages have them
        for i, w in enumerate(typed[1:], 1):
            if typed[i - 1] in ("me", "te", "le", "les", "os", "nos", "lo", "la", "se") and verbs.infinitives(plain(w)):
                fits[i][1] = max(fits[i])
    # A capital inside a sentence is a name, in any language.
    for i, m in enumerate(words):
        if i and m[0][0].isupper() and not text.isupper() and not re.search(r"[.!?\n]\W*$", text[: m.start()]):
            fits[i] = [0.0] * len(states)
    best, back = list(fits[0]), []
    for i in range(1, len(words)):
        turn = _TURN if re.search(r"[^\w\s'’]|\n", text[words[i - 1].end() : words[i].start()]) or plain(typed[i]) in _JOINS else _TURN_IN_CLAUSE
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
        if s not in around and len(around) == 1:
            path[i] = min(around)
    # "my abuelo siempre dice ..., you know the rest": the "my" is meant, and no "muy".
    if 0 in path:
        for i, w in enumerate(typed[:-1]):
            if w in ("my", "the", "your") and path[i] in (1, 2) and (not i or path[i - 1] != path[i] or w != "my"):
                path[i] = 0
    cuts = [0, *(i for i in range(1, len(path)) if path[i] != path[i - 1]), len(path)]
    if len(cuts) == 2:
        return [(text, main)]
    out: list[tuple[str, str | None]] = []
    for a, b in zip(cuts, cuts[1:]):
        start = words[a].start() if a else 0
        if a:  # a link after a comma goes with what follows: "..., https://a1.com is down"
            gap = keep.STAND_IN.sub(lambda m: "x" * len(m[0]), text[words[a - 1].end() : start])
            start -= len(m[1]) if (m := re.search(r"[,.;:!?…\n)]\s+(x[^,.;:!?…\n]*)$", gap)) else 0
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
    return best if fits[best] - fits[main] >= _TURN else main


_AND = re.compile(r"(?:and|but|so|or|is|was|are|y|e|o|pero|es|et|mais|ou|est)\b(?!['’])", re.I)

_WHO_IS = re.compile(r"(?:i|you|he|she|it|we|they|that|there)['’](?:m|s|re)\b", re.I)


def join(typed: list[str], out: list[str]) -> str:
    """The corrected parts of a line in one again. The model writes each as a sentence of its own, so
    where the writer went on, the added capital and period go, and an "and" it left out comes back."""
    text = ""
    for i, (was, now) in enumerate(zip(typed, out)):
        lead, trail = was[: len(was) - len(was.lstrip())], was[len(was.rstrip()) :]
        was, now = was.strip(), now.strip()
        end = re.search(r"[^\w`]*$", was)[0]  # `: a stand-in ends in one
        if i + 1 < len(typed) and not re.search(r"[.!?…]", end):
            now = (re.sub(r"[^\w`]*$", "", now) or now) + end if re.search(r"[\w`]", was) else was
        if i and (m := re.match(r"(?:is|are)\b", was, re.I)) and (who := _WHO_IS.match(now)) and who[0].lower() not in was.lower():
            now = m[0] + now[who.end() :]  # "mi hermana | is gonna be late" -> "He's gonna be late"
        if i and (m := _AND.match(was)) and plain(m[0]) not in map(plain, _WORD.findall(now)[:2]):
            now = m[0] + " " + (now if re.match(r"I\b", now) else now[:1].lower() + now[1:])
        goes_on = i and not re.search(r"[.!?…\n][\s\"'”’»)]*$", text)
        if goes_on and (first := _WORD.match(was)):  # "im so | cansado de esto" -> "Estoy tan cansado de esto"
            begins = [plain(m[0]) == plain(first[0]) for m in list(_WORD.finditer(now))[:4]]
            if True in begins[1:] and not begins[0]:
                now = now[list(_WORD.finditer(now))[begins.index(True)].start() :]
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
    if ours < 2 and any(k in prompts.MEANS[c] and k in prompts.KNOWN[c] for c in _KNOWN if c != code):  # "porfa send me"
        return True
    if ours < 2 and code != "en" and k.endswith("ing") and prompts.known_stem(k, "en"):  # "reinstalling"
        return True
    theirs = max([prompts._bare_freqs(c).get(k, 0.0) for c in _KNOWN if c != code] + [_others().get(c, {}).get(k, 0.0) - 0.5 for c in _NEAR])
    if theirs < 3.5 or theirs - ours < 1.5 or ours >= 4:  # "come" is Spanish too
        return False
    if theirs >= 4.7 and not ours:  # "busy" is no "bus"
        return True
    return not any(k == plain(c) or minimal._slip(k, plain(c)) for c in prompts._word_cands(w, code) if c != w and prompts._freqs(code).get(c, 0.0) >= 4.0)


def borrowed(text: str, code: str) -> set[int]:
    """Where in text another language's words start: "homework" in Spanish, "tired" in "je suis so tired"."""
    found, last = set(), ""
    words = [(m.start(), m[0].lower()) for m in _WORD.finditer(text.replace("’", "'"))]
    for start, w in words:
        if is_borrowed(w, code) or last in _WITH[code] and _elsewhere_too(w, code):
            found.add(start)
        last = w
    for (i, a), (j, b) in zip(words, words[1:]):  # "cordiali saluti": the one says what the other is
        if (i in found) != (j in found) and _both_from(plain(a), plain(b), code):
            found |= {i, j}
    return found


def _both_from(a: str, b: str, code: str) -> bool:
    """Two words English, Spanish and French don't have, and another language does."""
    import prompts

    return min(len(a), len(b)) > 3 and any(min(known.get(a, 0.0), known.get(b, 0.0)) >= 3.5 for known in _others().values()) and not any(
        prompts._bare_freqs(c).get(w, 0.0) >= 3.0 for c in _KNOWN for w in (a, b))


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
