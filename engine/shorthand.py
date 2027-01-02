"""Texting shorthand, written out for the model and put back afterwards.

The model doesn't know most of it and guesses: "nbd" -> "NBA", "dw about it" -> "I talked about it",
"mtn" -> "Téléphone". So it reads "no big deal", and Light and Standard, which keep shorthand, get
"nbd" back. Polished and Formal keep the words. What the model does know (u, lol, idk, tbh, brb)
isn't here, and neither is anything with two likely meanings."""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_I = r" (?:i|he|she|it|we|they|u|you|that|the|this|its|im|hes|shes|theyre|theres|ill|my|your|ur)\b"
_START, _END = r"(?:^|[.!?,;:]\s+)$", r"\s*(?:$|[.,!?;:)…])"
_ANY, _MORE = "", r" \w"
# (shorthand, what it means[, the text before it, the text after it[, or before, after …]]). What
# needs a place to be sure of is left alone anywhere else: "ty" may be a name, "ig" Instagram.
_DAYS = {"mon": "monday", "tue": "tuesday", "tues": "tuesday", "wed": "wednesday", "weds": "wednesday", "thu": "thursday", "thur": "thursday",
         "thurs": "thursday", "fri": "friday", "sat": "saturday", "sun": "sunday"}
_SPACED = {"ya": "y a", "yavait": "y avait", "yaura": "y aura", "yen a": "y en a"}
_ROWS = {
    "en": [
        ("hmu", "hit me up"), ("wyd", "what are you doing"), ("wya", "where are you"), ("wru", "where are you"), ("hru", "how are you"),
        ("ily", "i love you"), ("ilysm", "i love you so much"), ("jk", "just kidding"), ("wbu", "what about you"), ("hbu", "how about you"),
        ("nbd", "no big deal"), ("otw", "on the way"), ("omw", "on my way"), ("hbd", "happy birthday"), ("icymi", "in case you missed it"),
        ("istg", "i swear to god"), ("tbf", "to be fair"), ("icl", "i can't lie"),
        ("imo", "in my opinion"), ("imho", "in my humble opinion"), ("afaik", "as far as i know"), ("iirc", "if i remember correctly"),
        *(row for g in ("gtg", "g2g") for row in ((g, "have to go", r"\b(?:i|we|u|you|they) $", _ANY), (g, "got to go", r"\w['’]?ve $", _ANY), (g, "i have to go"))),
        ("ttyl", "talk to you later"), ("ttys", "talk to you soon"), ("cya", "see you"), ("lmk", "let me know"),
        ("nvm", "never mind"), ("wdym", "what do you mean"), ("idc", "i don't care"), ("idts", "i don't think", _ANY, _I),
        ("idts", "i don't think so"), ("ikr", "i know, right"), ("iykyk", "if you know, you know"), ("tysm", "thank you so much"),
        ("tyt", "take your time"), ("irl", "in real life"), ("rn", "right now", r"(?<!\b(?:an|as) )(?<!\ba )(?<!\bthe )(?<!\bregistered )$", _ANY), ("fyi", "for your information"), ("yh", "yeah"), ("wtv", "whatever"),
        ("np", "no problem", _START, _ANY, _ANY, _END),
        ("ty", "thank you", _START, r" (?:for|so|very|again|see|i|im|ill|u|you|bro|man|dude|guys|all|everyone|love|and|that|both|sir|babe)\b", _START, _END,
         r"\b(?:ok|okay|no|good|cool|nice|fine|sure|yeah|yes|great|perfect|awesome|lovely|do) $", _ANY),
        ("gn", "good night", _START, _MORE, _ANY, _END),
        ("gm", "good morning", _START, r" (?:everyone|everybody|all|guys|team|babe|baby|love|beautiful|bro|man|friends?|how|hows|hope|did|have|my|to|sunshine)\b", "^$", _END),
        ("dw", "don't worry", _START, _ANY, _ANY, r" about\b", _ANY, _END),
        ("ig", "i guess", _START, _I, r"(?<!\b(?:my|ur|on|to|an|in|of) )(?<!\b(?:the|his|her|our|via|new|and|for) )(?<!\b(?:your|from) )(?<!\binsta )(?<!\btheir )(?<=\w )$", _END),
        ("fr", "for real", _ANY, r" tho\b", r"\w $", _END),
        ("fs", "for sure", r"(?:^|\w )$", _END),
        ("sm", "so much", r"\b(?:you|u|her|him|them|hun|it|this|that|thanks) $", _ANY),
        ("tn", "tonight", r"(?<!\bin )(?<!\bfrom )(?<!\b(?:going|drive) to )(?<!\bmoving to )(?<!\bdriving to )(?<!\b(?:move|trip|back) to )(?<!\bmoved to )(?<!\bnear )(?<!ville )(?<!\bmemphis )(?<=\w )$", _END, r"\bwyd $", _ANY),
        ("nm", "not much", "^$", r" (?:wbu|hbu|u|you|just)\b", "^$", _END),
        *((short, day, (r"(?:(?<!ed )" if short == "sun" else "(?:") + r"\bby|\b(?:on|next|last|until|till|every|since|free|busy|dinner|lunch|brunch|drinks|party)) $", _ANY if short not in ("sat", "sun", "wed") else r"\s*(?:$|[.,!?;:)]|(?:night|morning|evening|afternoon|at|if|for|and|or|then|\d)\b)", r"\bthis $", _END, r"\bthis $",
           r" (?:night|morning|evening|afternoon|at|if|for|and|or|then|\d)\b",
           # "bring anything sat", not "he sat" or "the cat sat"
           r"\w \w+ (?<!\bi )(?<!\b(?:he|we|it|so) )(?<!\b(?:she|you|who|and|had|all|mom|dad) )(?<!\b(?:they|that|just|then) )(?<!\bever )(?<!\bthere )(?<!\b(?:my|an) \w{3} )(?<!\b(?:the|his|her|our) \w{3} )"
           r"(?<!\b(?:the|his|her|our) \w{4} )(?<!\b(?:the|his|her|our) \w{5} )$" if short not in ("mon", "sat", "sun", "wed") else "$^", _END) for short, day in _DAYS.items()),
    ],
    "fr": [
        ("jtm", "je t'aime"), ("tfk", "tu fais quoi"), ("tfq", "tu fais quoi"), ("mtn", "maintenant"), ("mnt", "maintenant"),
        ("vrmt", "vraiment"), ("vrm", "vraiment"), ("jspr", "j'espère"), ("[aà] tte", "à tout à l'heure"), ("tte [aà] lh", "tout à l'heure"),
        ("tkt", "t'inquiète", _ANY, " pas\\b"), ("tkt", "t'inquiète pas"), ("bcp", "beaucoup"), ("dsl", "désolé"), ("rdv", "rendez-vous"), ("dvt", "devant"),
        ("tjrs", "toujours"), ("tjs", "toujours"), ("tjr", "toujours"), ("qd", "quand"), ("biz", "bisous,", _ANY, " [aà] "), ("biz", "bisous"), ("stp", "s'il te plaît"),
        ("svp", "s'il vous plaît"), ("ds", "dans", r"(?<!\b(?:un|ma|la|le|du|de) )(?<!\b(?:une|des|mon|ton|les|mes) )(?<!\bnintendo )$", _ANY, r"\b(?:les|le|la|de) $", r" (?:le|la|les|mon|ma|mes|ton|ta|tes|son|sa|ses|ce|cette|nos|vos|notre|votre|leurs?)\b| l['’]"), ("pcq", "parce que"), ("pck", "parce que"), ("pk", "pourquoi"), ("pq", "pourquoi", r"(?<!\b(?:du|de|le|un) )$", _ANY),
        ("pkoi", "pourquoi"), ("slt", "salut"), ("cc", "coucou", "^$", _ANY), ("bjr", "bonjour"), ("bsr", "bonsoir"), ("tlm", "tout le monde"),
        ("ajd", "aujourd'hui"), ("auj", "aujourd'hui"), ("ojd", "aujourd'hui"), ("msg", "message"), ("jpp", "j'en peux plus"),
        ("jsp", "je sais pas"), ("qqn", "quelqu'un"), ("qqch", "quelque chose"), ("qqc", "quelque chose"), ("jms", "jamais"),
        ("tps", "temps"), ("lgtps", "longtemps"), ("pdt", "pendant"),
        ("pr", "pour", _ANY, r" (?:le|la|les|une?|ce|cet|cette|demain|toi|moi|lui|nous|vous|eux|mon|ma|mes|ton|ta|tes|son|sa|ses|que|pas|aller|faire|te|me|se|y|rien)\b| l['’]"),
        ("dc", "donc", _START, _MORE, _ANY, r" (?:je|tu|on|il|elle|ils|elles|nous|vous)\b| [cjt]['’]"),
        ("cv", "ça va", "^$", r" (?:et|toi|vous|bien|mieux|pas|merci|la famille|les)\b", "^$", _END, r"\b(?:slt|yo|bjr|bsr|hey|cc|oui|salut|merci|wesh|coucou|bonjour) $", _ANY),
        ("we", "week-end", r"\b(?:ce|le|du|au|un|bon|les) $", _ANY),
        ("pb", "problème", r"\b(?:de|un|le|du|mon|ton|son|gros|aucun|petit) $", _ANY),
        ("vs", "vous", _ANY, r" (?:\w{2,}ez|[êe]tes|faites|dites)\b"),
        ("dac", "d'accord", _START, _ANY), ("dab", "d'habitude", r"\bcomme $", _ANY), ("dhab", "d'habitude"),
        # Not shorthand, but without its "il" the model reads "y a plus de lait" as "et à plus du lait".
        *((said, "il " + _SPACED.get(said, said), r"(?:^|[.!?,;:]\s*|\b(?:si|mais|et|quand|car|donc|là|ici|où|comme|puis|sinon|alors|encore|ouais|non|oui) )$",
           r" (?:plus|pas|rien|trop|une?|des|du|de|quoi|personne|moyen|encore|toujours|que|jamais|beaucoup|bcp|d[ée]j[àa]|vraiment|tellement|deux|quelqu\w*|\d)\b| [dqt]['’]" if said == "ya" else " ")
          for said in ("y a", "y avait", "y aura", "y aurait", "y en a", "y en avait", *_SPACED)),
    ],
    "es": [
        ("ntp", "no te preocupes"), ("tqm", "te quiero mucho"), ("tkm", "te quiero mucho"), ("tmb", "también"), ("tb", "también", r"(?<!\d )(?<!\d)$", _ANY), ("tbn", "también"),
        *(row for x in ("xq", "pq") for row in ((x, "por qué", r"(?:^|¿|\b(?:s[eé]|di|sabes|sabe|dime) )$", _ANY, _ANY, r"\s*\?", r"[.!?,]\s+$", r"[^.!]*\?"), (x, "porque"))),
        ("xfa", "por favor"), ("xfis", "por favor"), ("grax", "gracias"), ("grx", "gracias"), ("bn", "bien"), ("mñn", "mañana"),
        ("msj", "mensaje"), ("msjs", "mensajes"), ("salu2", "saludos"), ("npi", "no tengo ni idea"), ("vdd", "verdad"), ("bss", "besos"), ("nmms", "no mames"),
        ("dnd", "dónde", r"(?:^|¿|^(?:de|a|por) |\b(?:s[eé]|sabes|dime) )$", _ANY), ("dnd", "donde"),
        ("cdo", "cuándo", "(?:^|¿)$", r"[^,]*\?| \w+s\s*$", r"\b(?:s[eé]|sabes|dime) $", _ANY), ("cdo", "cuando"),
        ("tp", "tampoco", "(?:^|\\b(?:yo|t[uú]|[eé]l) )$", _MORE, _ANY, _END), ("tpc", "tampoco"),
        ("ns", "no sé", _START, _ANY, r"\b(?:yo|pues) $", _ANY, _ANY, _END),
        ("q", "qué", r"(?:^|[.!?,;:¿]\s*|\b(?:tons|entonces|bueno|oye|pues|y|pero) )$", r" (?:hacemos|haces|onda|hora es)\b"),
        ("tons", "entonces", _START, _MORE), ("pal", "para el", _ANY, _MORE),
        ("toy", "estoy", r"(?<!\bun )(?<!\bel )$", r" (?:en|aqu[ií]|bien|mal|muy|ya|cansad[oa]|hart[oa]|\w+[aei]ndo)\b"),
    ],
}
_NAMES = {"pq", "np", "ty", "gn", "gm", "dw", "ig", "fr", "fs", "sm", "tn", "nm", "cc", "pr", "dc", "cv", "we", "pb", "ds", "tp", "ns", "bn", "tb", "att", "icl", "vs"}  # in capitals, something else
_STAYS = {"fyi": "FYI"}  # fine in polished writing too
MEANS = {code: {short: words for short, words, *_ in reversed(rows)} for code, rows in _ROWS.items()}
MEANS["en"] = {short: words for short, words in MEANS["en"].items() if short not in _DAYS}  # "sat" is also a word
del MEANS["es"]["q"]  # mostly "que"
MEANS["fr"] |= {"ptdr": "", "mdr": "", "wsh": "", "oklm": ""}
MEANS["en"] |= {"smh": "", "tbh": "to be honest", "brb": "be right back", "ngl": "not going to lie", "idk": "I don't know", "ofc": "of course"}
MEANS["es"] |= {"porfa": "por favor", "finde": "fin de semana", "nomas": "no más"}
SURE = {code: {short for short, _, *where in rows if not where} | {s for s in MEANS[code] if s not in {r[0] for r in rows}} for code, rows in _ROWS.items()}


def _said(words: str) -> re.Pattern:
    """words as the model may have written them: "je t'aime", "Je t’aime", "parce qu'"."""
    said = r"[\s,]+".join(re.findall(r"[^\s,]+", words))
    for letter, forms in (("'", "['’]"), ("à", "[aà]"), ("á", "[aá]"), ("ó", "[oó]"), ("î", "[iî]"), ("é", "[eé]")):
        said = said.replace(letter, forms)
    if words.startswith("t'inquiète"):
        said = r"(?:ne )?t['’]inqui[eè]tes?" + r"(?: pas\b)?" * words.endswith("pas")
    elif words == "parce que":
        return re.compile(r"\bparce qu(?:e\b|['’])", re.I)
    elif words in ("s'il te plaît", "s'il vous plaît"):
        said = r"s['’]il (?:te|vous) pla[iî]t"
    elif words == "je sais pas":
        said = r"je (?:ne )?sais pas"
    elif words == "j'en peux plus":
        said = r"j(?:e n)?['’]en peux plus"
    elif words in ("porque", "por qué"):
        said = r"por ?qu[eé]"
    return re.compile(rf"(?<![\w'’]){said}(?!\w)", re.I)


def _places(where: list[str]) -> list[tuple[re.Pattern, re.Pattern]]:
    return [(re.compile(before, re.I), re.compile(after, re.I)) for before, after in zip(where[::2], where[1::2])]


_TABLE = {code: [(short, words, re.compile(rf"(?<![\w'’@#/&.-]){short}(?![\w'’@/&-])", re.I), _places(where)) for short, words, *where in rows]
          for code, rows in _ROWS.items()}


def write_out(text: str, code: str) -> tuple[str, list[tuple]]:
    """(text with shorthand written out, what put_back needs)."""
    found: list[tuple[int, int, str]] = []
    for short, words, pattern, places in _TABLE.get(code, ()):
        for m in pattern.finditer(text):
            if short in _NAMES and m[0].isupper() and not text.isupper():
                continue
            if places and not any(before.search(text[: m.start()]) and after.match(text, m.end()) for before, after in places):
                continue
            if not any(start < m.end() and m.start() < end for start, end, _ in found):
                found.append((m.start(), m.end(), words))
    out, last, used = "", 0, []
    for start, end, words in sorted(found):
        out += text[last:start]
        said = _said(words)
        used.append((text[start:end], words, said, len(said.findall(out))))
        out += words[0].upper() + words[1:] if text[start].isupper() else words
        last = end
        if words == "parce que" and re.match(r" (?:ils?|elles?|on)\b", text[end:]):
            out, last = out[:-1] + "'", end + 1
    return out + text[last:], used


def put_back(out: str, used: list[tuple], grammar: int) -> str:
    """out with the shorthand as it was typed, at the grammar steps that keep it."""
    back = {}
    for typed, words, said, nth in used:
        if grammar >= 3 and typed.lower() not in _STAYS:
            continue
        there = list(said.finditer(out))
        if not there:
            continue  # said another way, which is fine too
        m = there[min(nth, len(there) - 1)]
        new = _STAYS[typed.lower()] if grammar >= 3 else _SPACED.get(typed.lower(), typed)
        starts = not re.search(r"[^\s¿¡\"“(]", re.split(r"[.!?…]\s", out[: m.start()])[-1])
        if new.islower() and starts and m[0][0].isupper() and (grammar > 1 or words[0] != "i"):
            new = new[0].upper() + new[1:]
        back[m.start()] = (m.end(), new + " " * (m[0][-1] in "'’"))
    for start, (end, new) in sorted(back.items(), reverse=True):
        out = out[:start] + new + out[end:]
    return out


# What the model knows but writes out where the writer didn't: at Light and Standard it stays as typed.
_OUT = {
    "en": """u:you ur:your|you're|you are r:are pls:please plz:please thx:thanks|thank you thnx:thanks tmrw:tomorrow tmr:tomorrow tmw:tomorrow yday:yesterday
        bc:because cuz:because coz:because idk:i don't know|i do not know tbh:to be honest btw:by the way ngl:not going to lie|not gonna lie ofc:of course
        brb:be right back asap:as soon as possible nah:no|not nope:no yeah:yes yea:yes yep:yes gonna:going to wanna:want to|want a gotta:got to|have to|have got to
        kinda:kind of sorta:sort of lemme:let me gimme:give me dunno:don't know|do not know tho:though sry:sorry ppl:people prob:probably probs:probably
        bday:birthday bf:boyfriend gf:girlfriend msg:message pic:picture|photo pics:pictures|photos fave:favorite|favourite def:definitely w:with ok:okay
        doc:document docs:documents nite:night tonite:tonight thru:through min:minutes|minute mins:minutes hr:hour hrs:hours sec:second secs:seconds wk:week wks:weeks
        yo:hey|i abt:about uni:university convo:conversation vibes:atmosphere""",
    "es": """q:que|qué k:que|qué x:por porfa:por favor porfis:por favor finde:fin de semana fds:fin de semana profe:profesor|profesora profes:profesores compu:computadora|ordenador|computador
        tele:televisión peli:película pelis:películas cumple:cumpleaños uni:universidad bici:bicicleta boli:bolígrafo insti:instituto cole:colegio|escuela super:supermercado
        pa:para d:de mail:correo|correo electrónico min:minutos""",
    "fr": """ordi:ordinateur resto:restaurant restos:restaurants aprem:après-midi appart:appartement dispo:disponible mail:e-mail|courriel|email mails:e-mails|courriels coloc:colocataire
        ciné:cinéma cine:cinéma ouais:oui ouep:oui nan:non tel:téléphone petit-dej:petit-déjeuner info:information infos:informations fac:université boulot:travail taf:travail
        doc:document docs:documents bus:autobus moto:motocyclette pcq:parce que week-end:fin de semaine min:minutes""",
}
KNOWN = {code: {pair.split(":")[0]: pair.split(":")[1].split("|") for pair in re.split(r"\s+(?=[^\s:|]+:)", rows.strip())} for code, rows in _OUT.items()}
_NUMBERS = {"en": "one two three four five six seven eight nine ten eleven twelve", "es": "uno dos tres cuatro cinco seis siete ocho nueve diez once doce",
            "fr": "un deux trois quatre cinq six sept huit neuf dix onze douze"}
_ENDS = {"re": ["are"], "s": ["is", "has"], "ll": ["will"], "ve": ["have"], "m": ["am"], "d": ["would", "had"]}
_TOKEN = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*")


def _plain(w: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", w.lower().replace("’", "'")) if unicodedata.category(c) != "Mn")


def _long_forms(w: str, code: str) -> list[list[str]]:
    """The other ways the model may write w: "ur" -> your, you're; "2" -> two; "what's" -> what is; "t'as" -> tu as."""
    forms = [m.split() for m in KNOWN[code].get(w, ())]
    if w.isdigit() and 0 < int(w) <= 12:
        forms.append([_NUMBERS[code].split()[int(w) - 1]])
    head, elided, end = w.partition("'")
    if code == "en" and elided:
        forms += [["can", "not"], ["cannot"]] if w == "can't" else [["will", "not"]] if w == "won't" else [[head[:-1], "not"]] if end == "t" and head.endswith("n") else [[head, x] for x in _ENDS.get(end, ())]
    if code == "fr" and elided and head == "t" and end in ("es", "as", "avais", "etais", "auras", "aurais"):
        forms.append(["tu", end])
    return [[_plain(x) for x in f] for f in forms]


def as_typed(src: str, out: str, code: str) -> str:
    """out, with the shorthand, contractions and numbers of src that the model wrote out as they were typed."""
    if code not in KNOWN:
        return out
    a, b = list(_TOKEN.finditer(src)), list(_TOKEN.finditer(out))
    xs, ys = [_plain(m[0]) for m in a], [_plain(m[0]) for m in b]
    back: list[tuple[int, int, str]] = []
    for op, i, i2, j, j2 in SequenceMatcher(None, xs, ys, autojunk=False).get_opcodes():
        if op != "replace":
            continue
        at = j
        if i2 - i == 2 and code == "en" and xs[i:i2] == ["r", "u"] and "you are" in " ".join(ys[j:j2]):  # "where r u"
            k = next((k for k in range(j, j2) if ys[k : k + 2] == ["you", "are"]), None)
            if k is None:  # "you aren't"
                continue
            back.append((b[k].start(), b[k + 1].end(), src[a[i].start() : a[i + 1].end()]))
            continue
        for n in range(i, i2):
            forms = _long_forms(xs[n], code)
            found = next(((k, len(f)) for k in range(at, j2) for f in forms if ys[k : k + len(f)] == f and k + len(f) <= j2 + 1), None)
            if not found or xs[n] == "yo" and found[0]:
                continue
            k, size = found
            new = a[n][0]
            if b[k][0][0].isupper() and new.islower() and (ys[k] != "i" or not re.search(r"[^\s¿¡\"“(]", re.split(r"[.!?…]\s", out[: b[k].start()])[-1])):
                new = new[0].upper() + new[1:]
            back.append((b[k].start(), b[k + size - 1].end(), new))
            at = k + size
    for start, end, new in reversed(back):
        out = out[:start] + new + out[end:]
    return out
