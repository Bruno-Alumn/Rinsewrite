"""French that was typed right stays as it was: the small words around the verb, the verb's tense
and person, whose it is, and who is a woman.

The model writes "je dirai" for "je lui dirai", "tu as faim" for "tu avais faim", "ton mari" for
"son mari" and "je suis prêt" for "je suis prête". Each of those fits just as well, so the check for
invented words sees nothing wrong. Here what was typed goes back, unless it has a mistake in it."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import accents
import prompts
import typed

_WHOM = {"me", "m", "te", "t", "se", "s", "le", "la", "l", "les", "lui", "leur", "y", "en", "nous", "vous"}
_NOT = {"ne", "n"}
_WHO = {"je", "j", "tu", "t", "il", "elle", "on", "ils", "elles", "nous", "vous", "ca", "c", "ce", "cela", "qui"}
_ENDINGS = {  # what a verb ends in after each of them
    **dict.fromkeys(("je", "j"), r"(?:[^e]s|[^tl]es|e|x|ai)$"), **dict.fromkeys(("tu", "t"), r"[sx]$"),
    **dict.fromkeys(("il", "elle", "on", "ca", "c", "ce", "cela", "qui"), r"(?:e|t|d|a|c)$"),
    "nous": r"(?:ons|sommes)$", "vous": r"(?:ez|etes|faites|dites)$", "ils": r"(?:ent|ont)$", "elles": r"(?:ent|ont)$"}
_FOR = {"a", "de", "d", "pour", "sans"}
_HAVE = {"ai", "as", "a", "ont", "avons", "avez", "avais", "avait", "avaient", "aurais", "aurait", "aurai", "aura", "auras"}
_BE = {"suis", "es", "est", "sont", "sommes", "etes", "etais", "etait", "etaient", "serai", "sera", "seras", "ete"}
_GO = {"vais", "vas", "va", "allons", "allez", "vont"}
_YOU = {"tu", "te", "t", "toi", "ton", "ta", "tes"}
_YOU_ALL = {"vous", "votre", "vos"}
_WHOSE = {w: who for who, words in {"m": "mon ma mes", "t": "ton ta tes", "s": "son sa ses"}.items() for w in words.split()}
_ASKS = {"ou", "comment", "pourquoi", "quand", "combien", "qui", "quel", "quelle", "quoi"}
_SMALL = {"un", "une", "des", "de", "d", "du", "le", "la", "les", "l", "a", "au", "aux"}
_PLENTY, _ONE = {"ceux", "celles", "eux", "gens", "certains", "certaines"}, {"le", "la", "l", "un", "une", "mon", "ma", "ton", "ta", "son", "sa", "ce", "cet", "cette", "notre", "votre", "leur", "chaque"}
_MANY = {"les", "des", "mes", "tes", "ses", "nos", "vos", "leurs", "deux", "trois", "quatre", "cinq", "plusieurs", "quelques"}
_NEVER = {"rien", "jamais", "personne", "plus", "aucun", "aucune", "guere"}
_WHERE = {"a", "de", "sur", "dans", "sous", "pour", "avec", "sans", "chez", "par", "entre", "vers", "avant", "apres"}  # no typos of each other
_THIS = {"ceci", "cela"}
_OURS = set(_WHOSE) | {"notre", "nos", "votre", "vos", "leur", "leurs"}
_AT = {"quelle", "quel", "quoi", "plus", "demain", "bientot", "partir", "cause", "cote", "moi", "toi", "midi", "minuit"}
_THAT = {"ca", "cela", "ceci"}
_DO = {"va", "eteins", "tais", "apprends", "comprends", "retiens", "deviens", "souviens", "traduis", "sers", "suis", "vois", "assieds", "crois", "detends", "defends"}
_NO_VERB = set("et mais mes tes ses ces les des dans sans plus pas tres bien peu mal tout tous tant quand que qui est sont ont etes trop moins puis alors aussi encore juste comme donc avec "
               "chez sous sur vers pour par peut-etre jamais rien toute toutes meme deux trois".split())
_HIM = re.compile(r"(?:aid|aim|v(?:oi|oy|u|er)|conn|[ée]cout|attend|regard|cherch|invit|rencontr|embrass|appel|ador|d[ée]test|trouv|quitt|suiv|remerci|f[ée]licit|croi)")  # "je l'aide", not "lui"
_TO_HIM = re.compile(r"(?:parl|t[ée]l[ée]phon|r[ée]pon|plai|plu$|ressembl|ob[ée]i|sour|ment|nui|appart|suffi|fai\w* (?:confiance|peur|mal|plaisir))")  # "je lui parle", not "le"
_BEFORE_NOW = re.compile(r"\b(?:hier|derni[eè]re?|pass[ée]e?s?|avant|autrefois|il y a|y a|[àa] l'[ée]poque|quand j'[ée]tais|ce matin|d[ée]j[àa])\b", re.I)
_MAY = re.compile(r"(?:soi[st]|soient|soyons|soyez|ai(?:e|es|t|ent)|ay\w+|fass\w+|puiss\w+|aill\w+|sach\w+|veuill\w+|vienn\w+|prenn\w+|tienn\w+|\w+(?:iss|v|gn|ll|d|t)(?:e|es|ent))$")


def _tense(w: str) -> str:
    """"past" for "avais", "later" for "aura", "would" for "aurait", else "now"."""
    if w in ("vais", "sais", "mais", "fait", "sait", "plait", "ferais") or len(w) < 4:
        return "would" if w == "ferais" else "now"
    if re.search(r"r(?:ais|ait|aient)$", w) and not re.search(r"(?:^p|^ti|^ad?mi|^mont|^dem?eu|^entou|^att?i|^p[lu]eu|^cou)rai", w):
        return "would"
    if re.search(r"(?:ais|ait|aient)$", w):
        return "past"
    return "later" if re.search(r"r(?:ai|as|a|ons|ez|ont)$", w) else "now"


def _same_verb(x: str, y: str) -> bool:
    if any(f.match(x) and f.match(y) for f in typed._IRREGULAR_FR):
        return True
    same = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
    return same >= 3 and same >= min(len(x), len(y)) - 3 and max(len(x), len(y)) - same <= 6


def _is_verb(w: str) -> bool:
    return bool(re.search(r"(?:er|ir|re|oir)$", w)) and len(w) > 3


_TURNED = re.compile(r"(?<![\w'’-])[^\W\d_]+-((?:on|tu|ils?|elles?|vous|nous|je) |t['’])([^\W\d_]+)", re.I)


def as_typed(src: str, out: str, grammar: int, humanize: int) -> str:
    """out, with what was right in src as it was."""
    out = _as_typed(src, out, grammar, humanize)

    def put(m: re.Match) -> str:  # "on doit" -> "faut-on doit", "t'as" -> "as-t'as"
        said = m[1] + m[2]
        typed = re.search(rf"(?<![\w-]){re.escape(said)}\b", src, re.I)
        return m[0] if not typed else said[0].upper() + said[1:] if m[0][0].isupper() else said

    return _TURNED.sub(put, out)


def _as_typed(src: str, out: str, grammar: int, humanize: int) -> str:
    a, b = list(typed._WORD.finditer(src)), list(typed._WORD.finditer(out))
    na, nb = ([prompts._norm(m[0]).rstrip("'’") for m in ms] for ms in (a, b))
    back: list[tuple[int, int, str]] = []

    def put(i: int, i2: int, j: int, j2: int) -> None:
        """src's words i to i2 for out's j to j2, up to where the next word starts."""
        start = b[j].start() if j < len(b) else len(out)
        new = src[a[i].start() : a[i2 - 1].end()]
        same = {prompts._norm(m[0]).rstrip("'’"): m[0] for m in b[j:j2]}  # with the accents the model gave them
        new = typed._WORD.sub(lambda m: same.get(prompts._norm(m[0]).rstrip("'’"), m[0]) if m[0][-1] not in "'’" else m[0], new)
        if _NOT & set(nb[j:j2]) and not _NOT & set(na[i:i2]):  # "je sais pas" -> "je ne sais pas"
            first = next((k for k in range(i, i2) if na[k] not in _WHO or na[k] in ("nous", "vous") and k > i), i)
            at = a[first].start() - a[i].start()
            he = {"j'": "je ", "t'": "tu "}.get(new[:at].lower().replace("’", "'"), new[:at])  # "j'en" -> "je n'en"
            new = he + ("n'" if new[at : at + 1].lower() in "aeiouyéèêh" else "ne ") + new[at:]
        if na[i] == "a" and not who(i) and i + 1 < len(na) and (na[i + 1] in _AT or _is_verb(na[i + 1])):  # "a quelle heure"
            new = "à" + new[1:]
        if (j == 0 or re.search(r"[.!?…]\s*$", out[:start])) and (j < len(b) and out[start].isupper()):
            new = new[0].upper() + new[1:]
        elif j and new[:1].isupper() and not src[a[i].start()].isupper():
            new = new[0].lower() + new[1:]
        if j2 == j and j and src[a[i].start() - 1 : a[i].start()] == "-":  # "appelle-t-on"
            back.append((b[j - 1].end(), b[j - 1].end(), "-" + new))
            return
        if j2 == j:
            new += "" if new[-1] in "'’" else " "
            if j and j == len(b):
                start, new = b[j - 1].end(), " " + new.rstrip()
            elif not j and j < len(b) and new[0].isupper():
                back.append((start, start + 1, out[start].lower()))
            back.append((start, start, new))
            return
        end = b[j2 - 1].end()
        if new[-1] in "'’":
            end += out[end : end + 1] == " "
        elif out[end - 1] in "'’":
            new += " "
        back.append((start, end, new))

    def who(i: int, a: list[re.Match] = a, na: list[str] = na, src: str = src) -> str:
        """Who does what word i says: "je" for "je ne lui dirai", "tu" for "avais-tu"."""
        if i + 1 < len(a) and src[a[i].end() : a[i + 1].start()] == "-" and na[i + 1] in _WHO:
            return na[i + 1]
        if i == 0 and len(a) > 1 and na[1] in ("tu", "vous", "ils", "elles"):  # "sait tu"
            return na[1]
        k = i - 1
        while k >= 0 and na[k] in _WHOM | _NOT and not (na[k] in ("nous", "vous", "t") and (k == 0 or na[k - 1] not in _WHO)):
            k -= 1
        if k > 0 and na[k] == "qui" and na[k - 1] in ("moi", "toi", "nous", "vous"):  # "c'est moi qui ai fait"
            return {"moi": "je", "toi": "tu"}.get(na[k - 1], na[k - 1])
        return na[k] if k >= 0 and na[k] in _WHO else ""

    def several(i: int) -> bool:
        """The "qui" before word i stands for more than one: "les gens qui", not "les amis de ma soeur qui"."""
        k = next((k for k in range(i - 1, -1, -1) if na[k] == "qui"), 0)
        for w in reversed(na[max(0, k - 4) : k]):
            if w in _MANY or w in _PLENTY:
                return True
            if w in _ONE or w in _WHO:
                return False
        return False

    def right(i: int, y: str) -> bool:
        """Word i, a verb, was typed right, and the model's y is another form of it."""
        x, he = na[i], who(i)
        they = {who(n, b, nb, out) for n, w in enumerate(nb) if w == y} - {""}
        same = {"j": "je", "t": "tu", "c": "ce"}
        if he and they and same.get(he, he) not in {same.get(w, w) for w in they} and not (grammar < 4 and {he, *they} <= {"tu", "t", "vous"}):  # "on se voit" -> "nous nous voyons"
            return False
        if grammar >= 3 and _tense(y) == "would":  # "je veux" -> "je voudrais"
            return False
        if not typed._known(a[i][0], "fr") and not (he and y and not re.search(_ENDINGS[he], y)):
            return False
        if he == "qui" and re.search("[eo]nt$", y) and not re.search("[eo]nt$", x) and several(i):
            return False
        then, now = _tense(x), _tense(y) if y else "past"
        if not he:  # "chacun venait": it must be a verb, and the model may change how many
            return now != then and i > 0 and na[i - 1] not in _SMALL and (then != "now" or not _BEFORE_NOW.search(src))
        if not re.search(_ENDINGS[he], x):
            return False
        before = na[max(0, i - 6) : i]
        if he in ("je", "j") and {then, now} == {"later", "would"} or then == "would" and now == "past" and ("si" in before or "s" in before):
            return False
        if {"que", "qu"} & set(before) and _MAY.match(y) and not _MAY.match(x):
            return False
        return not (then == "now" and now != "now" and _BEFORE_NOW.search(src))

    def asked() -> str:
        """out, if it turned a question around: "où puis-je apprendre" -> "je peux apprendre"."""
        for v in range(len(a) - 1):
            if src[a[v].end() : a[v + 1].start()] != "-" or na[v + 1] not in _WHO - {"t"} or na[v] == "t" or na[v] in _SMALL:
                continue
            if any(nb[k : k + 2] == na[v : v + 2] and out[b[k].end() : b[k + 1].start()] == "-" for k in range(len(b) - 1)):  # still turned around
                continue
            for s in range(len(b) - 1):
                w = s + 1
                while w < len(b) - 1 and nb[w] in _WHOM | _NOT:
                    w += 1
                if nb[s] != na[v + 1] or nb[s : w + 1] in [na[k : k + w + 1 - s] for k in range(len(na))] or not _same_verb(na[v], nb[w]) or out[b[s].end() : b[w].start()].strip(" '’").count("-") or s and "-" in out[b[s - 1].end() : b[s].start()]:
                    continue
                first = v
                while first and (na[first - 1] in _WHOM | _NOT | _ASKS) and (not s or nb[s - 1] != na[first - 1]):
                    first -= 1
                new = src[a[first].start() : a[v + 1].end()]
                new = new[0].upper() + new[1:] if out[b[s].start()].isupper() else new
                rest = re.sub(rf"^-{na[v + 1]}\b", "", out[b[w].end() :], flags=re.I)
                return re.sub(r"\.$", "?", out[: b[s].start()] + new + rest)
        return out

    if na[:1] == ["ne"] and "pas" in na[2:6] and nb[:2] == ["ne", "pas"]:  # "ne te décourage pas" -> "ne pas te décourager"
        end, verb = na.index("pas", 2), next((k for k in range(2, min(6, len(nb))) if nb[k] not in _WHOM), None)
        if verb and _is_verb(nb[verb]) and any(_same_verb(x, nb[verb]) for x in na[1:end]):
            told = src[a[0].start() : a[end].end()]
            return (told[0].upper() + told[1:] if out[b[0].start()].isupper() else told) + re.sub(r"^ pas\b", "", out[b[verb].end() :])
    if (turned := asked()) != out:
        return _as_typed(src, turned, grammar, humanize)
    lost = lambda w: nb.count(w) < na.count(w)  # noqa: E731  not only moved
    for op, i, i2, j, j2 in SequenceMatcher(None, na, nb, autojunk=False).get_opcodes():
        xs, ys = na[i:i2], nb[j:j2]
        if grammar >= 4 and _YOU & set(na) and _YOU_ALL & set(nb) and (_YOU & set(xs) or any(re.search(_ENDINGS["vous"], y) or y in _YOU_ALL for y in ys)):
            continue  # Formal says "vous"
        if op == "insert" and ys == ["pas"] and _NOT & set(na) and _NEVER & set(na):  # "tu n'es pas allergique à rien"
            back.append((b[j - 1].end(), b[j].end(), "") if j else (0, 0, ""))
        if op == "insert" and ys == ["ce"] and j and j2 < len(nb) and nb[j2].endswith("di"):  # "samedi" -> "ce samedi"
            back.append((b[j].start(), b[j2].start(), ""))
        if op == "insert" and ys in (["est"], ["sont"]) and j and nb[j - 1] == "ou" and i < len(na) and na[i] in _SMALL | set(_WHOSE):  # "t'as mis où les clés"
            back.append((b[j].start(), b[j2].start(), ""))
        if op in ("equal", "insert"):
            continue
        before, after = na[i - 1] if i else "", na[i2] if i2 < len(a) else ""
        goes_on = after and j2 < len(b) and nb[j2] == after
        if op == "delete" and set(xs) <= {"le", "la", "l"} and _THAT & set(nb) - set(na):  # "je le ferai" -> "je ferai cela"
            continue
        if op == "delete":
            fits = goes_on or i2 == len(a) and j == len(b)
            twice = xs[0] == before or xs[-1] == after or xs[0] in _SMALL and (before in _SMALL or after in _SMALL) and xs[0] not in ("le", "la", "l", "les") or (
                xs[-1] in _SMALL and after in _SMALL and before not in _WHO | _WHOM | _NOT)
            wrong = any(x in _HAVE | _BE and who(k) and not re.search(_ENDINGS[who(k)], x) for k, x in enumerate(xs, i)) or (  # "je lui est donné"
                xs[-1] in _HAVE and _tense(after) != "now" or xs[-1] in _WHO - {"nous", "vous", "t", "qui"} and after in _WHO - {"ca", "ce", "cela"})  # "on a etait", "on c'est trompé"
            if fits and not wrong and len(xs) <= 2 and humanize < 2 and not twice and all(lost(x) and typed._known(m[0], "fr") for x, m in zip(xs, a[i:i2])):
                put(i, i2, j, j2)
            continue
        if len(xs) > len(ys) and "".join(xs) == "".join(ys):  # "je leurai demandé"
            put(i, i2, j, j2)
            continue
        small = _WHOM | _NOT | {"je", "j", "de", "d"}
        if set(xs) <= small and set(ys) <= small and goes_on:  # "je te l'ai dit" -> "je t'ai dit"
            x, y = ([w[0] if w in ("me", "te", "se", "le", "la", "de") else "j" if w == "je" else w for w in ws if w not in _NOT] for ws in (xs, ys))
            does = " ".join(w for w in na[i2 : i2 + 5] if w not in _HAVE | _BE | _NOT | _WHOM | {"pas", "plus", "jamais", "rien", "bien", "deja", "toujours"})
            if (_HIM if {"lui", "leur"} & set(x) else _TO_HIM).match(does) and {"lui", "leur"} & (set(x) ^ set(y)):  # "je lui aide", "il les parle"
                continue
            if {"lui", "leur"} & set(y) and (re.search(r"\b[àa] (?:lui|eux|elles?)\b", src, re.I) or re.match(r"(?:dit|dis|demand)\w* (?:de|que?|si)\b", does)):
                continue
            if set(x) - set(y) == {"en"} and any(_is_verb(w) and nb[k - 1] in _NEVER and w not in na for k, w in enumerate(nb) if k):  # "j'en peux plus de lui" -> "je ne peux plus supporter lui"
                continue
            if x != y and (before in _WHO | _WHOM | _NOT or xs[0] in ("je", "j") or _is_verb(after)) and not (set(x) | set(y)) <= {"d", "l", "les"}:
                put(i, i2, j, j2)
            continue
        if xs[0] in _ASKS and i == 0 and not set(xs) & set(ys) & _ASKS and lost(xs[0]) and len(xs) <= 3 and ys[0] not in _ASKS:
            put(i, i2, j, j2)
            continue
        if grammar < 4 and len(xs) <= 3 and (_YOU & set(xs) and _YOU_ALL & set(ys) and not _YOU_ALL & set(na) or _YOU_ALL & set(xs) and _YOU & set(ys) and not _YOU & set(na)):
            put(i, i2, j, j2)  # "penses-tu" -> "pensez-vous"
            continue
        if xs in (["au"], ["aux"], ["du"]) and ys[0] in ("a", "de") and set(ys[1:]) <= {"le", "les", "l"}:  # "à le chien"
            put(i, i2, j, j2)
            continue
        turned = [k for k in range(i, min(i2, len(a) - 1)) if src[a[k].end() : a[k + 1].start()] == "-" and na[k + 1] in _WHO]
        if turned and any(_same_verb(na[turned[0]], y) for y in ys) and set(ys) & _WHO - set(na):  # "aimes-tu" -> "j'aime"
            put(i, max(i2, turned[0] + 2) if na[turned[0] + 1] not in nb else i2, j, j2)
            continue
        been = next((k for k in range(i, i2) if na[k] in _HAVE | _BE), None)
        if been is not None and xs[-1] == na[been] and not (_HAVE | _BE) & set(ys) and re.match(r"(?:pas |plus |jamais |rien |bien |deja )?(?:\w+(?:u|is|it)|dit|fait)\b", " ".join(na[i2 : i2 + 3])) and (
                nb[j2 : j2 + 2] == na[i2 : i2 + 2] or nb[j2:] == na[i2:-1]) and right(been, ""):  # "on s'est pas vu" -> "on ne se voit pas vu"
            put(i, i2, j, j2)
            continue
        if len(xs) == len(ys) == 2 and xs[0] in _WHOM and ys[0] in _WHOM and xs[1] in _HAVE and ys[1] in _BE and right(i + 1, ""):  # "je l'ai surprise" -> "je me suis surprise"
            put(i, i2, j, j2)
            continue
        verbs = [k for k in range(i, i2) if na[k] not in _WHOM | _NOT | _WHO]
        if len(verbs) == 1 and (len(xs) != len(ys) or (_GO | _HAVE | _BE) & set(ys[:-1]) - set(xs)):  # "lui achèterai" -> "vais acheter"
            k, rest = verbs[0], [y for y in ys if y not in _WHOM | _NOT | _HAVE | _BE | _GO | _WHO]
            does = rest or [y for y in ys if y in _HAVE | _BE | _GO][:1]
            if len(does) == 1 and _same_verb(na[k], does[0]) and (right(k, does[0] if len(ys) == 1 else "") or na[k] == does[0]):
                put(i, i2, j, j2)
                continue
        if len(xs) != len(ys):
            continue
        for k, (x, y) in enumerate(zip(xs, ys)):
            m, n = i + k, j + k
            prev = na[m - 1] if m else ""
            following = na[m + 1] if m + 1 < len(a) else ""
            if prev == "chez" and y in _SMALL and x not in _SMALL | _WHOM:  # "chez lea" -> "chez la"
                back.append((b[n].start(), b[n].end(), a[m][0].capitalize()))
            elif x in _WHOSE and (y in _WHOSE and _WHOSE[x] != _WHOSE[y] or y in ("le", "la", "les", "ce", "cet", "cette") or x != "ses" and y == "ces") or x in _WHOM and y in _WHOSE and y != x + "s":  # "son mari" -> "ton mari"
                put(m, m + 1, n, n + 1)
            elif {x, y} <= _WHERE - {"a", "avant", "apres"} or {x, y} <= {"a", "de"} and _is_verb(following) or {x, y} <= _THIS:  # "chercher à manger" -> "de"
                put(m, m + 1, n, n + 1)
            elif not m and x in _DO and _same_verb(x, y) or x in _BE and y in _HAVE and any(typed._BE_TOO.match(w) for w in na[m + 1 : m + 3]) and re.search(_ENDINGS.get(who(m), "$"), x):
                put(m, m + 1, n, n + 1)
            elif x in _HAVE and y in _BE and not (following and typed._BE_TOO.match(following)) and n + 1 < len(nb) and (following == nb[n + 1] or _same_verb(following, nb[n + 1])) and re.search(_ENDINGS.get(who(m), "$"), x):  # "tu as ouvert" -> "tu es ouvert"
                put(m, m + 1, n, n + 1)
            elif prev in _HAVE and re.search(r"(?:i|is|it|u|ert)$", x) and typed._known(a[m][0], "fr") and not re.search(r"(?:i|is|it|u|us|ert|[ée]e?s?)$", b[n][0].lower().replace("ée", "é")) and _same_verb(x, y):  # "maigri" -> "maigre"
                put(m, m + 1, n, n + 1)
            elif _is_verb(x) and not _is_verb(y) and typed._known(a[m][0], "fr") and _same_verb(x, y) and (prev in _FOR and (prev != "a" or n and b[n - 1][0].lower() == "à") or prev in _WHOM and m > 1 and na[m - 2] in _FOR):  # "à y réfléchir"
                put(m, m + 1, n, n + 1)
            elif x == "y" and y in ("et", "a") and _is_verb(following):  # "y réfléchir" -> "et réfléchir"
                put(m, m + 1, n, n + 1)
            elif x in _OURS and y in _WHO | _WHOM | {"toi", "moi"} or x in ("lui", "moi", "toi", "eux") and y in ("il", "je", "tu", "ils") and prev == "et":  # "son frère" -> "tu frère"
                put(m, m + 1, n, n + 1)
            elif x[:-1] + "s" == y and x.endswith("e") and _woman(na, m, x, y):  # "contente" -> "contents"
                put(m, m + 1, n, n + 1)
            elif x in (y + "e", y + "es", y.rstrip("s") + "es" * y.endswith("s")) and y != x[:-1] + "s" and _woman(na, m, x, y):  # "je suis prête" -> "prêt"
                back.append((b[n].end() - (x.endswith("es") and y.endswith("s")), b[n].end(), "es" if x.endswith("es") else "e"))
            elif x == y + "s" and {"vous", "nous", "les", "on"} & set(na[max(0, m - 4) : m]) and (_HAVE | _BE) & set(na[max(0, m - 3) : m]):  # "je vous ai vus"
                back.append((b[n].end(), b[n].end(), "s"))
            elif x.endswith("ez") and prev not in _HAVE | _BE and not _YOU & set(na) and re.sub("ez$", "", x) == re.sub("e?s?$", "", y) and grammar < 4:  # "donnez-moi" -> "donne-moi"
                put(m, m + 1, n, n + 1)
            elif y == x + "z" and x.endswith("e") and "vous" not in na:  # "observe ton chat" -> "observez"
                put(m, m + 1, n, n + 1)
            elif (_same_verb(x, y) or prev in _WHO | _WHOM | _NOT and n and nb[n - 1] == prev and len(x) > 2 and len(y) > 2 and x not in _NO_VERB | _HAVE | _BE and who(m)
                  and typed._distance(x, y) > 2) and prev not in _HAVE | _BE and right(m, y):  # "elle me met" -> "me rencontre"
                put(m, m + 1, n, n + 1)
    for start, end, new in sorted(back, reverse=True):
        out = out[:start] + new + out[end:]
    out = re.sub(r"\b([mts])a (?=[aeiouéèêâîô])(?!onz|ouistiti)", lambda m: m[0] if m[0][:2].isupper() else m[1] + "on ", out, flags=re.I)  # "ma amie", not "la SA a décidé"
    out = re.sub(r"\bdes['’](?=\w)", "des ", out, flags=re.I)
    out = re.sub(r"\b([Ss])i (?=ils?\b)", r"\1'", out)
    out = re.sub(r"\b(t)ous (?=le monde\b)", r"\1out ", out, flags=re.I)
    out = re.sub(r"\bce (?=apr[èe]s-midi)", "cet ", out)
    out = re.sub(r"(?<![\w-])([jmtsn])e (?=[aeiouéèêâîô]|h(?:abit|ab|es|ésit|eur(?!t)))", r"\1'", out, flags=re.I)  # "si je étais", not "je heurte"
    if not re.search(r"\b[àa] (?:lui|eux|elles?)\b", src, re.I) and re.search(r"\b(?:lui|leur) ", src, re.I):  # "je leur ai demandé conseil à eux"
        out = re.sub(r"(?<=\w) à (?:lui|eux|elles?)\b(?! ?-)", "", out)
    src_low = src.lower().replace("’", "'")
    return re.sub(r"(?<![\w'’])([mtsnlcdj]|qu)['’](?!sais\b)(?=([bcdfgjklmnpqrstvwxz]\w+))", lambda m: m[0] if m[2][0].isupper() or f"{m[1]}'{m[2]}".lower() in src_low else m[1] + "e ", out, flags=re.I)  # "m'pardonner"


def _woman(na: list[str], i: int, x: str, y: str) -> bool:
    """Word i is a woman's: "je suis prête", "deux cousines". With "il" it would be a mistake."""
    if i and na[i - 1] in _MANY:
        return x.endswith("s")
    if not set(na[max(0, i - 5) : i]) & (_BE | {"m", "t", "vous", "nous"}):
        return False
    he = next((w for w in reversed(na[:i]) if w in _WHO - {"t", "c", "ce", "qui"}), "")
    return he in ("je", "j", "tu", "vous", "nous", "on")
