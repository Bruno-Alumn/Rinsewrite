"""Light fixes spelling, apostrophes, accents and wrong words. The model, asked for that, changes more:
it starts sentences in small letters, takes real words for others ("dieta" -> "día"), names and slang for
typos, and adds and drops words. What isn't Light's to change goes back to how it was typed."""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache

import keep
import minimal
import others
import prompts
import typed
import verbs

_WORD = re.compile(rf"(?:{keep.STAND_IN.pattern})|[^\W_]+(?:['’][^\W_]+)*")


def _words(text: str) -> list[re.Match]:
    return list(_WORD.finditer(text))


def _is_word(m: re.Match) -> bool:
    return not keep.STAND_IN.fullmatch(m[0])


# -- capitals -----------------------------------------------------------------------------

def _starts(text: str, words: list[re.Match], k: int) -> bool:
    """The k-th word starts a sentence: nothing but marks before it, or the end of another sentence or an emoji."""
    k0 = next((n for n in range(k, 0, -1) if _is_word(words[n - 1])), 0)
    if not k0:
        return True
    gap = text[words[k0 - 1].end() : words[k].start()]
    return bool(re.search(r"[.!?…][^\w\s]*\s", gap)) or any(unicodedata.category(c) == "So" for c in gap)


def _pairs(a: list[str], b: list[str]):
    """The places in a and in b that stand for each other."""
    for _, i, i2, j, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if i < i2 or j < j2:
            yield i, i2, j, j2


def capitals(src: str, out: str) -> str:
    """out with the capitals of src where a sentence starts ("Me encanta" -> "me encanta") and in words that are
    all capitals ("NO quiero" -> "no quiero"). One inside a sentence may be a mistake: "los Colombianos"."""
    a, b = _words(src), _words(out)
    if not a or not b:
        return out
    loud = [len(m[0]) > 1 and m[0].isupper() for m in a]
    loud = [x or m[0].isupper() and (k > 0 and loud[k - 1] and not _starts(src, a, k) or k + 1 < len(a) and loud[k + 1] and not _starts(src, a, k + 1)) for k, (x, m) in enumerate(zip(loud, a))]  # "QUE HACES A las 5", not "STOP! A apple"
    new = [m[0] for m in b]
    first = {0: 0}  # whatever the first words are now
    for i, i2, j, j2 in _pairs([prompts._norm(m[0]) for m in a], [prompts._norm(m[0]) for m in b]):
        if i2 - i == j2 - j:
            pairs = list(zip(range(i, i2), range(j, j2)))
            for k, n in pairs:
                if loud[k] and _is_word(b[n]):
                    new[n] = new[n].upper()
                elif _is_word(b[n]) and new[n].islower() and any(c.isupper() for c in a[k][0][1:]) and _plain(a[k][0]) == _plain(new[n]):  # "iPhone"
                    new[n] = a[k][0]
        else:
            pairs = [(i, j)] if i < i2 and j < j2 else []
            if i < i2 and all(loud[i:i2]):  # "PORFAVOR" -> "por favor"
                new[j:j2] = [w.upper() if _is_word(m) else w for w, m in zip(new[j:j2], b[j:j2])]
        for k, n in pairs:
            if k and _starts(src, a, k):
                first[k] = n if _starts(out, b, n) else n - 1 if n and _starts(out, b, n - 1) else -1  # a word may be new before it
    for k, n in first.items():
        if n >= 0 and a[k][0][0].isupper() and _is_word(b[n]) and new[n].islower():  # not "iPhone"
            new[n] = new[n][0].upper() + new[n][1:]
    for m, w in zip(reversed(b), reversed(new)):
        out = out[: m.start()] + w + out[m.end() :]
    return out


# -- words --------------------------------------------------------------------------------

def _plain(w: str) -> str:
    return prompts._norm(w).replace("'", "").replace("’", "").replace("œ", "oe").replace("æ", "ae")


_SOUNDS = {code: [(re.compile(a), b) for a, b in rules] for code, rules in {
    "es": [(r"qu(?=[ei])|[qk]", "K"), (r"ch", "C"), (r"h", ""), (r"cc(?=[ei])", "s"), (r"c(?=[ei])|z|(?<=.)x", "s"), (r"c", "K"), (r"ll", "y"),
           (r"gu(?=[ei])", "G"), (r"g(?=[ei])", "j"), (r"G", "g"), (r"w", "gu"), (r"v", "b"), (r"n(?=[bp])", "m"), (r"y(?![aeou])", "i"), (r"(.)\1", r"\1")],
    "fr": [(r"(?:er|ez|ee|ais?|ait|aient|et)$", "E"), (r"(?<=\w)[stdxzp]+$", ""), (r"\+", ""), (r"ph", "f"), (r"qu|q|k", "K"), (r"ch", "C"), (r"h", ""),
           (r"c(?=[eiy])|sc(?=[eiy])", "s"), (r"c", "K"), (r"ge(?=[ao])|g(?=[eiyE])", "j"), (r"gu(?=[eiE])", "g"), (r"eau|au", "o"),
           (r"ain|ein|[iuy][nm](?![aeiouynmE])", "I"), (r"[ae][nm](?![aeiouynmE])", "A"), (r"o[nm](?![aeiouynmE])", "O"), (r"ai|ei", "E"), (r"y", "i"), (r"z", "s"), (r"(.)\1", r"\1")],
    "en": [(r"(.)\1", r"\1")],
}.items()}
_SHORT_FR = {**dict.fromkeys("et es est ai aie aies ait aient hais hait".split(), "E"), **{w: w[0].replace("c", "s") + "E" for w in "ces cest ses sest sais sait des les mes mais met mets mest tes test".split()}}
_ALIKE = {"en": [set(s.split()) for s in (
    "then than", "to too two", "there their theyre", "your youre ur", "its", "were where wear", "lose loose", "affect effect", "accept except", "weather whether",
    "brake break", "piece peace", "by buy bye", "hear here", "new knew", "no know now", "right write", "wait weight", "week weak", "whole hole", "whose whos", "passed past",
    "of off have", "quite quiet quit", "bare bear", "meet meat", "see sea", "one won", "our are hour", "for four", "would wood", "threw through", "though thought through",
    "advice advise", "breath breathe", "choose chose", "lead led", "waist waste", "which witch", "sell sale", "close clothes cloths", "desert dessert", "were was",
    "sense since", "live leave", "this these", "woman women", "man men", "allowed aloud", "does dose", "every very", "fell feel", "than that", "an and", "like lick",
    "the they them", "a an the", "in on at", "who how", "want won", "some same", "been being", "thing think", "i im ive", "he hes", "me my", "her here", "if of", "do so to",
    # the rest of those that sound the same, or nearly
    "add ad", "aisle isle", "alter altar", "angel angle", "ate eight", "barley barely", "been bean", "below bellow", "board bored", "border boarder", "bread bred", "capital capitol", "cell sell", "sent cent scent",
    "cereal serial", "chili chilly", "site sight cite", "course coarse", "college collage", "complement compliment", "conscience conscious", "council counsel", "customer costumer", "dairy diary", "decent descent", "definitely defiantly",
    "device devise", "die dye", "discreet discrete", "dual duel", "ensure insure", "fair fare", "farther further", "feet feat", "find fined", "flour flower", "formally formerly", "forth fourth", "guessed guest", "hair hare", "hall haul",
    "heal heel", "heard herd", "hi high", "horse hoarse", "idle idol", "knight night", "knot not", "knows nose", "later latter", "lesson lessen", "lightning lightening", "loan lone", "made maid", "mail male", "main mane", "mind mined",
    "minor miner", "moral morale", "muscle mussel", "none nun", "pale pail", "pain pane", "pair pear pare", "patience patients", "pause paws", "peak peek", "personal personnel", "plain plane", "pole poll", "poor pour", "pray prey",
    "presence presents", "principal principle", "profit prophet", "rain reign", "raise rise rays", "read red", "role roll", "root route", "sail sale", "scared scarred", "scene seen", "seem seam", "so sew sow", "soul sole", "some sum",
    "son sun", "stair stare", "steak stake", "stationary stationery", "steal steel", "suite sweet", "tail tale", "taught thought", "through thorough", "tide tied", "toe tow", "vain vein", "wander wonder", "warn worn", "way weigh",
    "wine whine", "worse worst", "wrap rap")],
    "es": [], "fr": [set(s.split()) for s in ("sa ca", "ce se", "a as", "la las", "le la les l", "un une", "du de des d", "au a aux", "mon ma", "ton ta", "son sa", "ce cet cette", "quel que", "tout toute tous toutes", "dans den", "sans sen", "vus vous", "nus nous")]}


_VOWELS = set("aeiouy")
_LETTERS = [set("bv"), set("scz"), set("ckq"), set("gj"), set("mn"), set("iy"), set("sx")]
_ROWS = {"": ("qwertyuiop", "asdfghjkl", "zxcvbnm"), "fr": ("azertyuiop", "qsdfghjklm", "wxcvbn")}  # people type French on either keyboard
_KEYS = {code: [{x: (row, at) for row, keys in enumerate(rows) for at, x in enumerate(keys)} for of, rows in _ROWS.items() if of in ("", code)]
         for code in _SOUNDS}


@lru_cache(maxsize=4096)
def _letter(x: str, y: str, code: str) -> float:
    """How far off x is, typed for y."""
    if any({x, y} <= s for s in _LETTERS):
        return 0.4
    for keys in _KEYS[code]:
        if x in keys and y in keys:
            (above, i), (below, j) = sorted((keys[x], keys[y]))
            if below == above and j - i == 1 or below - above == 1 and j - i in (-1, 0):
                return 0.7
    return (0.9 if code == "en" else 1.3) if {x, y} <= _VOWELS else 2


@lru_cache(maxsize=4096)
def _off(a: str, b: str, code: str) -> float:
    """How far off a is, typed for b: two letters swapped count half a slip, a letter typed once or twice less."""
    rows = [[0.0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        for j in range(len(b) + 1):
            same = i and j and a[i - 1] == b[j - 1]  # "todoo", "comitee"
            ways = [rows[i - 1][j] + (0.3 if same and a[i - 2 : i - 1] == a[i - 1] else 0.7)] if i else []
            ways += [rows[i][j - 1] + (0.3 if same and b[j - 2 : j - 1] == b[j - 1] else 0.7)] if j else []
            if i and j:
                ways.append(rows[i - 1][j - 1] + (0 if a[i - 1] == b[j - 1] else _letter(a[i - 1], b[j - 1], code)))
                if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                    ways.append(rows[i - 2][j - 2] + 0.5)
            rows[i][j] = min(ways, default=0.0)
    return round(rows[-1][-1], 1)


def _mistyped(x: str, y: str, code: str, name: bool = False) -> bool:
    """x, which is no word, was meant as y: the longer it is, the more may be wrong with it, and y the rarer.
    A capital may make it a name: "Lewan"."""
    far, often, long = _off(x, y, code), prompts._bare_freqs(code).get(y, 0.0), len(x)
    if code == "fr":  # "semene", "anniversere"
        far = min(far, 0.7 + _off(*(re.sub("[ae]i", "e", w) for w in (x, y)), code))
    kind = minimal._slip(x, y)
    if kind == "swap" or x[:1] == y[:1] and far <= 0.3 and len(y) > 2:  # "enconrtar", "succcess"
        return True
    if far <= 0.7 and kind in ("key", "less") or far <= 0.7 and long == len(y) or kind == "more" and len(y) > 2 and not x.startswith(y) and not x.endswith(y):
        least = next((least for most, least in ((3, 4.6 if code == "en" else 5.5), (4, 4.0), (5, 3.6 if code == "en" else 3.2), (6, 2.8)) if long <= most), 0.0)
        return long > 2 and often >= (max(least, 4.0 if long == len(y) else 4.5) if name else least)
    if kind:  # a letter too many at one end: "randoms", "Kpop", but "stomache"
        return long > 4 and often >= (4.0 if code == "en" and x == y + "e" and not name else 5.5)
    if long > 4 and x[:1] == y[:1] and sorted(x) == sorted(y) and often >= 3.5:  # "yatch", "tradegy", "murciegalo"
        return True
    if long > 4 and far <= 1.4 and often >= 5.3 and len(y) > long and not y.startswith(x) and (left := iter(y)) and all(c in left for c in x):  # "rember", "tambn", "toujor"
        return True
    return any(long >= least and far <= most and often >= common for least, most, common in (
        (5, 1.0, 4.0), (6, 1.2, 5.0), (7, 1.0, 3.5), (7, 1.4, 4.5), (8, 1.2, 2.5), (8, 1.3, 3.3), (8, 1.4, 4.6), (9, 1.4, 4.0), (9, 1.6, 4.5), (10, 1.4, 3.0), (11, 1.6, 3.9)))  # "brogth", "leasure", "boujour", "wensday", "resheduel", "schedual", "excersize"


@lru_cache(maxsize=8192)
def _heard(w: str, code: str) -> frozenset[str]:
    """Roughly how w, without its accents, may sound: "valla" like "vaya", "echo" like "hecho", "manger" like "mange"."""
    ways = [w]
    if code == "fr":
        if w in _SHORT_FR:
            return frozenset({_SHORT_FR[w]})
        if len(w) > 2 and (m := re.search(r"(?<!e)es?$", w)):  # a silent "e", or "é"
            ways = [w[: m.start()] + "+", w[: m.start()] + "E"]
        elif len(w) > 4 and w.endswith("ent"):
            ways = [w[:-3] + "+", w]
    heard = set()
    for w in ways:
        for a, b in _SOUNDS[code]:
            w = a.sub(b, w)
        heard.add(w)
    return frozenset(heard)


def _sounds_like(x: str, y: str, code: str, new: str = "") -> bool:
    """x, typed, sounds like y. With its accents, if it has any, y is new: "poser" like "posé", not "pose"."""
    if any({x, y} <= s for s in _ALIKE[code]):
        return True
    heard, first = _heard(y, code), {x[0], y[0]}
    if code == "fr" and new and len(heard) > 1 and not y.endswith("ent"):
        heard = {w for w in heard if w.endswith("E") == bool(re.search("ée?s?$", new.lower()))}
    if code == "fr" and new and not typed._exists(x, code):  # "passpor" for "passeport"
        heard = heard | _heard(re.sub(r"(?<=[^\W\daeiouy])e(?=[^\W\daeiouyx][aeiouy])", "", y), code)
    return bool(_heard(x, code) & heard) and (code != "fr" or len(first) == 1 or first <= set("cskq") or first <= _VOWELS or "h" in first or first == {"f", "p"} and (x.startswith("ph") or y.startswith("ph")))


_IRREGULAR_FR = [re.compile(rf"(?:{forms})$") for forms in (
    typed._IRREGULAR_FR[0].pattern[3:-2], typed._IRREGULAR_FR[1].pattern[3:-2], r"vai?s?|vont|all(?:e[zrs]?|ons|ee?s?|ai\w*|ant)|ir(?:ai[st]?|as?|ons|ont|ez|aient)|aill\w+",
    r"(?:re|de)?fai\w+|(?:re|de)?fi[st]|(?:re)?font|(?:re)?fer(?:ai\w*|as?|ons|ont|ez)|fass\w+", r"p(?:eu[xt]?|euvent|ouv\w+|ourr\w+|us?|uiss\w+)", r"v(?:eu[xt]|eulent|oul\w+|oudr\w+|euill\w+)",
    r"d(?:oi[st]|oivent|ev(?:oi\w+|ons|ez|ai\w+|r\w+)|us?|ue?s?)", r"s(?:ai[st]?|av\w+|aur\w+|ach\w+|us?)", r"(re|de|par|sou|pre)?v(?:iens?|ient|iennent|en\w+|iendr\w+|in[st]?)",
    r"(?:re)?v(?:oi[srt]?|oient|oy\w+|err\w+|ue?s?|it|is)", r"(ap|com|re|sur|entre)?pr(?:en\w+|ise?s?|it|ir\w+)", r"(re|inter|pre)?di(?:s|te?s?|re|r(?:ai|as|a|ons|ez|ont)\w*|s(?:ent|ait?s?|ons))",
    r"(re|per|pro|ad|com|sou)?m(?:et\w*|ise?s?|it|ir\w+)", r"(re|ob|ap|sou|entre)?t(?:iens?|ient|iennent|en(?:ir|u\w*|ons|ez|ai\w*)|iendr\w+|in[st]?)")]


@lru_cache(maxsize=4096)
def _verbs_fr(w: str) -> frozenset[str]:
    """The regular verbs w may be a form of: "amplifier" and "amplifies" -> amplifier."""
    found = set()
    for ends, inf in ((r"er|ez|ee?s?|es?|ent|ons|ions|iez|ant|ai[st]?|aient|a|er(?:ai[st]?|as?|ons|ont|ez|aient)", ("er",)),
                      (r"i(?:[strx]|e?s?|ss\w+|r\w+)?|u(?:e?s?)?|s|t|d|ent|ons|ez|ant|ai[st]|aient|e|es|re|r(?:ai[st]?|as?|ons|ont|ez|aient)", ("ir", "re"))):
        for m in re.finditer(rf"(?:{ends})$", w):
            stem = w[: m.start()]
            found |= {stem + end for end in inf if len(stem) > (1 if end == "er" else 2) and ((z := prompts._bare_freqs("fr").get(stem + end, 0.0)) >= 2.0 or z == 0 and stem + end in prompts._rare("fr"))}
    return frozenset(found)


def _verb_fr(w: str) -> bool:
    return bool(_verbs_fr(w)) or any(f.match(w) for f in _IRREGULAR_FR)


def _stem(w: str, code: str) -> str:
    """w without the ending that says how many, and he or she."""
    if code == "es":
        return re.sub(r"(?:[aeo]s?|s)$", "", re.sub("ces$", "z", w))
    w = re.sub(r"s$|x$", "", re.sub(r"aux$", "al", w))
    return re.sub(r"(.)\1$", r"\1", re.sub(r"e$", "", re.sub(r"euse$", "eu", re.sub(r"ive$", "if", w))))


_LANGS = {code: lang for lang, code in prompts._CODES.items()}
_ELISION = re.compile(r"((?:[cdjlmnst]|qu)['’])(\w{2,})$", re.I)
_FORMS_EN = [set(s.split()) for s in ("am is are was were", "be been being", "have has had having", "do does did done doing", "dont doesnt didnt", "havent hasnt hadnt", "isnt arent wasnt werent")]


def _bases(w: str) -> set[str]:
    """What w may be a form of, in English: "making" -> make, "friends" -> friend."""
    found = {w}
    for end in ("ing", "ed", "er", "est", "es", "s"):
        stem = w[: -len(end)]
        if w.endswith(end) and re.search("[aeiouy]", stem) and not w.endswith("ss"):
            found |= {stem} if end == "s" else {stem, stem + "e", *([stem[:-1]] if stem[-1:] == stem[-2:-1] else []), *([stem[:-1] + "y"] if stem[-1:] == "i" else [])}
    return {b for b in found if len(b) > 2 or b in ("go", "do", "be")}


def _one_word(x: str, y: str, code: str) -> bool:
    """Forms of one word: "nuevo" and "nuevos", "veux" and "veut", "go" and "went"."""
    if code == "es" and verbs.infinitives(x) & verbs.infinitives(y):
        return True
    if code == "fr" and (_verbs_fr(x) & _verbs_fr(y) or any((a := f.match(x)) and (b := f.match(y)) and a.groups() == b.groups() for f in _IRREGULAR_FR)):
        return True
    if code == "en":
        return prompts.irregular(x, y) or any({x, y} <= s for s in _FORMS_EN) or any(typed._exists(b, code) for b in _bases(x) & _bases(y))
    a, b = _stem(x, code), _stem(y, code)
    return a == b and len(a) > 1


_STRETCHED = re.compile(r"([aeiouy])\1\1|([^\W\d])\2\2$")  # "nooo", "yesss", not "succcess"
_DERIVED = re.compile(r"(\w{3,}?)(?:d(?:or|er)[aeo]?s?|er[oa]s?|ist[ao]s?|ismos?|os[oa]s?|az[oa]s?|ot[ea]s?|erias?|mente|ables?|ear)$")
_ABOUT_US = re.compile(r"(?:est(?:oy|as|amos|ais|uve|aba|abas)|soy|eres|sos|somos|sois|fui|ando|andas|sigo|sigues|quede|siento|yo|tu|vos|nosotr[oa]s|me|te|nos|os|\w+ste|\w{3,}mos)$")


def _as_said(x: str, y: str, code: str) -> bool:
    """x is right as people say or write it, if not in any list, and y is another word: "ahorrad" -> "ahorrar",
    "cansao" -> "canso", "nocheee" -> "noches"."""
    if _STRETCHED.search(x) and minimal._fine(re.sub(r"(.)\1+", r"\1", x), _LANGS[code]) or len(x) > 7 and x == "a" + y:  # "aromantic" -> "romantic"
        return True
    near = _off(x, y, code) <= 0.7
    if code == "fr":
        return x in ("iel", "iels")
    if code == "en":
        return x.endswith("in") and y == x + "g"  # "comin"
    if code != "es":
        return False
    if x == y + "s" and not (x.endswith("stes") and verbs.infinitives(y)) or re.search(r"[aei]d$", x) and x[:-1] + "r" in verbs._verbs():  # "fotos randoms", not "dijistes"
        return True
    if not (near and len(x) == len(y)) and (m := _DERIVED.match(x)) and any(prompts._freqs(code).get(m[1] + end, 0.0) >= 3.0 for end in ("", *(() if x.endswith("mente") else ("a", "e", "o", "ar", "er", "ir")))):
        return True
    return _off(x, y, code) > 1 and bool(re.search(r"[aei]r$", x) and re.search(r"[aei]r$", y)) or x.endswith("ao") and x[:-1] + "do" != y and prompts._bare_freqs(code).get(x[:-1] + "do", 0.0) > 2


_ONE = set("un el este ese aquel del al otro mucho nuestro algun ningun una la esta esa aquella otra mucha nuestra mi tu su cada".split())
_MANY = set("unos los estos esos aquellos otros muchos nuestros unas las estas esas aquellas otras muchas nuestras mis tus sus dos tres cuatro cinco seis".split())


_HE = set("un el este ese aquel del al otro mucho nuestro unos los estos esos aquellos otros muchos nuestros".split())
_SHE = set("una la esta esa aquella otra mucha nuestra unas las estas esas aquellas otras muchas nuestras".split())


def _agrees(before: str, x: str, y: str) -> bool:
    """Spanish: x has the number and gender of the word before it, and y others: "los cines" -> "los cine"."""
    if before in _ONE | _MANY and x.endswith("s") != y.endswith("s"):
        return x.endswith("s") == (before in _MANY)
    ends = x.rstrip("s")[-1:] + y.rstrip("s")[-1:]
    return before in _HE and ends == "oa" or before in _SHE and ends == "ao"


_NO_ENGLISH = re.compile(typed._NO_ENGLISH.pattern + r"| \bha(?:ve|s)\ \w+\ years\ old\b", re.X | re.I)


_DO = ("be|do|go|get|have|make|take|see|say|tell|know|think|come|give|find|work|play|call|try|ask|need|feel|leave|put|keep|let|show|help|start|run|move|live|write|sit|stand|lose|pay"
       "|meet|learn|change|watch|follow|stop|speak|read|spend|grow|open|walk|win|teach|buy|send|stay|eat|drink|sleep|drive|talk|look|use|want|hear|sing|dance|study|clean|cook|visit|finish|wait")
# Words that people leave out and English can't do without: "i want go" -> "I want to go", "it will perfect", "cheering iran".
_NEEDED_EN = re.compile(rf"(?:want|need|try|like|love|hope|plan|decid|forg[eo]t)\w* < to > (?:{_DO})$|\b(?:going|able|supposed|used|ready|have|has|had) < to > (?:{_DO})$|\b(?:listen\w*|forward|belongs?) < to > "
                        r"|^(?:will|would|should|could|can|may|might|must|wont|cant|dont|to) < be > |^(?:wait|look|cheer)\w* < for > ")


class _Change:
    """What the model made of src, word by word."""

    def __init__(self, src: str, out: str, lang: str) -> None:
        self.src, self.out, self.lang, self.code = src, out, lang, prompts._CODES[lang]
        self.a, self.b = _words(src), _words(out)
        self.na, self.nb = ([_plain(m[0]) for m in ms] for ms in (self.a, self.b))
        foreign = others.borrowed(src, self.code)
        self.foreign = [m.start() in foreign for m in self.a]
        spans = [m.span() for m in _NO_ENGLISH.finditer(src)] if self.code == "en" else []
        self.wrong = {k for k, m in enumerate(self.a) if any(at <= m.start() < to for at, to in spans)}

    def garbled(self, k: int) -> bool:
        """Nobody writes the k-th word like that on purpose."""
        w = self.a[k]
        if not _is_word(w) or not (w[0].isalpha() or "'" in w[0] or "’" in w[0]) or self.foreign[k]:
            return False
        return not minimal._fine(w[0].replace("’", "'"), self.lang) or self.code == "fr" and w[0].lower() != self.na[k] and not typed._exists(w[0], "fr") and "'" not in w[0] and "’" not in w[0]  # "êre"

    def may(self, k: int, n: int, strict: bool = False) -> bool:
        """The k-th word typed may have been meant as the n-th of out, or is the same word."""
        x, y, code = self.na[k], self.nb[n], self.code
        if x == y:
            return True
        if code == "fr" and (p := _ELISION.match(self.a[k][0])) and _plain(p[2]) == y:  # "je l'ai parlé" isn't "je ai parlé"
            return False
        if not x.isalpha() or not y.isalpha():
            return False
        new = self.b[n][0]
        exists = typed._exists(new, code) or code == "fr" and "'" in new.replace("’", "'")
        if exists and prompts._MISSPELLED[code].get(x) == y:
            return True
        if exists and not (strict and {len(x), len(y)} & {1, 2, 3}) and _sounds_like(x, y, code, new) and not _STRETCHED.search(x):
            return True
        if (code, x, y) == ("fr", "en", "a"):  # "en paris", not "en vélo"
            return not strict and any(m[0][0].isupper() for m in self.b[n + 1 : n + 2])
        if code == "fr" and (p := _ELISION.match(self.a[k][0])) and (q := _ELISION.match(new)) and _plain(p[1]) == _plain(q[1]):  # "l'huiel"
            x, y, new = _plain(p[2]), _plain(q[2]), q[2]
            exists = typed._exists(new, code)
        if _as_said(x, y, code):
            return False
        name = self.a[k][0][0].isupper() and (not _starts(self.src, self.a, k) or self.a[k][0].isupper())
        if code == "en" and exists and (k in self.wrong or prompts.irregular(x, y)):  # "goed"
            return True
        if code == "en" and self.foreign[k] and exists and not strict and len(x) >= 7 and not self.a[k][0][0].isupper():  # "relevent", "independance", "pacient"
            often = prompts._bare_freqs("en").get(y, 0.0)
            if _off(x, y, "en") <= 0.9 and often >= (3.5 if len(x) >= 10 else 4.0) or x.endswith("cient") and y == x[:-5] + "tient" and often >= 4.0:
                return True
        garbled = self.garbled(k)
        if code == "fr" and exists and k and self.na[k - 1] in typed._SUBJECT | ({"nous", "vous"} if garbled else set()) and minimal._slip(x, y) and _verb_fr(y) and not _verb_fr(x) and (
                garbled or prompts._bare_freqs(code).get(x, 0.0) < 5.5):  # "vous aez", "je dos"
            return True
        if garbled:
            if not exists and not new[0].isupper():
                return False
            if name:
                return minimal._slip(x, y) == "swap" or len(x) > 5 and bool(minimal._slip(x, y)) and prompts._bare_freqs(code).get(y, 0.0) >= 4.5
            return _mistyped(x, y, code, self.a[k][0][0].isupper())
        if self.foreign[k] or not exists or strict:
            return False
        if code == "es" and len(x) > 3 and not typed._exists(self.a[k][0], code) and x not in prompts._unaccented(code) and not verbs.infinitives(x) & verbs.infinitives(y) and minimal._slip(x, y) in ("swap", "less"):
            return prompts._bare_freqs(code).get(y, 0.0) >= (4.3 if len(x) < 6 else 3.5)  # only the form of a verb by its ending: "etas", "vueta"
        if code == "es" and bool(verbs.infinitives(x)) != bool(verbs.infinitives(y)) and _stem(x, code) + "o" != x:  # "me dueles" -> "me duelos"
            return minimal._slipped(x, y, code)
        if code == "es" and re.search("[áéí]s$", self.a[k][0]) and x != "estas" and verbs.infinitives(x):  # "querés"
            return False
        if code == "es" and (verbs.infinitives(x) & verbs.infinitives(y)) and not (_stem(x, code) == _stem(y, code) and n and self.nb[n - 1] in _ONE | _MANY):
            return verbs._was_wrong(self.a[k][0], new, k, n, [m[0] for m in self.a], ["cual" if m[0].lower() == "qué" else m[0] for m in self.b], self.src, False)  # "qué triste" asks for no subjunctive
        if _one_word(x, y, code):
            if code == "en" and y.endswith("ing") and self.nb[max(0, n - 1) : n] == ["to"] and not {"forward", "used", "addicted", "accustomed"} & set(self.nb[max(0, n - 3) : n]):  # "hard to believe"
                return False
            if code == "fr" and x.endswith("er") and y != x + "s" and _verbs_fr(x) and not {"qui", *typed._SUBJECT, "nous", "vous"} & set(self.na[max(0, k - 2) : k]):  # "se poser" -> "se pose"
                return False
            if code == "es" and re.fullmatch(r"(\w+)[ao](s?) \1[ao]\2", f"{x} {y}") and (  # "estoy harta", "dejaste seco y orgullosa", "ni loca"
                    any(_ABOUT_US.match(w) for w in self.na[max(0, k - 6) : k]) or not any(self.gender(m) == y.rstrip("s")[-1] for m in range(max(0, n - 4), min(len(self.nb), n + 2)) if m != n)):
                return False
            return not (code == "es" and k and _agrees(self.na[k - 1], x, y))
        return minimal._slipped(x, y, code) and (code == "en" or minimal._slip(x, y) == "swap" or prompts._bare_freqs(code).get(x, 0.0) < 3.3)

    def gender(self, n: int) -> str:
        """"a" or "o", if the n-th word of out tells whether its noun is a he or a she: "la", "casa", not "dijo"."""
        w = self.nb[n]
        return "o" if w in _HE else "a" if w in _SHE else m[1] if len(w) > 3 and not verbs.infinitives(self.b[n][0]) and (m := re.search("([ao])s?$", w)) else ""

    def accented(self, k: int, n: int) -> str:
        """The n-th word of out, or the k-th of src if they differ in an accent and it's no word: "leételo"."""
        x, y = self.a[k][0], self.b[n][0]
        odd = x.lower() != y.lower() and not typed._exists(y, self.code) and (re.search("[áéíóú]" if self.code == "es" else "[^\x00-\x7f’]", x.lower()) or re.search(r"(\w)\1\1", x))
        return x if odd else y

    def joined(self, k: int, k2: int, n: int, n2: int) -> bool:
        """Words k to k2 were typed as one or apart: "aveces" -> "a veces", "j ai" -> "j'ai"."""
        x, y = "".join(self.na[k:k2]), "".join(self.nb[n:n2])
        if not x.isalpha() or not y.isalpha():
            return False
        new = self.nb[n:n2]
        if not all(typed._exists(m[0], self.code) or "'" in m[0].replace("’", "'") for m in self.b[n:n2]) or n2 - n > 1 and (
                new[-1] == new[-2][-1] or any(len(w) == 1 and w not in _VOWELS or 1 < len(w) < 5 and prompts._bare_freqs(self.code).get(w, 0.0) < 3.0 for w in new)):
            return False  # "horaa" -> "hora a", "jpart" -> "j part s", "Isco" -> "I sco"
        if k2 - k > 1 and n2 - n == 1 and y in _MERGED_TYPOS:  # never merge "a veces" -> "aveces" or "a lot" -> "alot"
            return False
        if self.code == "en" and all(m in self.wrong for m in range(k, k2)):  # "most big" -> "biggest"
            return True
        if x == y or _sounds_like(x, y, self.code):
            return True
        if self.code == "fr" and n2 - n == 1 and len(self.na[k]) > 1:  # "le eau" / "la ecole" -> "l'eau" / "l'école"
            head = y[: len(self.na[k]) - 1]
            if self.na[k] in (typed._ELIDED.get(head), *(["la"] if head == "l" else [])) and self.nb[n] == self.na[k][:-1] + x[len(self.na[k]) :]:
                return True
        if self.code == "fr" and n2 - n == 2 and y[1] == "e" and x[0] == y[0] and self.nb[n] in typed._ELIDED.values():  # "jvais" -> "je vais", "d'la" -> "de la"
            return len(x) > 1 and _sounds_like(x[1:], y[2:], "fr")
        return any(self.garbled(i) for i in range(k, k2)) and _off(x, y, self.code) <= (0.7 if len(x) < 7 else 1.1 if len(x) < 9 else 1.4)

    def added(self, i: int, j: int, j2: int) -> bool:
        """The words j to j2 of out, which nobody typed before the i-th word, are needed."""
        new, before, after = self.nb[j:j2], self.nb[j - 1 : j], self.nb[j2 : j2 + 1]
        if new == before or new == after:  # "fui a casa" -> "fui a a casa"
            return False
        if self.code == "es":
            if not set(new) <= {"a", "de", "que", "en", "el", "la", "los", "las", "me", "te", "nos"}:
                return False
            b_win = self.nb[max(0, j - 2) : j2 + 2]
            off = j - max(0, j - 2)
            a_win = b_win[:off] + b_win[off + (j2 - j) :]
            return len(typed._linked(a_win, b_win)) < len(b_win)
        if self.code == "fr":
            return len(new) == 1 and (before + new) and tuple(before + new) in typed._REFLEXIVE
        return bool(i in self.wrong or _NEEDED_EN.search(" ".join(before + ["<", *new, ">"] + after)))

    def dropped(self, i: int, i2: int, j: int) -> bool:
        """The words i to i2 of src, which out doesn't have, were one too many."""
        gone = self.na[i:i2]
        if i2 - i == 1 and gone[0] in minimal.ONCE[self.code] and [self.na[max(0, i - 2) : i + 3].count(gone[0]), self.na[max(0, i - 1) : i + 2].count(gone[0])] == [2, 2]:
            return True  # "la la casa", not "la la la"
        return i in self.wrong or self.code == "es" and gone == ["de"] and i > 0 and self.na[i - 1] in _DEQUEISMO and self.na[i2 : i2 + 1] == ["que"]


_MERGED_TYPOS = frozenset("alot noone aswell eachother thankyou aveces alomejor porfavor sinembargo deacuerdo almenos talves asique enserio osea esque".split())
_DEQUEISMO = frozenset("pienso piensas piensa pensamos piensan creo crees cree creemos creen digo dices dice dicen dije dijo opino opinas opina resulta parece supongo supone imagino imagina".split())


def _groups(c: _Change, i: int, i2: int, j: int, j2: int) -> list[tuple[int, int, int, int]]:
    """Which words of src[i:i2] may be which of out[j:j2], as (from, to, from, to), in order: as many as can be."""
    rows, cols = i2 - i, j2 - j
    if rows * cols > 2500 or max(rows, cols) > 150:  # not a correction of it
        return []
    strict = rows != cols
    score = [[0.0] * (cols + 1) for _ in range(rows + 1)]
    pick: list[list[tuple[int, int, int, int] | None]] = [[None] * (cols + 1) for _ in range(rows + 1)]
    for k in range(rows - 1, -1, -1):
        for n in range(cols - 1, -1, -1):
            best, step = score[k + 1][n], (1, 0, 0, 0)
            if score[k][n + 1] > best:
                best, step = score[k][n + 1], (0, 1, 0, 0)
            if c.may(i + k, j + n, strict):
                s = score[k + 1][n + 1] + 2 - 0.1 * abs(k - n)
                if s > best:
                    best, step = s, (1, 1, 1, 1)
            for p, q in ((1, 2), (2, 1), (1, 3), (3, 1)):
                if k + p <= rows and n + q <= cols and c.joined(i + k, i + k + p, j + n, j + n + q):
                    s = score[k + p][n + q] + p + q
                    if s > best:
                        best, step = s, (p, q, p, q)
            score[k][n], pick[k][n] = best, step
    out, k, n = [], 0, 0
    while k < rows and n < cols and (step := pick[k][n]):
        dk, dn, mk, mn = step
        if mk:
            out.append((i + k, i + k + mk, j + n, j + n + mn))
        k, n = k + dk, n + dn
    return out


_PAIRS = [re.compile(p) for p in (r"[\"“”„«»]", r"[()]", r"[\[\]]", r"¿|\?+", r"¡|!+")]


def _whole(text: str, src: str, out: str) -> bool:
    """No quote or bracket lost its other half in text, put together from src and out."""
    of, a, b = ([len(p.findall(t)) for p in _PAIRS] for t in (text, src, out))
    if any(src.count(o) and src.count(o) == src.count(c) and text.count(o) < text.count(c) for o, c in ("¿?", "¡!")):
        return False
    return all(n == x or n == y and (x % 2 or i > 2) for i, (n, x, y) in enumerate(zip(of, a, b)))


def words(src: str, out: str, lang: str) -> str:
    """out without the words that became others, were added or left out, but for those that were mistyped."""
    c = _Change(src, out, lang)
    a, b = c.a, c.b
    made: list[tuple] = []  # each word, with where it is in src and where in out: (text, from, to, from, to)
    for op, i, i2, j, j2 in SequenceMatcher(None, c.na, c.nb, autojunk=False).get_opcodes():
        if op == "equal":
            made += [(c.accented(k, n), k, k + 1, n, n + 1) for k, n in zip(range(i, i2), range(j, j2))]
        elif op == "insert":
            made += [(b[n][0], None, None, n, n + 1) for n in range(j, j2)] if c.added(i, j, j2) else []
        elif op == "delete":
            made += [] if c.dropped(i, i2, j) else [(a[k][0], k, k + 1, None, None) for k in range(i, i2)]
        else:
            at, to = i, j
            for k, k2, n, n2 in [*_groups(c, i, i2, j, j2), (i2, i2, j2, j2)]:
                if at < k and not c.dropped(at, k, to):
                    made += [(a[m][0], m, m + 1, None, None) for m in range(at, k)]
                if to < n and c.added(at, to, n):
                    made += [(b[m][0], None, None, m, m + 1) for m in range(to, n)]
                made += [(out[b[n].start() : b[n2 - 1].end()], k, k2, n, n2)] if k < k2 else []
                at, to = k2, n2
    if not made:
        return out

    def between(p: tuple | None, q: tuple | None, as_typed: bool) -> str:
        """What stands between two words: the marks of out, which may be corrections, if they stand together there."""
        k, k2, n, n2 = p[2] if p else 0, q[1] if q else len(a), p[4] if p else 0, q[3] if q else len(b)
        was = src[a[k - 1].end() if k else 0 : a[k2].start() if k2 < len(a) else len(src)] if k is not None and k == k2 else None
        new = out[b[n - 1].end() if n else 0 : b[n2].start() if n2 < len(b) else len(out)] if n is not None and n == n2 else None
        if was is not None and (new is None or as_typed):
            return was
        return new if new is not None else " " if p and q else ""

    def write(as_typed: bool) -> str:
        return "".join(between(p, q, as_typed) + (q[0] if q else "") for p, q in zip([None, *made], [*made, None]))

    text = write(False)
    return text if _whole(text, src, out) else write(True)


def as_typed(src: str, out: str, lang: str | None, loose: bool = False, raw: str | None = None) -> str:
    """out, the model's correction of src, without the changes that aren't Light's to make. loose if Humanize is on,
    which may reword what doesn't read as if a person typed it."""
    if lang in prompts._CODES and not loose:
        for _ in range(2):  # a word may only have changed for another that goes back: "tu no sabes" -> "que tú no sepas"
            out = words(src, out, lang)
    return capitals(src if raw is None else raw, out)
