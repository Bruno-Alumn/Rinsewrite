"""French verbs that surely belong to another person, or sound like another word: "tu peut" -> "tu
peux", "on c'est trompé" -> "on s'est trompé", "j'ai fais" -> "j'ai fait".

People type these all the time, since each pair sounds the same. No model needed: right after a
subject at the start of a clause, only one spelling can be right."""
from __future__ import annotations

import re

_FORMS = [w.split() for w in (  # I or you, he; I and you where they differ
    "peux peut", "veux veut", "dois doit", "sais sait", "fais fait", "dis dit", "vois voit", "viens vient", "reviens revient", "deviens devient", "tiens tient",
    "prends prend", "comprends comprend", "apprends apprend", "mets met", "crois croit", "pars part", "sors sort", "dors dort", "sens sent", "attends attend",
    "entends entend", "rends rend", "perds perd", "vends vend", "réponds répond", "reponds repond", "connais connait", "écris écrit", "ecris ecrit", "lis lit",
    "bois boit", "cours court", "reçois reçoit", "recois recoit", "finis finit", "choisis choisit", "souviens souvient", "préviens prévient", "previens previent")]
_I = {he: i for i, he in _FORMS}
_HE = {i: he for i, he in _FORMS}
_CUT = {"vien": "viens", "doi": "dois", "sai": "sais", "fai": "fais", "croi": "crois", "voi": "vois", "veu": "veux", "peu": "peux", "di": "dis", "pren": "prends", "conai": "connais", "connai": "connais"}
_MINE = {**_I, **_CUT}
_YOURS = {**_I, **_CUT, "a": "as", "à": "as", "ai": "as", "est": "es", "et": "es", "ait": "aies", "va": "vas", "vat": "vas"}
_HIS = {**_HE, **{cut: _HE[i] for cut, i in _CUT.items()}, "as": "a", "es": "est", "vas": "va", "vat": "va", "vais": "va"}
_ARE = set("sais fais connais".split())

_START = (r"(^|(?<=[,.!?;:(] )|(?<=\n)|(?:qu['’]|s['’]|(?:que|si|quand|et|mais|comme|car|donc|o[uù]|puis|alors|sinon|pourquoi|comment|dont|lorsque|puisque|oui|non|ouais|bah|ben|mdr"
          r"|ok|salut|merci|coucou|hey|dsl|pk|pcq|parce que|voil[aà]|l[aà]|mtn|maintenant|hier|demain|apr[eè]s|moi|toi|lui) ))")
_WHOM = r"((?:(?:ne|me|te|se|le|la|les|lui|leur|y|en|nous|vous) |[nmtsl]['’] ?)*)"
_VERB = re.compile(rf"(?<![\w'’-]){_START}(je|tu|il|elle|on|[cç]a|sa) {_WHOM}(et(?! (?:moi|toi|lui|elle|eux|je|tu|on|il|nous|vous|le|la|les|mon|ma|mes|ton|ta|tes|son|sa|ses)\b)|(?!et\b)[a-zà-ÿœ]+)(?![\w'’-])", re.I)
_WHAT = re.compile(r"(?<![\w'’-])((?:ce|tout ce|personne|quelqu['’]un|celui|celle) qui |^qui ){0}([a-zà-ÿœ]+)(?![\w'’-]| (?:tu|je|t['’]))".replace("{0}", _WHOM), re.I)
_SEE = r"(?:vus?|vues?|perdus?|mis|remis|pris|repris|dit|fait|refait|assis|endormie?s?|battus?|sentie?s?|servie?s?|inscrite?s?|rendus?|rendue?s?|plaint|aper[cç]ue?s?|souvenue?s?|tue?s?|permis|promis|parlé)"
_ITSELF = (r"(?:tromp|lev|couch|r[ée]veill|rencontr|retrouv|moqu|amus|disput|f[âa]ch|mari|s[ée]par|cass|install|embrass|engueul|crois|ennuy|excus|calm|[ée]nerv|inqui[ée]t|repos|d[ée]brouill|pr[ée]par|barr|pass|plant|gar"
           r"|bless|br[ûu]l|coup|lav|habill|gour|perch|clash|chauff|arr[êe]t|quitt|parl|appel|regard)e")  # "on c'est trompe"
_DONE = rf"(?:(?:pas|bien|trop|tous|toutes|tout|d[ée]j[àa]|jamais|encore|enfin|vraiment|juste|mal|même|meme) )*(?:\w{{2,}}(?:ée?s?|er)|{_ITSELF}|{_SEE})\b"
_HAVE = r"(?:ai|as|a|ont|avons|avez|avais|avait|avaient|aurais|aurait|auraient)"
_PAST = {"fais": "fait", "dis": "dit", "écris": "écrit", "ecris": "ecrit", "prit": "pris", "comprit": "compris", "apprit": "appris", "mit": "mis", "promit": "promis",
         "permit": "permis", "finit": "fini", "choisit": "choisi", "réussit": "réussi", "reussit": "reussi", "grandit": "grandi", "dormit": "dormi", "sentit": "senti",
         "servit": "servi", "eut": "eu", "voulut": "voulu", "refais": "refait", "partit": "parti", "sortit": "sorti", "réfléchit": "réfléchi", "reflechit": "reflechi",
         **dict.fromkeys(("etait", "était", "etais", "étais"), "été")}


def _or_which(m: re.Match) -> str:
    """"je pense qu'elle est", but a question at the start stays: "alors quelle est vraiment la différence", "dis quelle est leur adresse"."""
    asks = re.fullmatch("(?:alors|dis) ", m[1], re.I) and re.search(r"(?:^|[,.!?;:]\s*|\n)$", m.string[: m.start()])
    which = r" (?:est|[ée]tait|sera|soit) (?:(?:vraiment|donc|selon \w+,?|exactement|finalement) )?(?:l['’]|(?:la|le|les|ma|mon|ta|ton|sa|son|votre|notre|leur|cette|cet|ce|celle|celui)\b)"
    return m[0] if asks and re.match(which, m.string[m.end() :], re.I) else m[1] + "qu'elle"


def _done(w: str) -> str:
    """"arrete" -> "arrêté"."""
    import accents  # it imports this file
    return accents._participle(w.lower()) or w[:-1] + "é"


def _no_accent(m: re.Match) -> str:
    """"j'ai perdue mon sac" -> "j'ai perdu", but "j'ai oublie" lacks its accent: there's a verb "oublier"."""
    import prompts

    freq = prompts._bare_freqs("fr")
    return m[0] if m[1].endswith("i") and prompts._norm(m[1].split()[-1].split("'")[-1]) + "er" in freq else m[1]


_SETTLED = [(re.compile(rf"(?<![\w'’-]){a}(?![\w'’-])", re.I), b) for a, b in (
    (rf"((?:qu['’]|s['’])?(?:il|elle|on) (?:ne )?)c['’]?(est|[ée]tait)(?= {_DONE})", r"\1s'\2"),  # "on c'est trompé"
    (rf"((?:qu['’]|s['’])?(il|elle|on) (?:ne )?s['’]est (?:(?:pas|bien|trop|tous|toutes|d[ée]j[àa]|jamais|encore|enfin|vraiment|juste|mal) )*)({_ITSELF})",
     lambda m: m[1] + _done(m[3]) + "e" * (m[2].lower() == "elle" and not re.match(r" (?:(?:les?|la|une?|des|du) |l['’])", m.string[m.end() :]))),
    (rf"{_START}(je|tu) c['’]?est?(?= (?:pas|plus|jamais|rien|bien|d[ée]j[àa]|m[êe]me|que|o[uù]|comment|si|pourquoi|quand|quoi|ce)\b)", r"\1\2 sais"),  # "je c'est pas"
    (r"(je (?:ne )?(?:lui |leur |l['’]|t['’]|vous |les |y ))(?:est|es|et)(?= (?:(?:pas|bien|d[ée]j[àa]|trop|tout|jamais|rien|encore|juste) )*(?:\w{2,}é|dit|fait|mis|pris|vus?|vendu|rendu|promis|perdu|cru|lu|"
     r"r[ée]pondu|attendu|entendu|offert|ouvert|[ée]crit)\b)", r"\1ai"),  # "je lui est dit"
    (r"j['’]est(?= \w)", "j'ai"),
    (r"((?:je |tu |il |elle |on )[mts]['’])on(?= (?:fous|fout|fiche|vais|vas|va|sors|sort|occupe|souviens)\b)", r"\1en"),
    # "j'ai perdue mon portefeuille"; not "les clés que j'ai perdues", which agrees
    (r"((?<!qu['’])(?<!que )(?:j['’]ai|t['’]as|tu as|il a|elle a|on a|nous avons|vous avez|ils ont|elles ont) (?:(?:pas|bien|d[ée]j[àa]|encore|trop|m[êe]me|enfin|juste) )*\w{2,}(?:é|[^aeiouqg]u|[^aeiou]i))(?:es?|(?<=é)s)"
     r"(?= (?:mon|ma|mes|ton|ta|tes|un|une|le|la|les|des|du|notre|nos|votre|vos)\b(?! (?:mois|jour|semaine|soir|matin|ann[ée]e|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)))", _no_accent),
    (r"nous somme", "nous sommes"),
    (r"bonne (courage|app[ée]tit|anniversaire|voyage|week-?end|retour|dimanche)", r"bon \1"),  # the model's own slip, too
    (r"((?:il|elle|on|qui|[cç]a) )([mt])a(?= (?:pas|plus|jamais|rien|m[êe]me pas|d[ée]j[àa]|encore|trop|bien|tout|vraiment|juste) (?:\w{2,}(?:é|er|u|is|it)|dit|fait|mis|pris|vu)\b)", r"\1\2'a"),
    (r"((?:les|mes|tes|ses|nos|vos|leurs|ces|ils|elles)(?: \w+[sx])? )on (?=(\w{3,}er)\b(?! \w+er\b))(?:\2)", lambda m: f"{m[1]}ont {_done(m[2])}"),
    (r"(elles sont (?:(?:pas|d[ée]j[àa]|toutes|enfin|bien) )?)(parti|venu|arriv[ée]|all[ée]|rest[ée]|tomb[ée]|sorti|rentr[ée]|pass[ée]|mont[ée]|descendu|revenu|devenu|n[ée])", lambda m: f"{m[1]}{re.sub('e$', 'é', m[2])}es"),
    (r"(ils sont (?:(?:pas|d[ée]j[àa]|tous|enfin|bien) )?)(parti|venu|arriv[ée]|all[ée]|rest[ée]|tomb[ée]|sorti|rentr[ée]|pass[ée]|mont[ée]|descendu|revenu|devenu|n[ée])", lambda m: f"{m[1]}{re.sub('e$', 'é', m[2])}s"),
    (r"(elle est (?:(?:pas|d[ée]j[àa]|enfin|bien) )?)(parti|venu|sorti|descendu|revenu|devenu)", r"\1\2e"),
    (r"((?:dis|dit|disait|pense|penses|pensait|crois|croit|croyait|esp[eè]re|parce|faut|faudrait|veut|veux|voudrais|trouve|para[iî]t|s[uû]re?|jure|peur|alors|pour|avant) )quelle"
     r"(?= (?:est|[ée]tait|sera|a|va|avait|veut|peut|doit|fait|vient|vienne|soit|ait|aille|fasse|puisse|ne|n['’]\w+|m['’]\w+|t['’]\w+|me|te|se|s['’]\w+|viendrai?t?)\b(?! (?:l['’]|(?:la|le|les|ma|mon|ta|ton|sa|son|votre|notre|cette|cet|ce|tu|vous)\b)))", _or_which),
    (r"(^|(?<=[,.!?] )|(?:et|pk|pourquoi|quand|mais|que|si|comme|vu que|puisque) )ta(?= (?:pas |bien |d[ée]j[àa] )?(?:manger|dormir?|parler|trouver|acheter|regarder|appeler|oublier|gagner|payer|jouer|essayer|envoyer|demander|passer|commencer|penser|laisser|rater)\b)", r"\1t'as"),
    (r"((?:il|elle|on|qui|[cç]a) )([mt])a(?= (?:pas |bien |d[ée]j[àa] )?(?:manger|dormir?|parler|trouver|acheter|regarder|appeler|oublier|gagner|payer|jouer|essayer|envoyer|demander|passer|commencer|penser|laisser|rater|aider|donner|inviter|montrer|rappeler)\b)", r"\1\2'a"),
    (r"((?:est|es|suis|sont|sommes|[êe]tes|sera[is]?|serez|seront|[ée]ta(?:is|it|ient)|[êe]tre|soi[st]|soient|pas|plus|encore|toujours|d[ée]j[àa]|tous|toutes|maison|bureau|par|jusque|reste[sr]?) )la(?=\s*(?:$|[.!?]))", r"\1là"),
    (r"(?<!\bun )(?<!\bmon )(?<!\bton )(?<!\bson )(?<!\bl['’])ap+el[ -](moi|nous)", r"appelle-\1"),
    (r"((?:elles|filles|s(?:oe|œ)urs|copines|amies|meufs|femmes) sont (?:pas |d[ée]j[àa] |toutes |bien )?)(part|sort)it", r"\1\2ies"),
    (r"((?:sont|sommes|[êe]tes) (?:pas |d[ée]j[àa] |tous |bien )?)(part|sort)it", r"\1\2is"),
    (r"((?:suis|es|est) (?:pas |d[ée]j[àa] |bien )?)(part|sort)it", r"\1\2i"),
    (r"vous (?:faite|faîte|faisez)", "vous faites"),
    (r"vous dite(?!s)", "vous dites"),
    (r"j['’]?aurai dus?(?= (?:[mtsln]['’]\w|(?:me|te|se|le|la|les|lui|leur|vous|nous|y|en|pas) |\w{2,}(?:er|ir|oir|dre|tre|ire)\b))", "j'aurais dû"),
    (r"((?:[jtnl]['’])?(?:ai|as|a|avons|avez|ont|avais|avait|avaient|aurais|aurait|auraient|aurions|auriez) (?:pas |bien |juste |encore )?)du(?= (?:(?:[mtsln]['’]|(?:me|te|se|le|la|les|lui|leur|vous|nous|y|en) )\w+|"
     r"avoir|faire|aller|partir|venir|attendre|prendre|dire|mettre|rentrer|travailler|oublier|changer|appeler|passer|rater|payer|rester|annuler|revenir|courir|tomber|dormir|laisser|perdre|quitter|se)(?![\w-]))", r"\1dû"),
    (r"(c['’]est (?:pas )?moi qui (?:ne |l['’]|t['’]|vous |les )?)(a|as|est)", lambda m: m[1] + ("suis" if m[2].lower() == "est" else "ai")),
    (r"(c['’]est (?:pas )?toi qui (?:ne |l['’]|m['’]|les |nous )?)(a|ai|est|va|veut|peut|doit|fait|sait|dit|voit|vient)", lambda m: m[1] + _YOURS[m[2].lower()]),
    (r"((?:t['’]as|tu as|vous avez) (?:mis|rang[ée]|laiss[ée]|pos[ée]|gar[ée]|trouv[ée]|achet[ée]|pris)) ou(?= (?:les?|la|mes|tes|ma|ta|mon|ton|[çc]a)\b|\s*[?]|\s*$)", r"\1 où"),
    (rf"{_START}(ils?|elles?) (?:([mt])on|([mtl])['’]?ont)(?= (?:(?:pas|bien|d[ée]j[àa]|tous|tout|jamais|rien|m[êe]me) )*(?:dit|fait|mis|pris|vus?|rendu|promis|r[ée]pondu|offert"
     r"|(?:appel|demand|donn|invit|envoy|laiss|aid|oubli|manqu|racont|expliqu|montr|piqu|vol|refus|propos|trouv|cherch|gagn|achet|mang|bless|arnaqu)[ée]e?s?|pr[ée]venue?s?)\b)",
     lambda m: f"{m[1]}{m[2].rstrip('s')}s {m[3] or m[4]}'ont"),
    (rf"{_START}(ils?|elles?) son(?= (?:(?:pas|d[ée]j[àa]|tous|toutes|trop|tr[èe]s|bien|encore|plus|toujours) |partie?s|venue?s|arriv[ée]e?s|all[ée]e?s|l[àa]\b|en \w|chez |dans |au |aux ))",
     lambda m: f"{m[1]}{m[2].rstrip('s')}s sont"),
    (r"((?:je|tu|il|on) (?:ne )?)leurs(?= (?:ai|as|a|avais|avait|dis|dit|donne|donnes|parle|parles|demande|demandes|fais|fait|envoie|envoies)\b)", r"\1leur"),
    (r"(^|(?<=[,.!?;:] )|(?:o[uù]|comment|pourquoi|quand|pk|et|mais|sinon|combien|que|qu['’]en|quoi) )(peut|veut|sait|doit|vient|fait|dit|met|prend|voit|croit|comprend|attend|connait)[ -]tu",
     lambda m: f"{m[1]}{_I[m[2].lower()]}-tu"),
    (r"(^|(?<=[,.!?;:] )|(?:o[uù]|comment|pourquoi|quand|pk|et|mais|sinon) )(va|est|a)[ -]tu", lambda m: f"{m[1]}{_YOURS[m[2].lower()]}-tu"),
    (r"((?:sais|sait|savez|savoir|dis[ -]moi|dites[ -]moi|demand\w+)(?: pas| plus|[ -]tu|[ -]vous)?) ou(?= (?:est|sont|es)\b(?![ -]ce))", r"\1 où"),
    (r"((?:sais|sait|savez)(?: pas| plus)) ou(?= (?:il|elle|ils|elles|tu|on|c['’]est|j['’]ai)\b)", r"\1 où"),
)]


def settle(text: str, freq: dict[str, float]) -> str:
    """French text with the verbs that can only be meant one way written that way."""
    import prompts  # it imports this file

    real = lambda w: freq.get(w, 0.0) >= 2.0  # noqa: E731
    known = lambda w: w in freq or w in prompts._rare("fr") or prompts._norm(w) in prompts._unaccented("fr")  # noqa: E731

    def other(who: str, w: str) -> str | None:
        """Verb w as it goes with who, if it doesn't."""
        if who in ("je", "tu"):
            if w in (mine := _MINE if who == "je" else _YOURS):
                return mine[w]
            if len(w) > 4 and w.endswith("ait") and w not in _I and real(w) and real(w[:-1] + "s"):  # "je voulait"
                return w[:-1] + "s"
            if len(w) > 3 and not known(w) and freq.get(w + "s", 0.0) >= 3.0:  # "je rejoin"
                return w + "s"
            if who == "je" and len(w) > 4 and w.endswith("es") and real(w[:-1]) and real(w[:-2] + "er"):  # "je penses"
                return w[:-1]
            if who == "tu" and len(w) > 3 and w.endswith("e") and real(w + "s") and (real(w + "r") or w in ("appelle", "rappelle", "jette", "envoie", "essaie", "paie", "achete", "achète")):
                return w + "s"  # "tu pense"
            if len(w) > 3 and w.endswith("ra") and real(new := w + ("s" if who == "tu" else "i")):  # "quand tu sera la"
                return new
            return None
        if w in _HIS:
            return _HIS[w]
        if len(w) > 3 and not known(w) and (new := next((w + end for end in "td" if freq.get(w + end, 0.0) >= 3.0), None)):  # "on se rejoin"
            return new
        if len(w) > 4 and w.endswith("ais") and w not in _ARE and real(w) and real(w[:-1] + "t") and w not in ("jamais", "mauvais", "français", "anglais", "désormais"):  # "il voulais"
            return w[:-1] + "t"
        if len(w) > 4 and w.endswith("es") and w != "sommes" and real(w[:-1]) and real(w[:-2] + "er"):  # "on manges"
            return w[:-1]
        return w[:-1] if len(w) > 4 and w.endswith("ras") and w != "embarras" and real(w[:-1]) else None  # "on verras"

    def verb(m: re.Match) -> str:
        start, who, whom, w = m.groups()
        he = who.lower().replace("ç", "c")
        new = other("il" if he in ("sa", "ca") else he, w.lower())
        if w.lower() == "peu" and "y" in whom.lower().split():  # "il y peu"
            return m[0]
        if not new or whom.lower().strip().endswith(("me", "te", "se")) and new in ("a", "as", "est", "es") or w.isupper() and len(w) > 1 and not text.isupper():
            return m[0]
        if he in ("sa", "ca"):
            who = ("Ç" if who[0].isupper() else "ç") + "a"
        return f"{start}{who} {whom}{new}"

    def what(m: re.Match) -> str:
        new = other("il", m[3].lower())
        return f"{m[1]}{m[2]}{new}" if new else m[0]

    for wrong, right in _SETTLED:
        text = wrong.sub(lambda m: (new := right(m) if callable(right) else m.expand(right)) and (new[0].upper() + new[1:] if m[0][0].isupper() else new), text)
    text = _WHAT.sub(what, _VERB.sub(verb, text))
    text = re.sub(rf"(?<![\w'’-])((?:{_HAVE}|suis|es|est|sommes|sont|[êe]tes) (?:(?:pas|bien|d[ée]j[àa]|tout|trop|jamais|rien|encore|mal|m[êe]me) )*)(\w{{2,}})ez(?![\w'’-])",
                  lambda m: f"{m[1]}{m[2]}é" if real(m[2].lower() + "er") and m[2].lower() not in ("ch", "ass") else m[0], text, flags=re.I)  # "je suis allez"
    # after "have" only the participle can come: "j'ai fais", "elle a prit"; not "il y a dis donc"
    # nor "la soupe que j'ai était chaude"
    return re.sub(rf"(?<![\w'’-])((?:j['’]|tu |t['’]|il |elle |on |nous |vous |ils |elles )(?:(?:ne |n['’])?(?:me |te |se |les |lui |leur |nous |vous |[mtsl]['’]))?{_HAVE} (?:(?:pas|bien|d[ée]j[àa]|tout|trop|jamais|rien|encore|mal|m[êe]me) )*)"
                  rf"({'|'.join(_PAST)})(?![\w'’-])(?! donc)", lambda m: m[0] if _PAST[m[2].lower()] == "été" and re.search(r"\bqu(?:e |['’])$", text[: m.start()], re.I) else m[1] + _PAST[m[2].lower()], text, flags=re.I)
