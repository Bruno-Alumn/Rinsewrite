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
    "ir": r"voy|vas?|vamos|van|iba[sn]?|ibamos|vaya[sn]?|vayamos|fui|fuiste|fue|fuimos|fueron",
    "estar": r"est(?:oy|as?|amos|an|es?|emos|en|uv\w+)",
    "haber": r"he|has?|hemos|han|haya[sn]?|hayamos|hub\w+|habr\w+|habia\w*",
    "ver": r"veo|ves?|vemos|ven|vea[sn]?|vi|viste|vio|vimos|vieron|veia\w*",
    "dar": r"doy|das?|damos|dan|di|diste|dio|dimos|dieron|des|den",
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


@lru_cache(maxsize=4096)
def infinitives(word: str) -> frozenset[str]:
    """What a word may be a form of: "duermes" -> {"dormir"}; empty for "casa" in all but name."""
    w = prompts._norm(word)
    freq = prompts._freqs("es")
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
            stems |= {b.join(s.rsplit(a, 1)) for s in list(stems) if a in s[-5:]}
        found |= {s + e for s in stems if len(s) > 1 for e in ("ar", "er", "ir") if s + e in freq}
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
        if _subjunctive(b, infs) and not _subjunctive(a, infs):
            return True
    return formal and bool(re.search(r"(?:s|ste)$", a)) and not b.endswith("s")  # "tú" -> "usted"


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
                    and not any(re.search(rf"\b{w}\b|\w{{2}}{w}\b", near) for w in gone)):
                back.append((words[j], " ".join([*typed[i:i2], ys[j].lower()])))
        if op != "replace":
            continue
        even = i2 - i == j2 - j
        for n in range(i, i2):
            for k in ([j + n - i] if even else range(j, j2)):
                x, y = typed[n].lower(), ys[k].lower()
                a, b = prompts._norm(x), prompts._norm(y)
                known = x in prompts._freqs("es") or x in prompts._unaccented("es") or re.search(r"[^aeiou][ei]$", a)  # "barri"
                verb = infinitives(x) & infinitives(y) if a != b and known else ()
                if b == a + "s" and n and prompts._norm(typed[n - 1]) in _PRONOUN:  # "les aviso" -> "los avisos"
                    verb = infinitives(x)
                m, was = _attached(b), _attached(a)
                if even and was and not m:  # "tomate la pastilla" -> "tomé la pastilla"
                    verb = verb or infinitives(was[1]) & infinitives(y)
                if m and not was and infinitives(x) & infinitives(m[1]):
                    if n and prompts._norm(typed[n - 1]) == m[2]:  # "le pregunte" -> "pregúntale"
                        if not even and (k == 0 or prompts._norm(ys[k - 1]) != m[2]):
                            back.append((words[k], f"{typed[n - 1]} {typed[n]}"))
                            break
                    elif even and m[2] not in [prompts._norm(w) for w in typed[max(0, n - 4) : n + 2]]:  # or it only moved
                        verb = infinitives(x)  # "deje las llaves" -> "déjale las llaves"
                if not (verb or a == "les" and b in ("los", "las", "le")):
                    continue
                if not even and re.search(r"(?:[aei]r|[ai]do|ndo)$", b):  # rephrased: "compre" -> "he comprado"
                    continue
                if not _was_wrong(x, y, n, k, typed, ys, src, formal):
                    back.append((words[k], typed[n]))
                j = k + 1 if not even else j
                break
    for m, x in reversed(back):
        out = out[: m.start()] + (x[:1].upper() + x[1:] if m.group(0)[:1].isupper() else x[:1].lower() + x[1:]) + out[m.end() :]
    return out


_CLITIC = r"(?:me|te|se|le|les|lo|la|los|las|nos)"
_PARTICIPLE = r"(?:\w{2,}[ai]do|hecho|dicho|visto|puesto|escrito|abierto|roto|muerto|vuelto|sido|ido)"
_HAVE = re.compile(rf"\b((?:ya|no|nunca|siempre|todav[ií]a|aun|a[uú]n|q|que|[eé]l|ella|yo|usted|{_CLITIC})) (a|e|as|an) (?={_PARTICIPLE}\b)", re.I)
_SLIPPED = re.compile(r"\b(se (?:me|te|le|nos|les)) (\w{2,}o)\b", re.I)  # "se me olvido": it can only be the past
_START = r"(?:^|[.,;!?¿¡]\s*|\b(?:que|q|y|pero|porque|pq|si|cuando|ojal[aá])\s)\s*"  # not "una de ellas tiene"
_THEY = re.compile(
    rf"({_START}(?:ellos|ellas|ustedes|(?:mis|tus|sus|los|las|esos|esas|estos|estas) (?!d[ií]as|noches|tardes|veces|"
    rf"a[ñn]os|meses|semanas|fines|horas|lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bados|domingos)\w+s)"
    rf"(?: (?:no|ya|nunca|siempre|tambi[eé]n|{_CLITIC}))* )"
    r"(viene|quiere|est[aá]|va|tiene|puede|dice|sabe|sale|llega|vive|trabaja|necesita|cuesta|estaba|iba|ten[ií]a|quer[ií]a|pod[ií]a)\b", re.I)
_WE = re.compile(
    rf"({_START}(?:nosotr[oa]s|(?:mis?|tus?|el|la|los|las)(?: \w+){{1,2}} y yo|(?:t[uú]|[eé]l|ella|ellos|ellas|ustedes|[A-ZÁÉÍÓÚ]\w+) y yo)"
    rf"(?: (?:no|ya|nunca|siempre|tambi[eé]n|{_CLITIC}))* )(va|quiere|tiene|puede|est[aá]|sabe|iba)\b", re.I)
_YOU = re.compile(rf"(\btu(?: (?:no|ya|nunca|siempre|tambi[eé]n|{_CLITIC}))* )"
                  r"(viene|quiere|est[aá]|va|tiene|puede|dice|sabe|sale|llega|vive|trabaja|necesita|cree|piensa|estaba|iba|ten[ií]a)\b", re.I)
_AS_WE = {"va": "vamos", "quiere": "queremos", "tiene": "tenemos", "puede": "podemos", "esta": "estamos", "sabe": "sabemos", "iba": "íbamos"}


def settle(text: str, lang: str | None) -> str:
    """The verbs that need no judgement: "me a pasado" -> "me ha pasado", "se me olvido" -> "se me
    olvidó", "ellos no quiere" -> "ellos no quieren"."""
    freq = prompts._freqs("es")
    if lang != "Spanish" or not freq:
        return text

    def past(m: re.Match) -> str:
        new = m[2][:-1] + "ó"
        return f"{m[1]} {new}" if freq.get(new.lower(), 0.0) >= 2.8 and infinitives(new) else m[0]

    text = _HAVE.sub(lambda m: f"{m[1]} h{m[2].lower()} ", text)
    text = _SLIPPED.sub(past, text)
    text = _YOU.sub(lambda m: m[0] + "s", text)
    text = _WE.sub(lambda m: m[1] + _AS_WE[prompts._norm(m[2])], text)
    return _THEY.sub(lambda m: m[0] + "n", text)
