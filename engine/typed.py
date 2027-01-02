"""Words that were typed right stay the words they are.

The model now and then turns a word into one that doesn't exist ("perceuse" -> "percerce") or, in
Spanish and French, into another word altogether ("cuñado" -> "tío", "ordi" -> "cœur"), and reads
texting shorthand as something else ("pk tu viens pas" -> "Pas, tu viens pas"). Those go back to
what was typed. A word that is only a letter or two off stays corrected: "ves" may mean "vez"."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import accents
import others
import prompts
import verbs
from shorthand import KNOWN, MEANS, SURE

_WORD = re.compile(r"[^\W\d_]+(?:['’](?=[^\W\d_]))?")
_WHOLE = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")  # English "don't" is one word, French "j'ai" two
_NO_TYPO = {"ouf", "resto", "appart", "apero", "frigo", "ordi", "dodo"}  # "resto" isn't "reste"
_ASKS = {"pk", "pq", "pkoi", "xq"}  # left out, the question turns into a statement
_UNITS = {"h": "heures?|hours?|horas?|hrs?", "min": "minutes?|minutos?|mins?"}
_LAUGHS = re.compile(r"\b(?:(?:ja|ha|je|he|ji|hi){2,}[jh]?|a(?:ja|ha){2,})\b", re.I)
_STARTS = set("ok okay so yo well hey anyway anyways oye bueno pues vale oiga mira bah ben bon alors bref donc du coup eh".split())  # "ok so i tried"
_CASUAL = {"boulot", "truc", "trucs", "mec", "mecs", "meuf", "gosse", "gosses", "fric", "bosser", "bosse", "bagnole", "bouffe", "ouais",
           "curro", "chavo", "chava", "chavos", "lana", "chela", "chelas", "sale", "nomas", "ahorita", "neta"}  # Polished may put these another way
_IRREGULAR_FR = [re.compile(rf"(?:{forms})$") for forms in (
    r"suis|es|est|sommes|etes|sont|et(?:e|ai\w+|ant|ions|iez|re)|ser\w+|soi\w+|soy\w+|fu\w+", r"ai|as|a|ont|av\w+|aur\w+|eu\w*|ai[et]\w*|ay\w+",
    r"vai?s?|vont|all\w+|ir\w+|aill\w+", r"fai\w+|font|fer\w+|fass\w+", r"p(?:eu|ou|u)\w+", r"v(?:eu|ou)\w+", r"d(?:oi|ev|u)\w*",
    r"s(?:ai|av|ach|au|u)\w*", r"v(?:ien|en|in)\w*", r"v(?:oi|oy|u|er)\w*", r"pr(?:en|i)\w*", r"di\w*", r"m(?:et|i)\w*", r"t(?:ien|en)\w*",
)]


def _exists(w: str, code: str) -> bool:
    """w is a word just as it's written, accents included."""
    w = w.lower().replace("’", "'").rstrip("'")
    if len(w) == 1:  # "O est-ce que" for "où"
        return w in {"es": "aeouy", "fr": "aàycdjlmnst", "en": "aiu"}[code]
    return (len(w) < 3 or prompts._freqs(code).get(w, 0.0) >= 2.0 or w in prompts._rare(code) or w in prompts._SLANG or w in MEANS[code]
            or w in accents.spelled(code).get(prompts._norm(w), ()) or "'" in w and all(_exists(part, code) for part in w.split("'")))


def _known(w: str, code: str) -> bool:
    """The same for a typed word, which may lack its accents or be a rare form of a verb."""
    return _exists(w, code) or prompts._norm(w) in prompts._unaccented(code) or code == "es" and bool(verbs.infinitives(w))


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


_SUBJECT = {"je", "j", "tu", "t", "il", "elle", "on", "ils", "elles"}
_WHOM = {"moi", "toi", "lui", "nous"}
_BETWEEN = {"me", "te", "se", "le", "la", "les", "nous", "vous", "lui", "leur", "y", "en", "ne", "m", "t", "s", "l", "n"}
_AUX = r"(?:n['’]|ne )?(?:ai|as|a|ont|avons|avez|est|es|suis|sont|sommes|[êe]tes)"
_ADVERBS = r"(?:(?:pas|plus|jamais|rien|d[ée]j[àa]|encore|bien|trop|tous|toutes|tout) )*"
_WHO_DID = re.compile(rf"(?<![\w'’])((?:on|ils?|elles?|nous|vous|tu|[jt]['’]) ?)(ai|as|a|ont|avons|avez) {_ADVERBS}(\w+(?:ée?s?|i|is|it|u))\b", re.I)
_WHO = re.compile(rf"(?<![\w'’])((?:on|ils?|elles?|nous|vous|tu|je|[jt]['’]) ?)({_AUX}) {_ADVERBS}(\w+(?:ée?s?|i|is|it|u))\b", re.I)
_BE_TOO = re.compile(r"(?:arriv|tomb|rest|rentr|mont|pass|retourn|all|entr|sort|part|ven|reven|deven|descend|n|mor)")  # "elle est arrivée"


def _misfit(before: list[str], typed: str, new: str) -> bool:
    """True if new doesn't fit its subject, where typed does: "que je rende" -> "que je rendes",
    "tu me rapportes" -> "tu me rapports"."""
    who = next((w for i, w in enumerate(reversed(before)) if w not in _BETWEEN or w == "t" and i + 1 == len(before)), "")
    x, y = typed.lower(), new.lower()
    if who not in _SUBJECT or x == y or len(x) < 4:
        return False
    if accents.is_participle(y) and not accents.is_participle(x):  # "tu rapportés"
        return bool(re.search(r"(?:e|es|ent)$", x))
    if who in ("tu", "t"):
        return x.endswith("es") and not y.endswith(("es", "ais", "as")) and x[:-2] == y.rstrip("s")
    return y == x + "s" and x.endswith("e")


def who_as_typed(src: str, out: str, lang: str | None) -> str:
    """French out, with whoever did it as in src: "on a raté" -> "J'ai raté", "elle a accouché" ->
    "elle est accouchée"."""
    if lang != "French":
        return out
    did = {}
    for m in _WHO_DID.finditer(src):
        did.setdefault(prompts._norm(m[3]).rstrip("es"), m)

    def put(m: re.Match) -> str:
        t = did.get(prompts._norm(m[3]).rstrip("es"))
        if not t:
            return m[0]
        a, b = (prompts._norm(x).strip(" '’") for x in (t[1], m[1]))
        if t[2].lower() not in {"t": ("as",), "nous": ("avons",), "vous": ("avez",)}.get(a, (t[2].lower(),)):  # "je t'ai", "il vous a"
            return m[0]
        be = not re.search(r"a[is]?$|ont$|avons$|avez$", m[2], re.I)
        same = b in {"on": ("on", "nous"), "nous": ("on", "nous"), "tu": ("tu", "t", "vous"), "t": ("tu", "t", "vous"), "j": ("j", "je")}.get(a, (a,))
        if same and (not be or _BE_TOO.match(prompts._norm(m[3]))) or prompts._norm(src).count(prompts._norm(m[1]).strip()) and not same:
            return m[0]
        if re.match(r"n", m[2], re.I):
            return m[0]
        who = t[1][:1].upper() + t[1][1:] if m[1][0].isupper() else t[1].lower()
        rest = out[m.end(2) : m.end()]
        return who + t[2].lower() + (rest[: -len(m[3])] + t[3].lower() if be else rest)

    return _WHO.sub(put, out)


_OPENING = re.compile(r"^(aujourd'hui|hoy|today|bonjour|salut|hola|hello|hi|hey|honestly|honnêtement)[,.!] *(?=\w)", re.I)
_YES = re.compile(r"^(?:oui|s[ií]|yes)[,.!] *(?=\w)", re.I)


def _no_answer(src: str, out: str) -> str:
    """out without a start nobody typed. The model at times answers a message: "Yes, ..."."""
    if re.match(r"a ver\b", src, re.I):  # "a ver si vienes" -> "Para ver si vienes"
        out = re.sub(r"^(?:para|voy a|vamos a) ver\b", lambda m: "A ver" if m[0][0].isupper() else "a ver", out, flags=re.I)
    if not re.search(r"\d ?[ap]\.?m\b", src, re.I):  # "pushed to 3" -> "pushed to 3 PM"
        out = re.sub(r"(\d) ?(?:[AP]M|[ap]\.?m\.?)(?!\w)", r"\1", out)
    if re.search(r"\bv(?:oy|as?|amos|an) tarde\b", src, re.I):
        out = re.sub(r"\b(v(?:oy|as?|amos|an)) a tarde\b", r"\1 tarde", out, flags=re.I)
    if (m := _OPENING.match(out)) and not any(re.match(prompts._UNASKED.get(prompts._norm(m[1]), prompts._norm(m[1])[:2]), w) for w in re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", prompts._norm(src))):
        out = out[m.end()].upper() + out[m.end() + 1 :]  # "Aujourd'hui, on mange quoi ce soir ?"
    if not re.search(r"\beso\b", src, re.I) and len(re.findall(r"\blo\b", src, re.I)) <= len(re.findall(r"\blo\b", out, re.I)):  # "luego me dices" -> "luego me dices eso"
        out = re.sub(r"(?<=\w) eso(?=\s*(?:$|[.,;!?]))", "", out)
    m = _YES.match(out)
    if not m or re.search(r"\b(?:oui|ouais|s[ií]|yes|yeah|yep|yea|ya)\b", src, re.I):
        return out
    return out[m.end()].upper() + out[m.end() + 1 :]


_STOPS = set("de la el lo en un una le les los las que y a al del se es su por con para des du au aux et est ce the of to in and it is on for at".split())
_AM = re.compile(r"(?:estoy|soy|estaba|estuve|ando|sigo|siento|quede|fui|estare|sere|suis|etais)$")


def _gender(before: list[str], x: str, y: str, code: str) -> bool:
    """Who writes "estoy harta" or "désolée" is a woman, and no mistake."""
    if code == "es":
        return x[:-1] == y[:-1] and {x[-1], y[-1]} == {"a", "o"} and any(_AM.match(w) for w in before)
    return code == "fr" and x == y + "e" and x == "desolee"


_SMALL = re.compile(r"(?:cion|ito|ita|illo|illa|cito|cita|on|ette|iere|illon)$")


def _related(a: str, b: str, code: str) -> bool:
    """Forms of one word ("llegar", "llegan"), or so alike that b may be what was meant."""
    small = _SMALL.search(re.sub("e?s$", "", a) if a.endswith("ciones") else a.rstrip("s"))
    if small and len(a) - len(b) >= 2 and a.startswith(b.rstrip("s")[:-1]):  # "chaton" isn't "chat", "abuelita" not "abuela"
        return False
    if a.rstrip("s").endswith("ette") != b.rstrip("s").endswith("ette") and _distance(a, b) > 2:  # "chaussons", "chaussettes"
        return False
    if code == "es" and verbs.infinitives(a) & verbs.infinitives(b):
        return True
    if code == "fr" and any(f.match(a) and f.match(b) for f in _IRREGULAR_FR) or code == "en" and prompts.irregular(a, b):
        return True
    same = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    if same >= 3 and same >= 0.5 * max(len(a), len(b)):  # "travail", "travaille"
        return True
    far = _distance(a, b)
    return far < 2 or far == 2 and (len(a) < 6 or sorted(a) == sorted(b) or same == len(a) - 1)


def _no_slip(a: str, b: str, code: str) -> bool:
    """One letter apart, but no finger or ear takes the one for the other: "harta" isn't "carta", nor "house" "mouse"."""
    off = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    return (len(a) == len(b) >= 4 and len(off) == 1 and off[0] < len(a) - 2 and not prompts._mistyped(a[off[0]], b[off[0]])
            and min(prompts._bare_freqs(code).get(w, 0.0) for w in (a, b)) >= 3.3 and not (code == "es" and verbs.infinitives(a) & verbs.infinitives(b)))


# A small word of another language is meant, and never translated.
_SAYS = {code: {w: says.split() for w, says in (pair.split("=") for pair in pairs.split("|"))} for code, pairs in {
    "en": "y=and|e=and|pero=but|con=with|para=for to|et=and|mais=but|avec=with|pour=for to",
    "es": "and=y e|the=el la los las|but=pero|with=con|my=mi mis|your=tu tus su|of=de|for=para por|is=es esta",
    "fr": "and=et|the=le la les l|but=mais|with=avec|my=mon ma mes|your=ton ta tes votre|of=de du|for=pour|is=est",
}.items()}
# Small words that grammar adds, drops and swaps: "he no like" -> "he doesn't like", "did a mistake" -> "made".
_GRAMMAR = {code: frozenset(words.split()) for code, words in {
    "en": """a an the is are am was were be been being to do does did done have has had make made no not dont doesnt didnt isnt arent wasnt werent
        of in on at for from about with that it its would will any makes""",
    "es": "a al de del en el",
    "fr": """a au aux de du des le la les est es suis sommes etes sont ai as ont avons avez
        sois soit soyons soyez soient aie aies ait ayons ayez aient""",
}.items()}
_MISSING = frozenset("a an the is are am was were to do does did have has not dont doesnt didnt for".split())  # those that people leave out in English
_TWO = {"al": ["a", "el"], "del": ["de", "el"], "au": ["a", "le"], "aux": ["a", "les"], "du": ["de", "le"]}
_SAME_EN = {"im": "i", "hes": "he", "shes": "she", "youre": "you", "theyre": "they", "me": "i", "him": "he", "us": "we", "them": "they", "2": "to", "4": "for", "u": "you", "r": "are", "ur": "your"}  # "i want that he stops" -> "I want him to stop"


def _cut(x: str, y: str, code: str) -> bool:
    """y is what's left of the more common x: "cenas" -> "cen", not "buenos" -> "buen", nor "didn't stopped" -> "didn't stop"."""
    freq = prompts._bare_freqs(code)
    if code == "es" and verbs.infinitives(x) & verbs.infinitives(y):  # "perdido" -> "perdí": see verbs.py
        return False
    return (x.startswith(y) and (len(x) - len(y) > 1 or code == "es" and bool(verbs.infinitives(x)) and not verbs.infinitives(y)) and freq.get(y, 0.0) < freq.get(x, 0.0)
            and not (code == "en" and (re.fullmatch(f"{y[-1:]}?(?:ed|ing|es)", x[len(y) :]) or prompts.irregular(x, y))))


_ELIDED = {"l": "le", "d": "de", "j": "je", "c": "ce", "n": "ne", "m": "me", "t": "te", "s": "se", "qu": "que"}
_SUBJECTS = set("je tu il elle on nous vous ils elles ce ca".split())
_BE_OR_HAVE = re.compile(r"'(?:m|s|re|ve|d)\b|\b(?:am|is|are|was|were|be|have|has|had|got)\b", re.I)
# What only other words put right: "a so nice day" -> "such a nice day", "i very like it" -> "I really like it".
_NO_ENGLISH = re.compile(rf"""\ba\ so\ (?!called\b|and\b)[a-z]+\ [a-z]+ | \bmore\ (?:{prompts.COMPARATIVES})\b
    | \bthe\ most\ (?:bad|big|small|tall|old|young|easy|cheap|fast|nice|happy|hot|cold)\b | \b(?:is|are|am|was|were)\ more\ (?:tall|big|small|old|young|cheap|fast|bad|good)\ (?:than|then)\b
    | \bi\ wish\ (?:i|you|he|she|it|we|they)\ (?:can|am|is|are|have|has|will)\b | \bi\ very\ (?:like|love|want|miss|enjoy)\b | \bi\ have\ (?:hungry|thirsty|sleepy|scared|right|cold|hot)(?=\W*$|\ (?:and|but|so|now)\b) | ^(?:this|that)\ are\b | ^th[eo]se\ is\b""", re.X | re.I)


def mistaken(src: str, code: str) -> bool:
    """Whether nobody would write src, so that other words in its place are a correction."""
    return code == "en" and bool(_NO_ENGLISH.search(src))


def _apart(t: str, other: str) -> list[str]:
    """The words of t, "l'ecole" as "le", "ecole" if other has "ecole" on its own, and as "lecole" if it doesn't.
    "j'crois" is meant that way."""
    words, theirs = (re.findall(r"[\w']+", x) for x in (t, other))
    out: list[str] = []
    for w in words:
        first, _, rest = w.partition("'")
        if first in _ELIDED and "'" in w and w not in theirs and (not rest or rest in theirs and rest[0] in "aeiouyh"):
            out += [_ELIDED[first], rest]
        else:
            out += _TWO.get(w, [w.replace("'", "")])
    return [w for w in out if w]


_WHERE = {"a": {"ir", "venir", "llegar", "volver", "regresar", "subir", "bajar", "entrar"}, "en": {"estar", "vivir", "quedar", "trabajar", "entrar"}}
_WHOSE = {"mi", "tu", "su", "mis", "tus", "sus"}


def _linked(a: list[str], b: list[str]) -> list[str]:
    """b without the small words that Spanish needs and a doesn't have: "voy dormir" -> "Voy a dormir", "veo mi
    madre" -> "Veo a mi madre", "voy playa" -> "Voy a la playa", "agua esta fria" -> "El agua está fría"."""
    left = list(b)
    for op, i, i2, j, j2 in reversed(SequenceMatcher(None, a, b, autojunk=False).get_opcodes()):
        if op == "insert":
            before, new, after = b[j - 1] if j else "", b[j:j2], b[j2] if j2 < len(b) else ""
            the = {"el", "la", "los", "las"}
            if not j and len(new) == 1 and new[0] in the or before and before != "vaya" and new[0] in _WHERE and verbs.infinitives(before) & _WHERE[new[0]] and set(new[1:]) <= the and len(new) < 3 and after not in _WHOSE | the or (
                    new == ["de"] and before in ("antes", "despues", "cerca", "lejos", "encima", "debajo", "delante", "detras")) or (
                    j > 1 and b[j - 2] == "a" and (before, *new) in (("mi", "me"), ("ti", "te"), ("nosotros", "nos"))):
                del left[j:j2]
                continue
        if op == "replace" and a[i] == "yo" and i2 - i == 2 and j2 - j == 1 and _related(a[i + 1], b[j], "es"):  # "yo come" -> "comí"
            left.insert(j, "yo")
        if op not in ("insert", "replace") or not i or b[j] not in ("a", "de", "que"):
            continue
        follows = b[j + 1] if j + 1 < len(b) else ""
        verb = re.search(r"[aei]r(?:[mts]e|nos|l[aeo]s?)?$", follows) and (verbs.infinitives(b[j - 1]) or verbs._attached(b[j - 1]))
        whom = b[j] == "a" and b[j - 1].endswith("o") and verbs.infinitives(b[j - 1]) and follows in _WHOSE
        if op == "insert" and j2 - j == 1 and (verb or whom) or op == "replace" and i2 - i == 1 and j2 - j == 2 and verb and _related(a[i], follows, "es"):
            del left[j]
        elif op == "replace" and i2 - i == j2 - j == 1 and verb and a[i] in ("a", "de", "que") and (b[j] != "que" or "tener" in verb):  # "tengo a ir" -> "Tengo que ir"
            left[j] = a[i]
    return left


_REFLEXIVE = {("je", "me"), ("tu", "te"), *((who, "se") for who in ("il", "elle", "on", "ils", "elles"))}


def _linked_fr(a: list[str], b: list[str]) -> list[str]:
    """The same for French: "je leve a 7h" -> "Je me lève à 7h", "j'ai pas un chien" -> "J'ai pas de chien",
    "j'habite en paris" -> "J'habite à Paris"."""
    left = list(b)
    for op, i, i2, j, j2 in reversed(SequenceMatcher(None, a, b, autojunk=False).get_opcodes()):
        if op == "insert" and j2 - j == 1 and j and (b[j - 1], b[j]) in _REFLEXIVE:
            del left[j]
        elif op == "replace" and i2 - i == j2 - j == 1 and (
                b[j] == "de" and a[i] in ("un", "une", "des", "du") and {"pas", "plus", "jamais"} & set(a[max(0, i - 2) : i]) or (a[i], b[j]) == ("en", "a")):
            left[j] = a[i]
    return left


def reworded(src: str, out: str, code: str) -> int:
    """How many words out has added, dropped or changed for others, not only for other forms of the same.
    Grammar's small words count less: a second try without them is one without the correction. English may
    lose them and gain those that people leave out. Spanish and French may swap them ("pense de toi" ->
    "pense à toi"), not add or drop any: "tengo dentista" -> "Tengo el dentista"."""
    src, out = (prompts._norm(t.replace("’", "'")) for t in (src, out))
    small = _GRAMMAR[code]
    if code == "en":
        a, b = ([_SAME_EN.get(w, w) for x in re.findall(r"[\w']+", t) if (w := re.sub(r"'(?:m|s|re|ve|ll|d)$", "", x).replace("'", ""))] for t in (src, out))
        if "have" in a and not _BE_OR_HAVE.search(out):  # "i have none" -> "None"
            small = small - {"have"}
    elif code == "fr":
        a, b = _apart(src, out), _apart(out, src)
        b = _linked_fr(a, b)
    else:
        a, b = ([x for w in re.findall(r"\w+", t) for x in _TWO.get(w, [w])] for t in (src, out))
        b = _linked(a, b)
    new = 0
    for op, i, i2, j, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "insert" and code == "en":
            new += sum(w in small - _MISSING and b.count(w) > a.count(w) for w in b[j:j2])
        elif op == "replace" and i2 - i == j2 - j:  # "form" -> "from", "la problema" -> "el problema"
            a[i:i2] = [y if len(x) > 3 and y in small and _related(x, y, code) or code == "es" and {x, y} in ({"la", "el"}, {"las", "los"}) else x for x, y in zip(a[i:i2], b[j:j2])]
    if code != "en":
        new += abs(sum(w in small for w in a) - sum(w in small for w in b))
    a, b = ([w for w in t if w not in small] for t in (a, b))
    if "".join(a) == "".join(b):
        return new
    if len(a) != len(b):
        return new + sum(max(i2 - i, j2 - j) for op, i, i2, j, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal")
    after = {m[0].replace("'", ""): m[2] for t in (src, out) for m in re.finditer(r"\b([a-z])'(\w+)", t)} if code == "fr" else {}
    return new + sum(_other_word(after[x], after[y], code) if x in after and y in after and x[0] == y[0] else _other_word(x, y, code) for x, y in zip(a, b))  # "j'aurais" -> "j'avais"


def _other_word(x: str, y: str, code: str) -> bool:
    if x == y:
        return False
    if max(len(x), len(y)) > 3:
        return _cut(x, y, code) or not _related(x, y, code)
    if {x, y} == {"la", "lo"} or code == "fr" and {x, y} <= _SUBJECTS and x.rstrip("s") != y.rstrip("s"):  # "me la regalaron", "ce est moi" -> "Je suis moi"
        return True
    return code != "en" and not set(x) & set(y)


def _same_place(a: str, b: str) -> bool:
    """Both say where: "ahí" is no typo for "aquí"."""
    return {a, b} <= {"ahi", "aqui", "alli", "alla", "aca"}


def _written_out(short: str, new: str, code: str) -> bool:
    """True if new, or its start, is what the shorthand stands for."""
    meant, new = (re.sub(r"[^a-z]", "", prompts._norm(t)) for t in (MEANS[code][short], new))
    return bool(meant) and new[:4] == meant[:4]


def _elided(src: str, out: str) -> str:
    """"m'embrasser" and "me l'offrir" where the model has "me embrasser" and "me offrir"."""
    def put(m: re.Match) -> str:
        typed = re.search(rf"\b(qu|[a-z])['’]{re.escape(m[3])}\b", src, re.I)
        return m[0] if not typed else f"{m[1]}'{m[3]}" if typed[1].lower() == m[1].lower() else f"{m[1]}{m[2]} {typed[0].lower()}"

    return re.sub(r"\b(qu|[mtsdjnl])([ea]) ([aeiouyhàâéèêîôûœ]\w+)", put, out, flags=re.I)


# British words as Americans write them: the model turned "colour" and "organise" into theirs.
_BRITISH = [(re.compile(a), b) for a, b in (
    (r"^practis", "practic"), (r"(?<=[a-z]{3})is(?=(?:e[drs]?|ing|ations?|able)$)", "iz"), (r"(?<=[a-z]{2})ys(?=(?:e[drs]?|ing)$)", "yz"), (r"(?<=[a-z]{2})our", "or"), (r"(?<=[a-z][bt])re(s?)$", r"er\1"),
    (r"([aeiou][^aeiou]+[aeiou])ll(?=(?:ed|ing|ers?)$)", r"\1l"), (r"ogue(?=s?$)", "og"), (r"^(def|off|lic|pret)ence(?=s?$)", r"\1ense"), (r"^grey", "gray"), (r"^tyre", "tire"))]
_US_ONLY = dict(pair.split() for pair in (
    "mum mom|mums moms|whilst while|cheque check|cheques checks|kerb curb|draught draft|arse ass|plough plow|mould mold|mouldy moldy|tyre tire|tyres tires").split("|"))
_US = {**_US_ONLY, **dict(pair.split() for pair in (
    "programme program|programmes programs|jewellery jewelry|learnt learned|burnt burned|dreamt dreamed|spelt spelled|spoilt spoiled|leapt leaped|cosy cozy|pyjamas pajamas"
    "|maths math|moustache mustache|sceptical skeptical|aluminium aluminum|ageing aging|enrol enroll|enrolment enrollment|fulfil fulfill"
    "|instalment installment|instalments installments|judgement judgment|skilful skillful|towards toward|manoeuvre maneuver|manoeuvres maneuvers|manoeuvred maneuvered|manoeuvring maneuvering"
    "|meagre meager|ochre ocher|paediatrician pediatrician").split("|"))}
_NOT_UK_US = frozenset("amor amour chambre devises devizes entre flor flory flour floury hog hogue lettres liber libre noter notre osborne osbourne refiled refiling refilled refilling rog rogue scored scoring scoured scouring sober sobre timber timbre timbres".split())
_EN_WORD = re.compile(r"[^\W\d_]+")


def _american(w: str) -> str:
    w = _US.get(w, w)
    for british, theirs in _BRITISH:
        w = british.sub(theirs, w)
    return w


def spelling_as_typed(src: str, out: str, lang: str | None) -> str:
    """out with the words that are spelled one way in Britain and another in America as they were typed."""
    if lang != "English":
        return out
    a, b = list(_EN_WORD.finditer(src)), list(_EN_WORD.finditer(out))
    x, y = ([_american(m[0].lower()) for m in ms] for ms in (a, b))
    for i, j, n in reversed(SequenceMatcher(None, x, y, autojunk=False).get_matching_blocks()):
        for k in reversed(range(n)):
            was, now = a[i + k][0].lower(), b[j + k]
            now_low = now[0].lower()
            if was != now_low and was not in _NOT_UK_US and now_low not in _NOT_UK_US and now_low not in _US_ONLY and _exists(was, "en"):  # "waitre" is a slip, "keep mom" -> "keep mum"
                out = out[: now.start()] + (was.upper() if len(was) > 1 and now[0].isupper() else was[0].upper() + was[1:] if now[0][0].isupper() else was) + out[now.end() :]
    return out


_AN_RN = re.compile(r"\ban ([fhlmnrsx][bcdfghj-np-tv-xz]{1,3})\b", re.I)  # said letter by letter: "an rn", "an mri", "an NFL game"
_A_RN = re.compile(r"\b(a) ([fhlmnrsx][bcdfghj-np-tv-xz]{1,3})\b", re.I)


def as_typed(src: str, out: str, lang: str | None, grammar: int, humanize: int, hints: list | tuple = ()) -> str:
    """out, with the words the model swapped for others back as they were in src. grammar and
    humanize are the sliders' steps; hints are src's likely typos."""
    code = prompts._CODES.get(lang or "", "")
    if not code:
        return out
    out = who_as_typed(src, _no_answer(src, out), lang)
    if code == "en":  # "an rn" -> "a RN"
        said = {m[1].lower() for m in _AN_RN.finditer(src)}
        out = _A_RN.sub(lambda m: m[1] + "n " + m[2] if m[2].lower() in said else m[0], out)
    if code != "en" and re.search(r"\w i \w", src):  # Catalan's "and", not English "I": "xavi i laia"
        out = re.sub(r"(?<=\w )I(?= \w)", "i", out)
    word = _WHOLE if code == "en" else _WORD
    a, b = list(word.finditer(src)), list(word.finditer(out))
    na, nb = ([prompts._norm(m[0]).rstrip("'’") for m in ms] for ms in (a, b))
    means = MEANS[code]
    fixes = {typo.lower(): meant for typo, meant in hints}
    back: list[tuple[int, int, str]] = []

    def put(i: int, i2: int, j: int, j2: int, hinted: bool = True) -> None:
        end = b[j2 - 1].end() if j2 > j else b[j].start()
        typed = src[a[i].start() : a[i2 - 1].end()]
        if hinted:
            typed = _WHOLE.sub(lambda m: fixes.get(m[0].lower(), [m[0]])[0], typed)
        if grammar >= 3:  # Polished and Formal write shorthand out
            asks = code == "es" and i == 0  # "xq no vienes": why, not because
            typed = _WHOLE.sub(lambda m: "por qué" if asks and m[0].lower() in _ASKS else m[0].lower() in SURE[code] and means[m[0].lower()] or m[0], typed)
        start = j == 0 or re.search(r"[.!?…]\s*$", out[: b[j].start()])
        if start and out[b[j].start()].isupper():
            typed = typed[0].upper() + typed[1:]
            if j2 == j:
                back.append((b[j].start(), b[j].start() + 1, out[b[j].start()].lower()))
        if typed[-1] in "'’" and out[end : end + 1] == " ":
            end += 1
        back.append((b[j].start(), end, typed + " " * (j2 == j and typed[-1] not in "'’")))

    reword = code != "en" and grammar <= 3 and humanize < 2
    orders = code == "fr" and bool(na) and re.fullmatch(prompts._ORDERS, na[0]) and not na[1:2] == ["vous"]

    def told(i: int, i2: int, j: int, j2: int) -> bool:
        """What someone is told to do became something else: "envoie ton" -> "Envie-toi ton", "regarde" -> "regardez",
        "passe me voir" -> "Passe-moi de voir"."""
        xs, ys = na[i:i2], nb[j:j2]
        if orders and i <= 3 and {"toi", "moi", "vous"} & set(ys) - set(na[:5]) or orders and not i2 and ys[0] in _SUBJECT:  # "J'attends-moi"
            return True
        if xs and i and re.fullmatch(prompts._ORDERS, na[i - 1]) and xs[0] in _WHOM and ys[0] != xs[0] and "-" in src[a[i - 1].end() : a[i].start()]:  # "dis-moi" -> "dis-lui"
            return True
        return any(re.fullmatch(prompts._ORDERS, x) and "vous" not in na and (
            not i and orders and ys[0] not in ("par", "soit") or {"envie", "envies", "faites", "dites"} & set(ys) or any(y.endswith("ez") and x[:2] == y[:2] for y in ys)) for x in xs)

    def swapped(x: str, y: str, typed: str) -> bool:
        """x, a real word, became another."""
        if typed.lower() in prompts._SLANG or grammar == 3 and (x in _CASUAL or y.startswith(x)):
            return False
        return (len(x) >= 4 or len(x) == 3 and typed.lower() != x) and (_same_place(x, y) or not _related(x, y, code))

    at = others.borrowed(src, code) if grammar < 4 else set()
    foreign = {n for n, m in enumerate(a) if m.start() in at and not (code == "en" and any(f & prompts.regular(na[n]) for f in prompts.IRREGULAR_EN))}  # "goed" is Dutch too
    small = others.SMALL[code] - {"is", "my"} | {"a"}
    for op, i, i2, j, j2 in SequenceMatcher(None, na, nb, autojunk=False).get_opcodes():
        xs, ys = na[i:i2], nb[j:j2]
        near = foreign & {i - 1, *range(i, i2), i2}
        if op == "replace" and i2 - i <= 3 and near and xs != ["a"] and all(n in foreign or na[n] in small for n in range(i, i2)):
            put(i, i2, j, j2, False)  # "a la playa" -> "to the beach"
        elif op == "delete" and not i and j < len(b) and grammar < 3 and set(xs) <= _STARTS and len(xs) <= 3:
            put(0, i2, 0, 0, False)
        elif op == "delete" and i2 == i + 1 and grammar < 3 and xs[0] in prompts._SLANG and len(xs[0]) > 2:  # "tons q hacemos wey"
            if j < len(b):
                put(i, i2, j, j)
            elif b:
                back.append((b[-1].end(), b[-1].end(), " " + a[i][0]))
        elif op != "equal" and code == "fr" and j2 > j and told(i, i2, j, j2):
            if i2 > i:
                put(i, i2, j, j2, False)
            elif j:
                back.append((b[j - 1].end(), b[j2 - 1].end(), ""))
            elif j2 < len(b):  # "Envie-toi, envoie-moi la photo"
                back.append((0, b[j2].start() + 1, out[b[j2].start()].upper() if out[0].isupper() else out[b[j2].start()]))
        elif op == "equal":  # "dormi" -> "dormí"
            for m, n in zip(a[i:i2], range(j, j2)):
                if m[0].lower() == b[n][0].lower():
                    continue
                misfit = code == "fr" and _exists(m[0].rstrip("s"), code) and _misfit(nb[max(0, n - 4) : n], m[0], b[n][0])
                stem = re.sub("ée?s?$", "", m[0].lower())  # "arrête" -> "arrete"; "il aimé" may become "aime"
                bare = code != "en" and len(stem) > 2 and stem != prompts._norm(stem) and b[n][0].lower() == prompts._norm(m[0])
                if misfit or bare or _exists(m[0], code) and not _exists(b[n][0], code):
                    put(i + n - j, i + n - j + 1, n, n + 1, not misfit)
        elif op == "delete":
            if j < len(b) and (xs[-1] in _ASKS and not i or code == "fr" and (
                    xs in (["m"], ["t"]) or xs == ["c"] and nb[j] in ("est", "etait"))):  # "m'a passé" -> "a passé"
                put(i, i2, j, j)
        elif op == "insert":  # "pour le retard, j'ai raté" -> "pour le retard que j'ai raté"
            if code == "fr" and ys in (["que"], ["qu"]) and 0 < i < len(a) and "," in src[a[i - 1].end() : a[i].start()]:
                back.append((b[j - 1].end(), b[j2].start(), ", "))
        elif "".join(xs) == "".join(ys):  # "m'a prescrit" -> "ma prescrit"
            if len(xs) > len(ys) and re.search("['’]", src[a[i].start() : a[i2 - 1].end()]):
                put(i, i2, j, j2)
        elif any(x in means for x in xs):
            short = next(x for x in xs if x in means)
            while i2 - i > 1 and j2 - j > 1 and xs[i2 - i - 1] != short and (
                    ys[j2 - j - 1] in map(prompts._norm, fixes.get(xs[i2 - i - 1], ())) or SequenceMatcher(None, xs[i2 - i - 1], ys[j2 - j - 1]).ratio() >= 0.5
                    or xs[i2 - i - 1] in ("u", "ur") and ys[j2 - j - 1].startswith("you")):
                i2, j2 = i2 - 1, j2 - 1  # the words after it came out fine
            ys = nb[j:j2]
            if i2 - i <= 3 and not _written_out(short, "".join(ys[xs.index(short) :]), code) and not _written_out(short, "".join(ys), code):
                put(i, i2, j, j2)
        elif len(xs) == len(ys):
            for n, (x, y) in enumerate(zip(xs, ys)):
                typed, new = a[i + n][0], b[j + n][0]
                if code == "fr" and (typed[-1] in "'’" and y in (x + "e", x + "a") and re.match(r" [aeiouyhàâéèêô]", out[b[j + n].end() :])  # "te arrange"
                                     or _misfit(nb[max(0, j + n - 4) : j + n], typed, new)):
                    put(i + n, i + n + 1, j + n, j + n + 1, False)
                    continue
                if (code, x, y) == ("fr", "on", "en") and (after := nb[j + n + 1 : j + n + 2]) and not after[0].endswith("ant") and na[i + n - 1 : i + n] not in (
                        ["m"], ["t"], ["il"], ["tu"], ["elle"]):  # "En part dans 2 semaines"; not "on rentrant", "je m'on fous"
                    put(i + n, i + n + 1, j + n, j + n + 1)
                    continue
                if len(x) > 2 and x not in _STOPS | _GRAMMAR[code] - {"that"} and y in _STOPS and not _related(x, y, code) and _known(typed, code) and not mistaken(src, code):  # "en la ofi" -> "en la de", not "are" -> "is"
                    put(i + n, i + n + 1, j + n, j + n + 1)
                    continue
                if _gender(nb[max(0, j + n - 3) : j + n], x, y, code):  # "estoy harta" -> "harto"
                    put(i + n, i + n + 1, j + n, j + n + 1, False)
                    continue
                if y in _SAYS[code].get(x, ()):  # "pan de muerto and flores" -> "y flores"
                    put(i + n, i + n + 1, j + n, j + n + 1)
                    continue
                follows = na[i + n + 1 : i + n + 2] == nb[j + n + 1 : j + n + 2] != []
                if code == "fr" and grammar < 4 and (follows and {x, y} <= {"je", "on", "tu", "nous", "vous"} or x in ("j", "t", "m") and typed[-1] in "'’" and y == "en"):
                    put(i + n, i + n + 1, j + n, j + n + 1, False)  # "on mange" -> "je mange", "t'inquiète" -> "en inquiète"
                    continue
                if not _known(typed, code) and not _exists(new, code) and (new.islower() or typed.islower() and not j + n):  # one made-up word for another
                    put(i + n, i + n + 1, j + n, j + n + 1)
                    continue
                if grammar < 3 and (full := KNOWN[code].get(x)) and y.startswith(x) and y != x + "s" and not any(prompts._norm(f) == y for f in full):  # "la profe" -> "la profesa"
                    put(i + n, i + n + 1, j + n, j + n + 1, False)
                    continue
                if not _known(typed, code) or new[-1] in "'’" and typed[-1] not in "'’":
                    continue
                if not _exists(new, code):
                    wrong = y not in na and not (new[0].isupper() and j + n and _distance(x, y) < 3)
                else:
                    wrong = reword and swapped(x, y, typed) or code == "fr" and x in _NO_TYPO and not y.startswith(x)
                if wrong or _no_slip(x, y, code) or _cut(x, y, code):
                    put(i + n, i + n + 1, j + n, j + n + 1)
        elif len(ys) == 1 and not _exists(b[j][0], code) and not (j and b[j][0][0].isupper()) and all(n in foreign or _known(a[n][0], code) for n in range(i, i2)):
            put(i, i2, j, j2)  # "os quedáis" -> "oquéis"
        elif len(xs) == 1 and len(ys) == 2 and (any(_no_slip(xs[0], y, code) for y in ys) or len(xs[0]) > 3 and _known(a[i][0], code) and not _exists(b[j + 1][0], code)):
            put(i, i2, j, j2)  # "me tiene harta" -> "me tiene carta blanca", "me tiene que harla"
        elif reword and max(map(len, xs)) >= 4 and not _related("".join(xs), "".join(ys), code) and all(
                len(x) < 3 or _known(m[0], code) and m[0].lower() not in prompts._SLANG for x, m in zip(xs, a[i:i2])) and all(
                swapped(x, y, "") or len(x) < 4 for x in xs for y in ys):
            put(i, i2, j, j2)
    for start, end, x in sorted(back, reverse=True):
        out = out[:start] + x + out[end:]
    if grammar < 3:  # "2h" -> "2 heures", "jajajaja" -> "Jajaja"
        for n, unit in re.findall(r"(?<![\w.,:])(\d+)(h|min|km|kg|k|m|cm|g)(?![\w])", src):
            out = re.sub(rf"(?<![\w.,:]){n} ?(?:{unit}|{_UNITS.get(unit, unit)})(?!\w)", n + unit, out, count=1)
        laughs = [m[0] for m in _LAUGHS.finditer(src)]
        if len(laughs) == len(_LAUGHS.findall(out)):
            out = _LAUGHS.sub(lambda m: w[0].upper() + w[1:] if (w := laughs.pop(0)) and m[0][0].isupper() else w, out)
    if orders:  # "Passe-moi" -> "Passe me voir"
        out = re.sub(r"(?<=\w)-(?=[mt]e )", " ", out)
    return _elided(src, out) if code == "fr" else out
