"""Spanish verbs keep the person and tense they were typed in.

The model likes to turn one real verb form into another: "el video que te mande" -> "que te
manda", "tu crees" -> "tú cree". Over the messages in finetune/data that was wrong nearly every
time, so the typed form goes back in, unless the words around it show it was the mistake
("los chavos quiere" -> "quieren", "voy a come" -> "comer")."""
import re
from difflib import SequenceMatcher
from functools import lru_cache

import prompts

_WORD = re.compile(r"[^\W\d_]+")
# Forms whose infinitive can't be read off their ending.
_IRREGULAR = {inf: re.compile(rf"(?:{forms})$") for inf, forms in {
    "ser": r"soy|eres|es|somos|son|era[sn]?|eramos|sea[sn]?|seamos|fui|fuiste|fue|fuimos|fueron",
    "ir": r"voy|vas?|vamos|vais|van|iba[sn]?|ibamos|ibais|vaya[sn]?|vayamos|vayais|fui|fuiste|fuisteis|fue|fuimos|fueron",
    "estar": r"est(?:oy|as?|amos|an|es?|emos|en|uv\w+)",
    "haber": r"he|has?|hemos|han|haya[sn]?|hayamos|hub\w+|habr\w+|habia\w*",
    "ver": r"veo|ves?|vemos|ven|vea[sn]?|veamos|vi|viste|vio|vimos|vieron|veia\w*",
    "dar": r"doy|das?|damos|dan|di|diste|dio|dimos|dieron|des|den|demos",
    "tener": r"t(?:eng|uv|endr)\w+", "venir": r"v(?:eng|endr)\w+|vin(?:e|iste|o|imos|ieron|iera\w*)", "poner": r"p(?:ong|us|ondr)\w+",
    "salir": r"sal(?:g|dr)\w+", "decir": r"d(?:ig|ij|ic)\w+|dir(?:e|as?|an|emos|ia\w*)", "hacer": r"h(?:ag|ic|iz)\w+|har(?:e|as?|an|emos|ia\w*)",
    "poder": r"p(?:ud|odr)\w+", "querer": r"quis\w+|querr\w+", "saber": r"se|s(?:ep|abr)\w+|sup(?:e|iste|o|imos|ieron|iera\w*)",
    "traer": r"tra(?:ig|j)\w+", "caer": r"ca(?:ig|y)\w+", "oir": r"o(?:ig|y)\w+", "jugar": r"jueg\w+",
}.items()}
_ENDING = re.compile(
    r"(?:o|as?|es?|an|en|[aei]mos|ais|eis|i|io|[ai]ste|aron|ieron|aba[sn]?|abamos|ia[sn]?|iamos"
    r"|ar|er|ir|[aei]r(?:e|as?|an|emos|ia[sn]?|iamos)|ado|ido|ando|iendo|yendo)$")
_PLURAL = re.compile(r"\b(?:los|las|mis|tus|sus|unos|unas|est[oa]s|es[oa]s|nuestr[oa]s|much[oa]s|vari[oa]s|tod[oa]s|dos|tres)\s+\w+s\b"
                     r"|\b\w+ y (?:yo|t[uú]|[eé]l|ella|mis?|tus?|sus?|el|la|los|las)\b|\b(?:ellos|ellas|ustedes)\b", re.I)
_CROWD = re.compile(r"\b(?:la gente|nadie|alguien|todo el mundo|la familia|cada un[oa]|el equipo)\b", re.I)
_PAST = re.compile(r"\b(?:ayer|anoche|anteayer|antier|(?:semana|mes|a[nñ]o|finde|lunes|martes|mi[eé]rcoles|jueves|viernes|"
                   r"s[aá]bado|domingo) pasad[oa])\b", re.I)
_PRETERITE = re.compile(r"(?:[éíó]|[ai]ste|[ai]mos|aron|ieron|jeron|fui|fue|fueron|vi|vio|dio|di|(?:tuv|estuv|pud|pus|hic|hiz|dij|quis|sup|vin)[eo])$")
_DETERMINER = {"la", "los", "las", "un", "una", "unos", "unas", "mi", "mis", "tus", "su", "sus", "este", "esta",
               "estos", "estas", "ese", "esa", "esos", "esas", "del", "al", "mucho", "mucha", "muchos", "muchas", "otro",
               "otra", "otros", "otras", "nuestro", "nuestra", "nuestros", "nuestras", "dos", "tres", "cuatro", "cinco"}
_PRONOUN = {"me", "te", "se", "le", "les", "nos", "os"}
_ATTACHED = re.compile(r"(\w{3,})(me|te|se|les?|los?|las?|nos)$")
_BETWEEN = {"no", "me", "te", "se", "le", "les", "lo", "la", "los", "las", "nos", "os", "ya", "si", "nunca", "siempre", "tambien"}
_SUBJECT = {"yo": r".*[^sn]", "tu": r".*(?:s|ste)", "el": r".*[^sn]", "ella": r".*[^sn]", "usted": r".*[^sn]", "nosotros": r".*mos",
            "nosotras": r".*mos", "ellos": r".*n|son", "ellas": r".*n|son", "ustedes": r".*n|son"}
_BEFORE_INFINITIVE = re.compile(
    r"a|de|para|pa|por|sin|al|que|hasta|qui[es]\w+|quer\w+|pued\w+|pod\w+|pud\w+|deb\w+|sab\w+|suel\w+|prefier\w+|necesit\w+|dej\w+|hac\w+")


@lru_cache(maxsize=None)
def _verbs() -> frozenset[str]:
    """Every infinitive, without accents or "ñ": "extranar", "reir"."""
    return frozenset(prompts._norm(w) for w in prompts._freqs("es") if re.search("[aeií]r$", w))


@lru_cache(maxsize=4096)
def infinitives(word: str) -> frozenset[str]:
    """What a word may be a form of: "duermes" -> {"dormir"}; empty for "casa" in all but name."""
    w = prompts._norm(word)
    known = _verbs()
    found = {inf for inf, forms in _IRREGULAR.items() if forms.match(w) or w == inf}
    if found:
        return frozenset(found)
    for i in range(max(1, len(w) - 7), len(w)):
        if not _ENDING.fullmatch(w[i:]):
            continue
        stems = {w[:i]}
        for a, b in (("qu", "c"), ("gu", "g"), ("c", "z"), ("j", "g"), ("zc", "c")):  # busque, llegue, empiece, recoja
            if w[:i].endswith(a):
                stems.add(w[: i - len(a)] + b)
        for a, b in (("ie", "e"), ("ue", "o"), ("i", "e"), ("u", "o")):  # pienso, duermo, pido, durmio
            stems |= {b.join(s.rsplit(a, 1)) for s in list(stems) if a in s[-5:] and not (a in ("ie", "ue") and s.endswith("i"))}
        found |= {s + e for s in stems if len(s) > 1 for e in ("ar", "er", "ir") if s + e in known}
    return frozenset(found)


def _attached(w: str) -> re.Match | None:
    """"dejale" -> "deja" and "le"; None for "pregunte", a verb as it is."""
    m = _ATTACHED.match(w)
    return m if m and infinitives(m[1]) and not infinitives(w) else None


def _subjunctive(w: str, infs: frozenset[str]) -> bool:
    m = re.search(r"([ae])(?:s|n|mos)$", w)
    return bool(m) and any((m[1] == "e") == inf.endswith("ar") for inf in infs)


def _was_wrong(x: str, y: str, i: int, j: int, src: list[str], out: list[str], source: str, formal: bool) -> bool:
    """True if the words around it show that x, typed, had to become y."""
    a, b = prompts._norm(x), prompts._norm(y)
    before = [prompts._norm(w) for w in out[max(0, j - 4) : j]]
    last = before[-1] if before else ""
    typed_last = prompts._norm(src[i - 1]) if i else ""
    if last in _DETERMINER and typed_last in _DETERMINER | {"tu", "el"} and not (last in ("la", "los", "las") and re.search(r"(?:o|mos|ste)$", b)):  # a noun: "los trabajo"
        if a.rstrip("s")[:-1] == b.rstrip("s")[:-1] or a.rstrip("s") == b.rstrip("s"):
            return True
    if a == b + "s" and b.endswith("ste"):  # "vistes"
        return True
    if re.search(r"(?:[ai]do|cho|sto|rto)$", b) and re.match(r"(?:he|has?|hemos|han|habi\w+|habr\w+)$", last):
        return True
    if b.endswith("ndo") and re.match(r"(?:est\w+|and\w+|sig\w+|segu\w+|v[ao]\w*|llev\w+)$", last):
        return True
    if re.search(r"[aei]r$", b) and (b == a + "r" or typed_last == last) and _BEFORE_INFINITIVE.fullmatch(last):
        return True
    if b == a + "n" or b.endswith("ron") and a[-1] == "o" or (a, b) in (("es", "son"), ("fue", "fueron")):
        return bool(_PLURAL.search(source) or _PLURAL.search(" ".join(out)))
    if a == b + "n" and _CROWD.search(source):
        return True
    subjects = [next((w for w in reversed(ws) if w not in _BETWEEN or w == "tu"), "")
                for ws in (before, [prompts._norm(w) for w in src[max(0, i - 4) : i]])]  # out may leave out "tú"
    subject = next((w for w in subjects if w in _SUBJECT), "")
    if subject and re.fullmatch(_SUBJECT[subject], b) and not re.fullmatch(_SUBJECT[subject], a):
        return True
    infs = infinitives(x) & infinitives(y)
    if subject == "yo" and b[-1] == "o" and any(a[-1] == ("a" if inf.endswith("ar") else "e") for inf in infs):  # "yo quiere"
        return True
    if _PAST.search(source) and _PRETERITE.search(y.lower()) and not _PRETERITE.search(x.lower()) and b[-1] != "e":
        return True
    if "que" in before and a[-1] == b[-1] and a[-1] in "sn":  # "espero que estas bien" -> "estés"
        if _subjunctive(b, infs) and not _subjunctive(a, infs) and not re.search(r"\bhace \w+(?: \w+)? que\b", source, re.I):
            return True
    return formal and bool(re.search(r"(?:s|ste)$", a)) and not b.endswith("s")  # "tú" -> "usted"


_WHOM = {"me", "te", "nos", "os", "le", "les"}
_WHAT = {"lo", "la", "los", "las"}
_GOING = {"voy", "vas", "va", "vamos", "vais", "van"}


def whom_as_typed(src: str, out: str, lang: str | None, formal: bool = False) -> str:
    """out, with the pronouns that changed before the same verb back as typed: "me prestas" ->
    "te prestas", "se me perdió" -> "me perdió", "avisarle" -> "avisarte"."""
    if lang != "Spanish":
        return out
    typed, words = _WORD.findall(src), list(_WORD.finditer(out))
    xs, ys = [prompts._norm(w) for w in typed], [prompts._norm(m[0]) for m in words]
    for i, x in enumerate(xs[:-1]):  # "me encnata" -> "te encantó"
        if x in _WHOM and len(xs[i + 1]) > 4 and not infinitives(xs[i + 1]) and xs[i + 1] not in ys:
            xs[i + 1] = next((prompts._norm(c) for c in prompts._word_cands(xs[i + 1], "es") if infinitives(c)), xs[i + 1])
    back: list[tuple[re.Match, str]] = []
    used: set[int] = set()

    def same_verb(k: int, verb: str) -> bool:
        return k < len(ys) and k not in used and bool(ys[k] == verb or infinitives(ys[k]) & infinitives(verb))

    for i, x in enumerate(xs[:-1]):
        verb = xs[i + 1]
        if x == "se" and verb in _WHOM and i + 2 < len(xs) and infinitives(xs[i + 2]):
            k = next((k for k in range(1, len(ys)) if ys[k - 1] in _WHOM and same_verb(k, xs[i + 2])), None)
            if k is not None and "se" not in ys[max(0, k - 3) : k + 2]:
                back.append((words[k - 1], f"se {verb}"))
                used.add(k)
        elif x in _WHOM | _WHAT and (not i or xs[i - 1] != "se") and infinitives(verb) and (not formal or x not in ("te", "os")):
            if xs.count(x) <= ys.count(x):
                continue
            near = sorted(range(1, len(ys)), key=lambda k: abs(k - i - 1))
            k = next((k for k in near if same_verb(k, verb)), None)
            if x in _WHAT and (k is None or ys[k - 1] not in ("me", "te", "se", "nos")):  # "la llamó" may be "le llamó", not "me llamó"
                continue
            if k is not None and abs(k - i - 1) <= 4 and (ys[k - 1] in _WHOM | {"se"} and ys[k - 1] not in xs[max(0, i - 2) : i + 3]
                                                          or (x, ys[k - 1]) in (("nos", "no"), ("os", "que"), ("os", "no"), ("me", "yo"), ("te", "tu")) and ys[k - 1] not in xs):
                back.append((words[k - 1], x))
                used.add(k)
    if len(xs) == len(ys):
        for k, (x, y) in enumerate(zip(xs, ys)):
            a, b = _attached(x), _attached(y)
            if a and b and a[1] == b[1] and a[2] != b[2] and (b[2] in _WHOM and a[2] in _WHOM and not (formal and a[2] == "te") or a[2] in ("le", "les") and not formal):
                back.append((words[k], typed[k]))
    for m, x in sorted(back, key=lambda t: -t[0].start()):
        out = out[: m.start()] + (x[:1].upper() + x[1:] if m[0][:1].isupper() else x) + out[m.end() :]
    if "se" not in xs and (m := re.search(r"\b(s)e (me|te|le|nos|les) (?=\w)", out, re.I)) and m[2] in xs:  # "me han cobrado" -> "Se me han cobrado"
        out = out[: m.start()] + (m[2].capitalize() if m[1] == "S" else m[2]) + out[m.end(2) :]
    if "al" not in xs and xs.count("el") > ys.count("el"):  # "viajo el domigno" -> "viajo al domingo"
        out = re.sub(r"\bal (?=(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo)\b)", "el ", out, count=1)
    return out


def going_as_typed(src: str, out: str, lang: str | None) -> str:
    """out with the "voy a" it lost: "no se si voy a poder ir" -> "No sé si poder ir"."""
    if lang != "Spanish":
        return out
    typed, words = _WORD.findall(src), list(_WORD.finditer(out))
    xs, ys = [prompts._norm(w) for w in typed], [prompts._norm(m[0]) for m in words]
    for i in range(len(xs) - 2):
        if xs[i] in _GOING and xs[i + 1] == "a" and re.search("[aei]r(?:me|te|se|l[aeo]s?|nos)?$", xs[i + 2]) and xs[i + 2] in ys and not _GOING & set(ys):
            k = ys.index(xs[i + 2])
            who = typed[i - 1] + " " if i and xs[i - 1] in _WHOM | _WHAT | {"se"} and xs[i - 1] not in ys else ""
            new = f"{who}{typed[i]} a {words[k][0].lower()}"
            return out[: words[k].start()] + (new if words[k][0][0].islower() else new[0].upper() + new[1:]) + out[words[k].end() :]
    return out


_IT = re.compile(r"(?<!\w)((?:me|te|se|nos|os) )(l[oa]s? )(\w+)", re.I)
_TWICE = re.compile(r"(?<!\w)(me|te|se|nos|l[aeo]s?) \1(?!\w)", re.I)


def it_as_typed(src: str, out: str, lang: str | None) -> str:
    """out without a "lo" nobody typed: "me tiene harta" -> "Me lo tiene harta", "ella lo dejo" -> "Ella lo lo dejó"."""
    if lang != "Spanish":
        return out
    typed = f" {' '.join(prompts._norm(w) for w in _WORD.findall(src))} "
    def was(words: str) -> bool:
        return f" {prompts._norm(words)} " in typed

    out = _TWICE.sub(lambda m: m[0] if was(m[0]) else m[1], out)
    return _IT.sub(lambda m: m[1] + m[3] if was(m[1] + m[3]) and not was(m[0]) else m[0], out)


_VOS = re.compile(r"\w{2,}[áéí]s?$")  # how Argentina and others say "tú"
_VOS_NOT = frozenset("qué esté estés está estás pié bebé bebés mamá mamás parís pará creé tomás olé prevé fué".split())


@lru_cache(maxsize=4096)
def _real_verb(inf: str) -> bool:
    """inf is a Spanish verb in _verbs(), not a foreign loan like "quer", "user" or "border"."""
    if inf not in _verbs():
        return False
    f, stem, end = prompts._freqs("es"), inf[:-2], inf[-2:]
    signs = ("ando", "amos", "aba", "ado") if end == "ar" else ("iendo", "emos", "ía", "ido") if end == "er" else ("iendo", "imos", "ía", "ido")
    return any(stem + s in f for s in signs)


def _is_vos(w: str) -> bool:
    w = w.lower()
    if not _VOS.search(w) or w in _VOS_NOT:
        return False
    norm = prompts._norm(w)
    if w.endswith("é") and _real_verb(norm[:-1] + "ar"):  # "usé", "amé", "maté" are preterites, not voseo
        return False
    return _real_verb(norm.rstrip("s") + "r")


def as_typed(src: str, out: str, lang: str | None, formal: bool = False) -> str:
    """out, with the verbs whose person or tense changed back in the form they have in src."""
    if lang != "Spanish":
        return out
    typed, words = _WORD.findall(src), list(_WORD.finditer(out))
    ys = [m.group(0) for m in words]
    back: list[tuple[re.Match, str]] = []
    same = SequenceMatcher(None, [prompts._norm(w) for w in typed], [prompts._norm(w) for w in ys], autojunk=False)
    for op, i, i2, j, j2 in same.get_opcodes():
        if op == "delete" and j < len(ys):  # "me dejas en la esquina" -> "Dejas en la esquina"
            gone = [prompts._norm(w) for w in typed[i:i2]]
            near = " ".join(prompts._norm(w) for w in ys[max(0, j - 3) : j + 4])
            if (set(gone) <= _PRONOUN | {"lo", "la", "los", "las"} and infinitives(ys[j])
                    and not any(w in near.split() or w != "os" and any(len(n) > len(w) + 1 and n.endswith(w) and infinitives(n[: -len(w)]) for n in near.split()) for w in gone)):
                back.append((words[j], " ".join([*typed[i:i2], ys[j].lower()])))
        if op == "equal" and not formal:  # "no sabés" -> "no sabes", "comprá pan" -> "compra pan"
            for n, k in zip(range(i, i2), range(j, j2)):
                if ys[k].lower() == prompts._norm(typed[n]) and _is_vos(typed[n]):
                    if back and back[-1][0] == words[k]:  # delete already put a pronoun before this verb
                        back[-1] = (words[k], f"{back[-1][1].rsplit(' ', 1)[0]} {typed[n].lower()}")
                    else:
                        back.append((words[k], typed[n]))
        if op != "replace":
            continue
        even = i2 - i == j2 - j
        for n in range(i, i2):
            for k in ([j + n - i] if even else range(j, j2)):
                x, y = typed[n].lower(), ys[k].lower()
                a, b = prompts._norm(x), prompts._norm(y)
                known = x in prompts._freqs("es") or x in prompts._unaccented("es") or x in prompts._rare("es") or re.search(r"[^aeiou][ei]$|[ai]e?ra[sn]?$", a)  # "barri", "descansara"
                verb = infinitives(x) & infinitives(y) if a != b and known else ()
                if b == a + "s" and n and prompts._norm(typed[n - 1]) in _PRONOUN:  # "les aviso" -> "los avisos"
                    verb = infinitives(x)
                m, was = _attached(b), _attached(a)
                if was and not m and (even or k and i2 - i == 1 and prompts._norm(ys[k - 1]) == "y"):  # "tomate la pastilla" -> "tomé la pastilla"
                    verb = verb or infinitives(was[1]) & infinitives(y)
                if m and not was and infinitives(x) & infinitives(m[1]):
                    if n and prompts._norm(typed[n - 1]) == m[2]:  # "le pregunte" -> "pregúntale"
                        if not even and (k == 0 or prompts._norm(ys[k - 1]) != m[2]):
                            back.append((words[k], f"{typed[n - 1]} {typed[n]}"))
                            break
                    elif even and m[2] not in [prompts._norm(w) for w in typed[max(0, n - 4) : n + 2]]:  # or it only moved
                        verb = infinitives(x)  # "deje las llaves" -> "déjale las llaves"
                if not (verb or a == "les" and b in ("los", "las", "le") or a == "hace" and b == "ha" and not (k + 1 < len(ys) and re.search(r"[ai]do$|hecho$|dicho$|sto$|rto$", ys[k + 1]))):
                    continue
                if a.endswith("ndo") and k and prompts._norm(ys[k - 1]) in ("mientras", "cuando"):  # "mientras cocinaba"
                    continue
                if not even and re.search(r"(?:[aei]r|[ai]do|ndo)$", b):  # rephrased: "compre" -> "he comprado"
                    continue
                if not _was_wrong(x, y, n, k, typed, ys, src, formal):
                    have = typed[n - 1] if n and re.fullmatch(_PARTICIPLE, a) and prompts._norm(typed[n - 1]) in _HAD else ""
                    if not have or k and prompts._norm(ys[k - 1]) in _HAD:
                        back.append((words[k], typed[n]))
                    elif even and n > i:  # "he perdido" -> "me perdí"
                        back += [(words[k - 1], have), (words[k], typed[n])]
                    else:  # "he comido" -> "comí"
                        back.append((words[k], f"{have} {typed[n]}"))
                j = k + 1 if not even else j
                break
    for m, x in reversed(back):
        out = out[: m.start()] + (x[:1].upper() + x[1:] if m.group(0)[:1].isupper() else x[:1].lower() + x[1:]) + out[m.end() :]
    return out


_CLITIC = r"(?:me|te|se|le|les|lo|la|los|las|nos)"
_PARTICIPLE = r"(?:\w{2,}[ai]do|hecho|dicho|visto|puesto|escrito|abierto|roto|muerto|vuelto|sido|ido)"
_HAD = set("he has ha hemos han habia habias habiamos habian".split())
_HAVE = re.compile(rf"\b((?:ya|no|nunca|siempre|todav[ií]a|aun|a[uú]n|q|que|[eé]l|ella|yo|usted|{_CLITIC})) (a|e|as|an) (?={_PARTICIPLE}\b)", re.I)
_HAVE_WHO = {"el": "a", "ella": "a", "usted": "a", "yo": "e"}
_SLIPPED = re.compile(r"\b(se (?:me|te|le|nos|les)) (\w{2,}o)\b", re.I)  # "se me olvido": it can only be the past
_THEY_DID = re.compile(r"\b(nos|se|(?:me|te|les?)(?= (?:llego|encanto|costo|toco(?= \w+[aei]r\b)|falto(?= (?:el|la|un|una|uno|dos|\w+[aei]r)\b(?! respeto))|(?<=me )falto(?= (?:el|al) respeto)|gusto(?= (?:el|la|los|las|tus?|mis?|sus?|que|mucho (?:el|la|tu)))\b)\b)) (\w{2,}o)\b", re.I)  # "nos mando", "se alargo", "te llego": not "I"
_I_DID = re.compile(r"((?:^|[.!?]\s+)(?:(?:ya|ayer|anoche|hoy|casi|tambi[eé]n|nunca) )*(?:me|te|les?|(?:se|te|me) l[oa]s?)) (\w{3,}e)\b(?! (?:o no|lo que|quien)\b)", re.I)  # "me quede dormido"
_I_SAY_I_DID = re.compile(  # "creo que deje la estufa prendida", "ya llegue"; not "no creo que deje"
    r"((?:(?<!\bno )\b(?:creo|juro|s[eé]|menos mal)|(?:^|[.,!?]\s+|\b(?:pero|y) )es) que (?:ya |no |casi )*(?:(?:me|te|les?|l[oa]s?|se l[oa]s?) )?|(?:^|[.,!?]\s+|\b(?:pero|y|porque) )(?:ya|ayer|anoche) (?:(?:me|te|les?|l[oa]s?|se l[oa]s?) )?)"
    r"((?!este\b)\w{3,}e)\b(?! (?:o no|lo que|quien|usted|por favor|de \w+r)\b)", re.I)
_START = r"(?:^|[.,;!?¿¡]\s*|\b(?:que|q|y|pero|porque|pq|si|cuando|ojal[aá])\s)\s*"  # not "una de ellas tiene"
_THEY = re.compile(
    rf"({_START}(?:ellos|ellas|ustedes|(?:mis|tus|sus|los|las|esos|esas|estos|estas) (?!d[ií]as|noches|tardes|veces|"
    rf"a[ñn]os|meses|semanas|fines|horas|lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bados|domingos)\w+s)"
    rf"(?: (?:no|ya|nunca|siempre|tambi[eé]n|{_CLITIC}))* )"
    r"(viene|quiere|est[aá]|va|tiene|puede(?! que)|dice|sabe|sale|llega|vive|trabaja|necesita|cuesta|estaba|iba|ten[ií]a|quer[ií]a|pod[ií]a)\b", re.I)
_WE = re.compile(
    rf"({_START}(?:nosotr[oa]s|(?:mis?|tus?|el|la|los|las)(?: \w+){{1,2}} y yo|(?:t[uú]|[eé]l|ella|ellos|ellas|ustedes|[A-ZÁÉÍÓÚ]\w+) y yo)"
    rf"(?: (?:no|ya|nunca|siempre|tambi[eé]n|{_CLITIC}))* )(va|quiere|tiene|puede|est[aá]|sabe|iba)\b", re.I)
_YOU = re.compile(rf"(\btu(?: (?:no|ya|nunca|siempre|tambi[eé]n|{_CLITIC}))* )"
                  r"(viene|quiere|est[aá]|va|tiene|puede|dice|sabe|sale|llega|vive|trabaja|necesita|cree|piensa|estaba|iba|ten[ií]a)\b", re.I)
_NOT_WHO = (r"(?!(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|d[ií]a|noche|ma[ñn]ana|tarde|semana|mes|a[ñn]o|finde|fin|verdad|pr[oó]xim[oa]|otr[oa]|"
            r"primer[oa]?|[uú]ltim[oa]|vez|mism[oa]|que|con|por|para|sin|del|los|las|uno|una|mayor\w*|resto|caso|cosa|momento|rato)\b)")
_WHO = (r"(?:pap[áa]|mam[áa]|padre|madre|herman[oa]|prim[oa]|t[íi][oa]|abuel[oa]|jef[ea]|vecin[oa]|amig[oa]|novi[oa]|hij[oa]|espos[oa]|marido|mujer|suegr[oa]|cuñad[oa]|"
        r"sobrin[oa]|niet[oa]|compañer[oa]|profe\w*|doctor[a]?|m[ée]dic[oa]|niñ[oa])")
_PERSON_DID = re.compile(rf"(\b(?:mi|tu|su) {_WHO} (?:(?:ya|no|nunca|tambi[eé]n|me|te|le|les|nos|se) )*)(\w{{3,}}o)\b", re.I)  # "mi papa arreglo la bici"
_IT_DID = re.compile(  # "la vecina me regalo unos tomates", "el cartero dejo un aviso"
    rf"({_START}(?:el|la|mi|tu|su) {_NOT_WHO}\w{{3,}} (?:(?:ya|no|nunca|tambi[eé]n) )*)((?:me|te|les?|nos|se) )?(\w{{3,}}o)\b"
    r"(?:(?= (?:el|la|los|las|un|una|unos|unas|mis?|tus?|sus?) (?!lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|semana|mes|a[ñn]o|pr[oó]xim|d[ií]a))"
    r"|( (?:demasiado|mucho|ayer|anoche|hace|tod[oa]s?)\b))", re.I)
_IT_IS = re.compile(  # "la sopa esta sosa", not "mi hermana esta noche"
    rf"({_START}(?:el|la|mi|tu|su) {_NOT_WHO}\w{{3,}} (?:de \w{{3,}} )?(?:(?:ya|no|nunca|tambi[eé]n) )*)esta "
    r"(en|muy|bien|mal|aqu[ií]|ah[ií]|all[ií]|lej\w+|cerca|(?!(?:ma[ñn]ana|noche|tarde|semana|temporada|casa|cosa)\b)\w{3,}[ao])(?!\w)", re.I)
_WHAT_THEY_DID = re.compile(r"\b((?:que|cuando|como|donde|qué|cuándo|cómo|dónde) (?:me|te|le|nos|les|se)) (\w{3,}o)\b(?= (?:ella|ellos|usted|él|(?:tu|mi|su) \w+)\s*(?:$|[?.!,]))", re.I)  # "que te contesto ella?"
_WHO_MADE = re.compile(rf"({_START}(?:mi|tu|su) {_WHO} )hacia\b(?! (?:el|la) (?:final|principio|fondo|medio|centro|izquierda|derecha|puerta|calle|casa)\b)(?= (?:el|la|los|las|un|una|unos|unas|lo|todo|much[oa]s?|de) )", re.I)  # "mi abuela hacia el mejor pozole"
_ALSO_VERBS = {"lista", "listo", "duro", "dura", "seco", "seca", "vacio", "vacia", "lleno", "llena", "limpio", "limpia", "harto", "harta", "frio", "fria", "suelto", "suelta"}
_ONE = re.compile(  # "la gente estan"
    rf"({_START}(?:la gente|todo el mundo|nadie|alguien)(?: (?:no|ya|nunca|siempre|tambi[eé]n|{_CLITIC}))* )"
    r"(vienen|quieren|est[aá]n|van|tienen|pueden|dicen|saben|salen|llegan|viven|trabajan|necesitan|estaban|iban|ten[ií]an|quer[ií]an|pod[ií]an)\b", re.I)
_AS_ONE = {"estan": "está"}
_NO_ACCENT = {"vio", "dio", "rio", "crio", "guio", "lio", "fio", "pio", "domino", "amigo", "justo"}  # "se rio"; "nos domino"
_AS_WE = {"va": "vamos", "quiere": "queremos", "tiene": "tenemos", "puede": "podemos", "esta": "estamos", "sabe": "sabemos", "iba": "íbamos"}


def settle(text: str, lang: str | None) -> str:
    """The verbs that need no judgement: "me a pasado" -> "me ha pasado", "se me olvido" -> "se me
    olvidó", "ellos no quiere" -> "ellos no quieren"."""
    freq = prompts._freqs("es")
    if lang != "Spanish" or not freq:
        return text

    def real(w: str) -> bool:
        return freq.get(w.lower(), 0.0) >= 2.8 or w.lower() in prompts._rare("es")

    def past(m: re.Match) -> str:
        new = m[2][:-1] + "ó"
        sure = real(new) and m[2].lower() not in _NO_ACCENT and not m[2].isupper()
        return f"{m[1]} {new}" if sure else m[0]

    def they_did(m: re.Match) -> str:  # "el gato araño el sofa", not "el curso completo la semana que viene"
        w = m[3].lower()
        more = freq.get(w[:-1] + "ó", 0.0) - freq.get(w, 0.0)
        if not m[2] and (m[4] or more < -0.3 or w in ("tengo", "hago")):
            return m[0]
        return past(re.match(r"(.*) (\w+)$", m[1] + (m[2] or "") + m[3], re.S)) + (m[4] or "")

    def person_did(m: re.Match) -> str:  # not "mi padre solo", "mi amigo enfermo"
        w = m[2].lower()
        likely = freq.get(w[:-1] + "ó", 0.0) - freq.get(w, 0.0) > -0.8 and (infinitives(w) or w in prompts._rare("es"))
        return past(re.match(r"(.*) (\w+)$", m[0], re.S)) if likely else m[0]

    def i_did(m: re.Match, rarer: float = 9.0) -> str:
        new = m[2][:-1] + "é"
        infs = infinitives(m[2])
        sure = infs and all(i.endswith("ar") for i in infs) and real(new) and freq.get(m[2].lower(), 0.0) - freq.get(new.lower(), 0.0) < rarer
        return f"{m[1]} {new}" if sure and not m[2].isupper() else m[0]

    text = _WHAT_THEY_DID.sub(past, _WHO_MADE.sub(r"\1hacía", text))
    text = _HAVE.sub(lambda m: m[0] if (only := _HAVE_WHO.get(prompts._norm(m[1]))) and m[2].lower() != only else f"{m[1]} h{m[2].lower()} ", text)
    text = _SLIPPED.sub(past, text)
    text = _I_DID.sub(i_did, _THEY_DID.sub(past, text))
    text = _I_SAY_I_DID.sub(lambda m: i_did(re.match(r"(.*) (\w+)$", m[0], re.S), 1.8), text)  # not "creo que tarde o temprano"
    text = _IT_DID.sub(they_did, _PERSON_DID.sub(person_did, text))
    text = _IT_IS.sub(lambda m: m[0] if infinitives(m[2]) and prompts._norm(m[2]) not in _ALSO_VERBS and not re.search(r"(?:[ai]d[oa]|ndo)$", m[2]) else f"{m[1]}está {m[2]}", text)
    text = _ONE.sub(lambda m: m[1] + _AS_ONE.get(prompts._norm(m[2]), m[2][:-1]), text)
    text = _YOU.sub(lambda m: m[0] + "s", text)
    text = _WE.sub(lambda m: m[1] + _AS_WE[prompts._norm(m[2])], text)
    return _THEY.sub(lambda m: m[0] + "n", text)
