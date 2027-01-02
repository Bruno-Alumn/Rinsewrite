"""Puts in the accents that need no judgement, before the model sees the text.

Many people leave them out, and the model then reads another word: "ma belle mere" -> "ma belle
merveille", "on a croise ton oncle" -> "on un crois de ton oncle". accents_<language>.txt has the
words that are no word at all without their accents; in French, the word before tells a participle
("jai casse", "il a donner") from the rest."""
from __future__ import annotations

import re
from functools import lru_cache

import prompts
import verbs

# The word without an accent exists, but hardly anyone means it.
_NEARLY_CERTAIN = {
    "es": "además árbol árboles artículo artículos capítulo frío fríos inglés jamás línea líneas máquina máquinas médico médicos "
          "música número números oído oídos página páginas sueños tenía tenían título títulos último última últimos últimas vacío vacíos",
    "fr": "abîme abîmé pêche pêché âge âges bébé bébés café cafés cinéma cinémas événement événements modèle modèles voilà",
}
_CA = re.compile(r"(?<![\w'’./-])ca(?![\w'’/-]|\.\w)")  # not "CA", "ca.fr", or "ca-central-1"
_MEME, _A_MEME = re.compile(r"\bun $", re.I), re.compile(r"\s*(?:$|[.,!?;:)])| (?:dr[oô]le|de|sur|que|qui|trop)\b", re.I)  # "un meme drole", not "un meme jour"
_AGED = re.compile(r"(?<![\w'’])(?<!\bun )age(?=s? de \d)|(?<=\best )age\b|(?<=\btr[eè]s )age(?=s?\b)|(?<=\bplus )age(?=s?\b)|(?<=\bsont )age(?=s\b)")  # "age de 12 ans" -> "âgé"; not "l'age de 12 ans"
_PERSON = re.compile(r"(?:^|\s)(?:je|tu|il|elle|on|qui|ça|ne|me|te|se|ils|elles)\s$|['’]$", re.I)
_THE = re.compile(r"(?:^|\s)(?:les?|la|une?|des?|du|mon|ma|mes|ton|ta|tes|son|sa|ses|notre|votre|leurs?|ce|cette|ces|aux?|bonnes?)\s$", re.I)
_ENGLISH = re.compile(r"\b(?:the|of|and|your|for|this|to|is)\b", re.I)
_YEARS = re.compile(r"(?<=\d )anos\b|\bano(?= (?:nuevo|pasado|que viene|escolar)\b)|(?<=\beste )ano\b|(?<=\bfeliz )ano\b")

_ADVERBS = (r"(?:(?:pas|plus|jamais|d[ée]j[àa]|encore|bien|trop|mal|tout|tous|rien|enfin|vraiment|toujours|m[êe]me|beaucoup|presque|juste|"
            r"aussi|vite|direct|carr[ée]ment|compl[èe]tement|un peu|quand m[êe]me) ){0,2}")
_HAVE = r"ai|as|avons|avez|ont|avais|avait|(?<=nous )avions|(?<=n['’])avions|aviez|avaient|avoir|aurais?|aurait|auras|aura|aurons|aurez|auront|auraient|ait|aient|ayant"
_SUBJECT = r"il|elle|on|qui|[cç]a|cela|tout le monde|nous|vous|les|lui|leur"
_AFTER_HAVE = re.compile(rf"(?<![\w-])((?:{_HAVE}|(?<!\d )g|(?:{_SUBJECT}) a|(?:[nmtl]|s['’]?il|qu['’](?:il|elle|on)|quelqu['’]un)['’ ]a) {_ADVERBS})(\w{{3,}}(?:e|er))\b(?!['’-])", re.I)
_AFTER_A = re.compile(rf"(\b\w{{3,}} a {_ADVERBS})(\w{{3,}}(?:e|er))\b(?!['’-])", re.I)
_AFTER_BE = re.compile(rf"(?<![\w-])((?:(\w+) )?((?:[cs]['’])?)(?:j?suis|ch?uis|chu|(?:a|ont|avait|avaient|aurait|auraient|aura|avoir) [ée]t[ée]|es|est|sommes|[êe]tes|sont|[ée]tais|[ée]tait|[ée]taient|sera|serai|serait) {_ADVERBS})"
                       r"(\w{3,}(?:e|er))\b(?!['’-])", re.I)
_A_BROKEN = re.compile(r"(?<=\w )(une? \w{3,} )(\w{3,}e)(?=\s*$|[.,;!?]| (?:et|mais)\b)", re.I)  # "un colis abime"
_MA = re.compile(rf"(?<![\w'’-])((?:\w+ )?)([mt])a ({_ADVERBS})(\w{{3,}}(?:e|er|é))\b(?!['’-])", re.I)
_OBJECT = re.compile(
    r"\s+(?:(?:les?|la|une?|des?|du|mon|ma|mes|ton|ta|tes|son|sa|ses|nos|notre|vos|votre|leurs?|cette|ces?|plein|beaucoup|tout|toute|tous|toutes|rien)\b"
    r"|l['’]|d['’]|\d)(?! ?(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|soir|matin|midi|week|apr[eè]s|aprem|temps|\d+ ?h))", re.I)
# No participle after "avoir" ("j'ai envie de"), or a noun with "à" in front ("a cause des travaux").
_NEVER = {"envie", "hate", "entre", "base", "peine", "cote", "contre", "diner", "dejeuner", "souper", "gouter", "autre", "notre", "votre",
          "marre", "cure", "affaire", "pile", "prise", "mise", "remise", "meme", "comme", "presque", "quelque", "genre"}
# "j'ai classe demain", "on a fete ce soir": a participle only if an object follows.
_BARE = {"cause", "classe", "place", "charge", "force", "garde", "danse", "fete", "visite", "marche", "escalade", "cuisine", "honte", "confiance", "pause",
         "ecole", "piscine", "gare", "forme", "double", "triple", "seconde", "aide", "ordre", "sauce", "chasse", "commerce", "porte"}
_PEOPLE = {"ceinture", "limite", "membre", "guide", "juge", "pilote", "garde", "pirate", "mousse", "signe", "place", "cause", "charge", "classe", "aide", "preuve", "forme", "base", "bien"}
_WENT = {"arrive", "tombe", "reste", "rentre", "monte", "passe", "retourne", "remonte", "casse", "ferme", "cache", "bloque", "coince", "annule"}
_OUT_TO = {"nager", "voter", "manger", "chercher", "travailler", "danser", "jouer", "marcher", "camper", "skier", "pecher", "chasser", "visiter"}  # "il a été nager"
_ADJECTIVES = {"inactive", "active", "prete", "complete", "inquiete", "secrete", "discrete", "concrete", "obsolete"}


def is_participle(w: str) -> bool:
    """French "arrêté", "arrêtées"; not "santé"."""
    m = re.fullmatch(r"(\w{2,}?)ée?s?", w)
    return bool(m) and (m[1] + "er" in prompts._freqs("fr") or m[1] + "er" in prompts._rare("fr"))


@lru_cache(maxsize=None)
def spelled(code: str) -> dict[str, tuple[str, ...]]:
    """"mere" -> ("mère",); "arrete" -> ("arrête", "arrêté"), the participle last."""
    words: dict[str, list[str]] = {}
    for w in [*prompts._word_file(f"accents_{code}.txt"), *_NEARLY_CERTAIN.get(code, "").split()]:
        words.setdefault(prompts._norm(w), []).append(w)
    return {plain: tuple(sorted(ws, key=is_participle)) for plain, ws in words.items()}


@lru_cache(maxsize=None)
def _nouns() -> dict[str, bool]:
    """French nouns and adjectives that are also a form of a verb, and if they're adjectives:
    "porte" -> False, "calme" -> True."""
    return {w.rstrip("+"): w.endswith("+") for w in prompts._word_file("nouns_fr.txt")}


def _participle(w: str) -> str | None:
    """"casse", "casser" and "prefere" -> "cassé", "préféré"."""
    if w.endswith("ée"):
        return None
    w = w[:-1] if w.endswith("er") else w
    for p in (*spelled("fr").get(prompts._norm(w), ()), w[:-1] + "é"):
        if is_participle(p) and (prompts._freqs("fr").get(p, 0.0) >= 3.0 or p in prompts._rare("fr")):
            return p
    return None


def _participles(text: str) -> str:
    def said(m: re.Match, w: str, sure: bool) -> str | None:
        """The participle meant by w, if it's sure to be one."""
        plain = prompts._norm(w)
        if plain in _NEVER or w[0].isupper() or not (new := _participle(w.lower())):
            return None
        if w.endswith("er") and plain in _nouns() or not w.endswith("er") and plain != w.lower():  # "super"; an accent is there on purpose
            return None
        certain = plain not in (_BARE if sure else _nouns()) and not (sure and _nouns().get(plain))
        return new if w.endswith("er") or certain or _OBJECT.match(text[m.end() :]) else None

    def have(m: re.Match) -> str:
        new = said(m, m[2], True)
        more = "s" if new and new.endswith("é") and re.search(r"\b(?:je|tu|il|elle|on|ils|elles|nous|vous|qui) les ", m[1] if "les " in m[1] else text[: m.end(1)][-24:], re.I) else ""
        return m[1] + new + more if new else m[0]

    def noun_has(m: re.Match) -> str:  # "le chien a mange mes chaussons", not "on va a table"
        if m[2].endswith("er") or prompts._norm(m[2]) == "cause" or not _OBJECT.match(text[m.end() :]) or prompts._norm(m[2]) in _nouns() and re.search(r"\s(?:de|d['’])", text[m.end() :][:3]):
            return m[0]
        new = said(m, m[2], False)
        return m[1] + new if new else m[0]

    def me_has(m: re.Match) -> str:  # "mon patron ma refuse mes conges", not "ferme ma porte"
        before, me, adverbs, w = m.groups()
        if re.fullmatch(r"(?:de|dans|avec|pour|sur|et|c['’]est|que|est|a|à|chez|par|sans|voir|sous) ", before, re.I) and not adverbs:
            return m[0]
        rest, start = text[m.end() :], text[: m.start()]
        # "il ma demande", but "a-t-il ma demande" and "trouves tu ma robe"
        they = before.lower() in ("il ", "elle ", "on ") and not start.endswith("-") or before.lower() == "tu " and re.search(r"(?:^|[.,!?;]\s*|\b(?:que|si|quand|et|mais|comme|pourquoi|pk) )$", start, re.I)
        if w.endswith("é"):
            new = w if is_participle(w.lower()) else None
        elif w[0] in "aeiouéèê":  # "ma aide": it would be "mon aide"
            new = _participle(w)
        else:
            sure = they or bool(adverbs) or w[0].lower() in "aeiouhéèê" or w.endswith("er") or prompts._norm(w) not in _nouns()
            new = _participle(w.lower()) if they and before.lower() == "tu " else said(m, w, True) if sure or _OBJECT.match(rest) and not re.match(r"\s+d(?:es?|u|['’])", rest) else None
        # "ta mange ?" is you, "elle ta mange" someone else
        has = "as" if before.lower() == "tu " or me.lower() == "t" and (not before or before.lower() in ("et ", "mais ", "si ", "quand ", "pk ", "pourquoi ", "tu ")) else "a"
        return f"{before}{me}'{has} {adverbs}{new}" if new else m[0]

    def be(m: re.Match) -> str:
        start, subject, it, w = m.groups()
        plain = prompts._norm(w[:-1] if w.endswith("er") else w)
        if w.endswith("er") and (prompts._norm(w) in _nouns() and prompts._norm(w) not in ("coucher", "lever") or prompts._norm(w) in _OUT_TO or prompts._freqs("en").get(w.lower(), 0.0) >= 3.8
                                 or (subject or "").lower() in ("ca", "ça", "ce", "cela", "but")) or not w.endswith("er") and plain != w.lower():
            return m[0]
        noun = plain in _nouns() and plain not in _WENT
        if plain in _ADJECTIVES or plain in _NEVER or w.endswith("er") and it.lower().startswith("c") or (
                w.endswith("e") and noun and (_nouns()[plain] or plain in _PEOPLE or it or (subject or "").lower() in ("ce", "que"))):
            return m[0]
        new = _participle(w.lower())
        she = (subject or "").lower() == "elle" or subject and re.search(r"\b(?:la|une|ma|ta|sa|cette) $", text[: m.start()], re.I)
        if re.search(r"s['’]", m[0]) and re.match(r"(?:coup|cass|lav|bross|brul|ras|epil|foul|achet|prepar|pay|command|offer|teint|dechir)", plain) and re.match(r"\s+(?:(?:les?|la|une?|des|du|deux) |l['’])\w", text[m.end() :], re.I):
            she = False  # "elle s'est coupé les cheveux"
        many = re.search(r"\b(?:sont|sommes|[ée]taient) (?:\w+ ){0,2}$", start, re.I) and new and new.endswith("é")  # "sont déjà coucher"
        return start + new + "e" * bool((she or many and (subject or "").lower() == "elles") and new.endswith("é")) + "s" * bool(many) if new and not w[0].isupper() else m[0]

    def broken(m: re.Match) -> str:
        plain = m[2].lower()
        forms = spelled("fr").get(plain, ())
        if len(forms) < 2 or plain in _nouns() and plain != "abime" or plain in _ADJECTIVES or re.search(r"\b(?:qui|que|on|il|elle|je|tu)\s$", m[1], re.I):
            return m[0]
        return m[1] + forms[-1] + "e" * (m[1].lower().startswith("une") and forms[-1].endswith("é"))

    text = _A_BROKEN.sub(broken, text)
    for pattern, put in ((_AFTER_HAVE, have), (_MA, me_has), (_AFTER_A, noun_has), (_AFTER_BE, be)):
        text = pattern.sub(put, text)
    return text


def settle(text: str, lang: str | None) -> str:
    """All that is corrected without the model: words that are surely others, accents, verbs."""
    return verbs.settle(put_in(prompts.settle(text, lang), prompts._CODES.get(lang or "", "")), lang)


def put_in(text: str, code: str) -> str:
    """"ma belle mere debarque" -> "ma belle mère débarque"."""
    if text.isupper():
        return text
    known = spelled(code)
    if code == "fr":
        text = re.sub(r"(?<!\d )\bg (?=\w+é\b)", "j'ai ", _participles(text))
        text = _AGED.sub("âgé", _CA.sub("ça", text))
    elif code == "es":
        text = _YEARS.sub(lambda m: m[0].replace("n", "ñ"), text)

    english = prompts._freqs("en") if _ENGLISH.search(text) else {}

    def word(m: re.Match) -> str:
        w = m[0]
        forms = known.get(w.lower())
        if not forms or w.lower() in english or w.lower() in prompts._SLANG or w[0].isupper() and (m.start() > 0 or w.isupper()):  # a name
            return w
        new = forms[0]
        if is_participle(new) and _PERSON.search(text[: m.start()]):  # "il m'ennuye"
            return w
        if w == "meme" and _MEME.search(text[: m.start()]) and _A_MEME.match(text, m.end()):
            return w
        if w[0].isupper() and prompts._freqs(code).get(new, 0.0) < 3.5:  # "Ester"
            return w
        if len(forms) > 1 and not _PERSON.search(before := text[: m.start()]) and not (w.lower() in _nouns() and _THE.search(before)):
            return w
        return new[0].upper() + new[1:] if w[0].isupper() else new

    return re.sub(r"(?<![\w@#/.`-])[^\W\d_]{3,}(?![\w@/`-]|\.\w)", word, text)
