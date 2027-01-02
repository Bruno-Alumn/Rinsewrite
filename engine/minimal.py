"""Minimal fixes only garbled words, so a typed message stays as it was written but for those.

The model can't hold back that well: asked for the same, it corrects grammar, adds apostrophes, and at
times changes what was meant ("lo metio" -> "lo metí"). So here its text only says what each garbled
word was meant to be."""
from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache

import others
import prompts
import typed
import verbs
import shorthand
from shorthand import MEANS

_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_LAUGH = re.compile(r"(?:(?:[jh][aeiou]+){2,}[jh]*|a?(?:ha|ja){2,}\w?|x+d*|k+|w+|l+o+l+|a+h+|o+h+|u+h+|h+m+|m+h*m+|e+h+|z+)$")
_TWO = {"en": set("am an as at be by do go he if in is it me my no of oh ok on or so to up us we hi yo ya im id ur rn tv pc nd bc bf gf dm pm lmk omw ig".split()),
        "es": set("al da de di el en es fe ha he ir la le lo me mi ni no os se si su te ti tu un va ve vi ya yo ok pa tb xq pq hs ay oh eh ey".split()),
        "fr": set("ai as au bu ce ci de du en es et eu fa il je la le lu ma me mi mu ne ni nu on or ou pu sa se si su ta te tu un us va vu ya ok pk dc tt bi ah eh oh ho cv sv ca".split())}
_SURE = {"en": {"th": "the", "teh": "the", "hte": "the", "adn": "and", "yuo": "you", **{w: w + "'t" for w in ("wasn", "didn", "doesn", "isn", "couldn", "wouldn", "shouldn", "hasn", "aren", "weren")}}, "es": {"qu": "que", "uqe": "que"}, "fr": {"uqe": "que", "qeu": "que"}}
_SPOKEN = re.compile(r"(?:j[mtsl]?|ch)([^\W\d_]{3,})$")  # "jpeux", "jtappelle"
_ENDING = re.compile(r"(?:e?s|e?d|ing|n)$")
# Small words that are only typed twice by mistake. Others are meant: "please please", "many many", "he he", "nous nous".
ONCE = {code: frozenset(words.split()) for code, words in {
    "en": "the a an and or but to of in on at for from with by my your our their this is are was were be been have has will would can could should i you we they it its im",
    "es": "el la los las un una unos unas de del a al en con por y o e que se me te le les lo nos su sus mi mis tu tus es son esta pero porque",
    "fr": "le la les l un une des du de a au aux dans sur avec pour par et ou que qu je j tu il elle on ce cette mon ma mes ta tes sa ses est sont mais",
}.items()}
_ATTACHED = re.compile(r"(?:[mts]e|n?os|l[aeo]s?){1,2}$")
_CASUAL = {"ben", "bah", "pis", "ouai", "chui", "chuis", "nah", "wut", "wat", "dat", "dis", "dem", "tho", "thru", "pos", "pus", "nel", "nop"}
_ANYWHERE = set("ex cd tv dj pc mr dr sr st km cm kg ml vs ai qr wc xl xs hq hr eu uk la el al".split())
_KEYS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
_SOUND_ALIKE = [set(s.split()) for s in (
    "then than", "loose lose", "affect effect", "accept except", "quite quiet", "there their", "were where", "advise advice", "breath breathe", "weather whether",
    "valla vaya", "halla haya", "ces ses", "ces des", "mes mais", "dans sans", "peu peut", "leur leurs", "tous tout")]


def _bare(w: str) -> str:
    return prompts._norm(w).replace("'", "").replace("’", "")


def _verb(k: str) -> bool:
    """k is a form of a Spanish verb, perhaps one the word list lacks: "compadeces", "comportate", "esperandolos"."""
    for base in {k, _ATTACHED.sub("", k)}:
        if base != k and verbs.infinitives(base):
            return True
        for i in range(4, len(base)):
            if verbs._ENDING.fullmatch(prompts._norm(base[i:])) and any(typed._exists(base[:i] + end, "es") for end in ("ar", "er", "ir")):
                return True
    return False


@lru_cache(maxsize=4096)
def _fine(w: str, lang: str) -> bool:
    """w is how people write a word, if not always correctly: "dont", "jai", "jpeux", "sooo", "tmrw"."""
    code = prompts._CODES[lang]
    k = w.lower().replace("’", "'")
    if k in prompts._SLANG or k in MEANS[code] or k in shorthand.KNOWN[code] or _LAUGH.match(k):
        return True
    if k in prompts._MISSPELLED[code]:
        return False
    if len(k) < 3:
        return len(k) == 1 or k in _ANYWHERE or prompts._norm(k) in _TWO[code]
    if typed._known(k, code) or prompts.with_apostrophe(k, lang):
        return True
    if others.is_borrowed(k, code) or code == "es" and k.endswith("stes") and typed._exists(k[:-1], code):  # "fuistes"
        return True
    if code == "es" and _verb(k) and not any(  # "mircoles"
            prompts._freqs(code).get(c, 0.0) >= 4.3 and _slip(prompts._norm(k), prompts._norm(c)) == "less" for c in prompts._word_cands(k, code)):
        return True
    if code == "es" and prompts.known_stem(k, code):  # "pesadisima", "ratito"
        return True
    if code == "fr" and "'" in k and all(len(part) < 3 or _fine(part, lang) for part in k.split("'")):  # "t'enerver"
        return True
    if code == "fr" and (m := re.match(r"(\w{3,})e(?:e|s|es)$", k)) and typed._known(m[1] + "é", code):  # "envoyes"
        return True
    if code == "fr" and (m := re.match(r"(\w{4,}?)(?:ai[st]|aient|ions|ez|ons|er(?:ai[st]?|as?|ez|on[st]|aient)|ant)$", k)) and typed._known(m[1] + "er", code):  # "renovais"
        return True
    if code == "fr" and (prompts._contraction(k) or (m := _SPOKEN.match(k)) and prompts._freqs(code).get(m[1], 0.0) >= 3.5):
        return True
    if re.search(r"([^aeiouy])\1\1(?!$)", k) or re.search(r"([^aeiouy])\1\1$", k) and _fine(k[:-1], lang):  # "estrellla", "stufff" are slips, "sooo", "yesss" aren't
        return False
    short = re.sub(r"(.)\1{2,}", r"\1", k)
    return short != k and (len(short) < 3 or _fine(short, lang) or _fine(re.sub(r"(.)\1{2,}", r"\1\1", k), lang))


def _slip(x: str, y: str) -> str:
    """How a finger's one slip makes x of y: "swap" (two letters), "key" (the one next to it), "more" or "less" (a letter)."""
    if len(x) == len(y):
        off = [i for i, (p, q) in enumerate(zip(x, y)) if p != q]
        if len(off) == 2 and off[1] == off[0] + 1 and x[off[0]] == y[off[1]] and x[off[1]] == y[off[0]]:
            return "swap"
        return "key" if len(off) == 1 and any(y[off[0]] in row and x[off[0]] in row and abs(row.index(x[off[0]]) - row.index(y[off[0]])) == 1 for row in _KEYS) else ""
    a, b = sorted((x, y), key=len)
    return ("less" if a is x else "more") if len(b) == len(a) + 1 and any(b[:i] + b[i + 1 :] == a for i in range(len(b))) else ""


def _cost(x: str, y: str) -> float:
    kind = _slip(x, y)
    return 0.5 if kind == "swap" else 0.7 if kind else float(prompts.slips(x, y))


def _limit(x: str, y: str, joined: bool) -> float:
    if joined:
        return 0
    if len(x) < 3:  # "th" -> "the", but "om" is a club, not "on"
        return 0.7 if _slip(x, y) in ("swap", "less") else 0
    return 1 if len(x) < 5 else 2 if len(x) < 9 else 3


def _slipped(x: str, y: str, code: str) -> bool:
    """x, a real word, is y mistyped: "form" for "from". Not "veux" for "veut", which someone may write."""
    kind = _slip(x, y)
    if len(x) < 3 or len(y) < 3 or not kind or any({x, y} <= s for s in _SOUND_ALIKE) or x.lstrip("h") == y.lstrip("h"):
        return False
    if x in prompts._SLANG or x in MEANS[code] or x in _CASUAL or (code, x) in prompts._DISPLAY or code == "fr" and (x[1:] == y or prompts._contraction(x)):  # "jpeux" isn't "peux"
        return False
    freq = prompts._freqs(code)
    if code != "en" and prompts._bare_freqs(code).get(prompts._norm(x), 0.0) >= max(3.0, freq.get(x, 0.0) + 0.5):  # "pates" lacks its accent, not a "t"
        return False
    if x not in freq and code == "es" and (kind != "swap" and prompts._undoubled(x) != prompts._undoubled(y) or verbs.infinitives(x) & verbs.infinitives(y)):  # "sugeri"
        return False
    if kind != "swap" and freq.get(x, 0.0) >= 3.0 or typed._exists(x, code) and x not in freq:
        same = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
        if code != "en" and same >= min(3, max(len(x), len(y)) - 2) or code == "en" and _ENDING.sub("", x).rstrip("e") == _ENDING.sub("", y).rstrip("e"):
            return False
    return freq.get(y, 0.0) - freq.get(x, 0.0) >= 1.0


@lru_cache(maxsize=1024)
def _guesses(w: str, lang: str) -> tuple[str, ...]:
    """What w may have been meant as, going by its letters: "teh", "wasn" (wasnt), "gnl" (ngl)."""
    code = prompts._CODES[lang]
    casual = [c for c in (*prompts._SLANG, *(k for (of, k) in prompts._DISPLAY if of == code), *(prompts._CONTRACTED if code == "fr" else ()))
              if len(c) > 2 and _slip(w, c) == "swap" or len(c) > 3 and "'" not in c and _slip(w, c)]
    return (*prompts._word_cands(w, code), *sorted(casual))


@lru_cache(maxsize=4096)
def _apart(w: str, code: str) -> str | None:
    """Two words typed as one: "porquenos" -> "porque nos", "thegame" -> "the game"."""
    freq = prompts._bare_freqs(code)
    if len(w) < 6 or prompts.one_slip(w, code):
        return None
    for i in range(2, len(w) - 1):
        z = freq.get(w[:i], 0.0), freq.get(w[i:], 0.0)
        if min(z) >= 5.0 and max(z) >= 5.9:  # one of them a small word: "babyhouse" is one
            return f"{w[:i]} {w[i:]}"
    return None


@lru_cache(maxsize=4096)
def _theirs(w: str, code: str) -> str | None:
    """w is a word of the other two languages, one slip off: "tomorow" in Spanish, "luanch" in French."""
    if len(w) < 5 or prompts.one_slip(w, code):
        return None
    for other in prompts._CODES.values() if code == "en" else ("en",):  # not Spanish in French: "damso" is no "damos"
        if other == code or prompts._bare_freqs(other).get(prompts._norm(w), 0.0) >= 2.5:
            continue
        for c in (prompts._MISSPELLED[other].get(w), prompts.one_slip(w, other)):
            if c and prompts._freqs(other).get(c, 0.0) >= 4.2 and _slip(w, prompts._norm(c)) in ("swap", "less") and prompts._freqs(code).get(c, 0.0) < 4.5:
                return c
    return None


def _word_there(w: str, lang: str) -> bool:
    """w is a word, if a rare one: "llenad", "comptée"."""
    code = prompts._CODES[lang]
    return prompts._freqs(code).get(w, 0.0) < 2 and (_fine(w, lang) or prompts.is_form(prompts._norm(w), code) or code == "es" and bool(re.search("[aei]d$", w)))


def unslip(text: str, lang: str | None) -> str:
    """text with the words put right that need no model and are garbled in any style: a space typed a letter early
    or late ("ante sdel" -> "antes del") or not at all, and typos in the odd word of another language."""
    code = prompts._CODES.get(lang or "", "")
    if not code or not prompts._freqs(code):
        return text
    freq = prompts._bare_freqs(code)

    def shifted(a: str, b: str) -> str | None:
        z = freq.get(prompts._norm(a), 0.0), freq.get(prompts._norm(b), 0.0)
        odd = a if z[0] < z[1] else b
        if not (a + b).islower() or min(z) >= 3.0 and code != "en" or min(z) >= 4.3 or max(z) >= 4.3 and _word_there(odd, lang):
            return None
        for x, y in ((a + b[0], b[1:]), (a[:-1], a[-1] + b)):
            new = freq.get(prompts._norm(x), 0.0), freq.get(prompts._norm(y), 0.0)
            if min(new) >= (4.2 if max(z) < 3.5 else 5.2) and sum(new) - sum(z) >= 4.0 and max(len(x), len(y)) > 2:
                return f"{x} {y}"
        return None

    for m in reversed(list(re.finditer(r"(?<![\w'’@#/.-])(?=([^\W\d_]{2,}) ([^\W\d_]{2,})(?![\w'’@/-]|\.\w))", text))):
        if new := shifted(m[1], m[2]):
            text = text[: m.start()] + new + text[m.end(2) :]

    def word(m: re.Match) -> str:
        w = m[0]
        if not w.islower() or prompts._norm(w) in freq or _fine(w, lang) and not (others.is_borrowed(w, code) and _theirs(w, code)):
            return w
        return _apart(w, code) or _theirs(w, code) or w

    return re.sub(r"(?<![\w'’@#/.-])[^\W\d_]{5,}(?![\w'’@/-]|\.\w)", word, text)


def is_typed(text: str, lang: str | None) -> bool:
    """Someone typed this, going by how it's written: AI writing has capitals, apostrophes and a final period."""
    if lang not in prompts._CODES or prompts.looks_ai(text):
        return False
    code, words = prompts._CODES[lang], [m[0] for m in _WORD.finditer(text)]
    if not words:
        return False
    if words[0][0].islower() or any(w.islower() and (w in prompts._SLANG or w in MEANS[code] or not typed._exists(w, code)) for w in words):
        return True
    return not re.search(r"[.!?…:)\"”»]\s*$", text) and not any(p.search(text.replace("’", "'")) for p in (*prompts._AI_TELLS, _AI_TELLS, _STIFF))


_AI_TELLS = re.compile(  # what chatbots write in Spanish and French, plus comma openers in English; prompts.py has the English ones
    r"(?i)^(?:certainly|absolutely|of course),\s|[¡!]?\b(?:claro(?: que s[íi])?|por supuesto|bien s[ûu]r|absolument|certainement|excelente pregunta|excellente question)\s*!|^(?:claro|por supuesto|bien s[ûu]r)[,.]"
    r"|\b(?:espero que (?:esto|este (?:correo|mensaje)|te|le) (?:te |le )?(?:ayude|sirva|sea|encuentre)|no dud(?:es|e|en) en|cabe (?:destacar|mencionar|señalar)|en (?:conclusi[óo]n|resumen|definitiva)|asimismo"
    r"|(?:es|resulta) (?:fundamental|crucial|esencial|importante (?:destacar|recordar|tener))|no s[óo]lo\b.+\bsino|potenci(?:ar|a|ando)|fomentar|aprovechar al m[áa]ximo|(?:soluci[óo]n|enfoque|visi[óo]n|experiencia|estrategia) integral"
    r"|j'esp[èe]re que (?:cel[aà]|ce (?:message|mail|courriel))|n'h[ée]sitez pas|il (?:est (?:important|essentiel|crucial|primordial)|convient) d['e]|en (?:conclusion|r[ée]sum[ée]|d[ée]finitive)|par ailleurs"
    r"|non seulement|favoriser|optimiser|incontournable|au c(?:oe|œ)ur de)(?!\w)|\b(?:además|de plus),")


_STIFF = re.compile(  # letters and learned English, which Casual is there to loosen up
    r"(?i)\b(?:(?:i|we) (?:am|have been|will|would|look forward)|you are|it is|(?:do|does|did|is|are|was|were|will|would|could|should|has|have) not|cannot|dear (?:\w+ )?[A-Z]\w+,|please find|kindly|regards|sincerely|should you"
    r"|in order to|regarding|furthermore|additionally|assistance|prior to|at your earliest"
    r"|estimad[oa]s?|atentamente|cordial(?:es|mente)|le (?:informo|comunico|agradezco|ruego|escribo)|quisiera|a la brevedad|a la espera|en relación con|con respecto a|mediante"
    r"|veuillez|cordialement|je (?:vous (?:prie|remercie|informe|écris)|souhaiterais|souhaitais|tiens à)|suite à|dans l'attente|(?:madame|monsieur),|afin d[e']|concernant)(?!\w)")


def by_hand(text: str, lang: str | None) -> bool:
    """A person typed this, by all signs, and not to a stranger: Natural and Casual leave such text as it is. Without
    a sign, a longer text may be a chatbot's, and so may one with long words: "We are excited to announce"."""
    plain = text.replace("’", "'")
    if lang not in prompts._CODES or any(p.search(plain) for p in (*prompts._AI_TELLS, _AI_TELLS)):
        return False
    if is_typed(text, lang):
        return True
    words = re.findall(r"[^\W\d_]+", text)
    if re.search(r"[!?]{2}|\.{3}|…|\w{3}[.!?] [a-zà-ÿ]", text) or lang == "Spanish" and any(text.count(a) < text.count(b) for a, b in ("¿?", "¡!")) or (
            lang == "French" and re.search(r"\w pas(?! (?:de|du|d'|si)\b)(?!\w)", plain) and not re.search(r"\b(?:ne\b|n['’])|non pas", text, re.I)):  # "on peut pas laisser ça"
        return len(words) <= 60
    if _STIFF.search(plain):
        return False
    if len(words) < 8:
        return True
    avg, long_share = (4.8, 0.2) if lang == "English" else (5.5, 0.3)
    return len(words) <= 30 and sum(map(len, words)) < avg * len(words) and sum(len(w) > 7 for w in words) < long_share * len(words)


def as_written(src: str, out: str, lang: str) -> str:
    """src, with its garbled words the way they are in out, the model's text."""
    code = prompts._CODES[lang]
    a, b = list(_WORD.finditer(src)), list(_WORD.finditer(out))
    na, nb = ([_bare(m[0]) for m in ms] for ms in (a, b))
    garbled = [not (_fine(m[0], lang) and m[0].lower() not in _SURE[code] or m[0][0].isupper() and m.start() > 0 or re.search(r"[\d_@#/\\.]$", src[: m.start()]) or re.match(r"[\d_@/\\]|\.\w", src[m.end() :])) for m in a]
    at = others.borrowed(src, code)
    foreign = [m.start() in at for m in a]
    for i, w in enumerate(na):  # "je suis so tired"
        if foreign[i] or len(w) < 4 and w in others.SMALL[code] and any(foreign[max(0, i - 1) : i + 2]):
            garbled[i] = False
    bare = not re.search(r"\w['’]\w", src) and any(prompts.with_apostrophe(m[0].lower(), lang) or code == "fr" and prompts._contraction(m[0].lower()) for m in a)
    spare = Counter(nb) - Counter(na)  # what the model wrote that wasn't there
    back: list[tuple[int, int, str]] = []

    def put(i: int, i2: int, new: str) -> None:
        if a[i][0][0].islower() and new[0].isupper() and prompts._freqs(code).get(new.lower(), 0.0) >= 3.0:
            new = new[0].lower() + new[1:]
        elif a[i][0][0].isupper():
            new = new.upper() if len(a[i][0]) > 1 and a[i][0].isupper() else new[0].upper() + new[1:]
        without = re.sub(r"['’]", "", new)  # "tahts" is "thats"; whoever leaves them out does so everywhere
        no_mark = bare or without != new and not re.search(r"\w['’]\w", src) and sorted(_bare(new)) == sorted(na[i])
        back.append((a[i].start(), a[i2 - 1].end(), without if no_mark else new))

    for op, i, i2, j, j2 in SequenceMatcher(None, na, nb, autojunk=False).get_opcodes():
        if op == "equal":  # the model missed "emjor" and "aamiga", or it's a name
            for k in range(i, i2):
                if garbled[k] and na[k] in _SURE[code]:
                    put(k, k + 1, _SURE[code][na[k]])
                elif garbled[k] and a[k][0].islower() and len(na[k]) > 4:
                    w = next(iter(_guesses(a[k][0], lang)), "")
                    if prompts._freqs(code).get(w, 0.0) >= 4.5 and (_slip(na[k], _bare(w)) == "swap" or _slip(na[k], _bare(w)) == "more" and "ee" not in na[k] and prompts._undoubled(na[k]) == prompts._undoubled(_bare(w))):
                        put(k, k + 1, w)
            continue
        if op == "delete" and i2 == i + 1 and na[i] in ONCE[code]:  # "my my charger", "the the cat"
            if i and na[i] == na[i - 1]:
                back.append((a[i - 1].end(), a[i].end(), ""))
                continue
            if not i and i2 < len(na) and na[i] == na[i2]:
                back.append((a[i].start(), a[i2].start(), ""))
                continue
        j, j2 = max(0, j - 2), min(len(b), j2 + 2)  # what it was meant to be may be next to it
        k = i
        while k < i2:
            picks: list[tuple[float, int, str]] = [(0.6, 1, _SURE[code][na[k]])] if garbled[k] and na[k] in _SURE[code] else []
            for n in range(j, j2):
                for m, q in ((1, 1), (1, 2), (2, 1)):  # one word, two typed as one, one typed as two
                    if k + m > i2 or n + q > j2 or not any(garbled[k : k + m]) or not any(spare[w] for w in nb[n : n + q]):
                        continue
                    x, y = "".join(na[k : k + m]), "".join(nb[n : n + q])
                    d = _cost(x, y)
                    if m == q == 1 and d <= 2 and (d < 2 or len(x) > 5) and y in (likely := [_bare(w) for w in _guesses(a[k][0].lower(), lang)]):
                        d = min(d, 0.9 if y == likely[0] or _cost(x, likely[0]) >= 1 else 1.5)  # both the model and the letters say so
                    if d <= _limit(x, y, m + q > 2) and all(typed._exists(w[0], code) or _fine(w[0], lang) or w[0][0].isupper() for w in b[n : n + q]):
                        picks.append((d, m, out[b[n].start() : b[n + q - 1].end()]))
            if garbled[k]:
                for rank, w in enumerate(_guesses(a[k][0].lower(), lang)):
                    if (d := _cost(na[k], _bare(w))) <= _limit(na[k], _bare(w), False) and d < 1:
                        picks.append((d + 0.45 + rank * 0.1, 1, w))
            if picks:
                _, m, new = min(picks)
                put(k, k + m, new)
                k += m
                continue
            if not garbled[k] and not foreign[k]:
                slip = next((b[n][0] for n in range(j, j2) if spare[nb[n]] and not re.search(r"['’]", b[n][0]) and _slipped(na[k], nb[n], code)), None)
                if slip:
                    put(k, k + 1, slip)
            k += 1
    for start, stop, new in sorted(back, reverse=True):
        src = src[:start] + new + src[stop:]
    return src
