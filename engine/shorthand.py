"""Texting shorthand, written out for the model and put back afterwards.

The model doesn't know most of it and guesses: "nbd" -> "NBA", "dw about it" -> "I talked about it",
"mtn" -> "Téléphone". So it reads "no big deal", and Light and Standard, which keep shorthand, get
"nbd" back. Polished and Formal keep the words. What the model does know (u, lol, idk, tbh, brb)
isn't here, and neither is anything with two likely meanings."""
from __future__ import annotations

import re

_I = r" (?:i|he|she|it|we|they|u|you|that|the|this|its|im|hes|shes|theyre|theres|ill|my|your|ur)\b"
_START, _END = r"(?:^|[.!?,;:]\s+)$", r"\s*(?:$|[.,!?;:)…])"
_ANY, _MORE = "", r" \w"
# (shorthand, what it means[, the text before it, the text after it[, or before, after …]]). What
# needs a place to be sure of is left alone anywhere else: "ty" may be a name, "ig" Instagram.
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
        ("tyt", "take your time"), ("irl", "in real life"), ("rn", "right now"), ("fyi", "for your information"), ("yh", "yeah"), ("wtv", "whatever"),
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
        ("tn", "tonight", r"(?<!\bin )(?<!\bfrom )(?<=\w )$", _END, r"\bwyd $", _ANY),
        ("nm", "not much", "^$", r" (?:wbu|hbu|u|you|just)\b", "^$", _END),
    ],
    "fr": [
        ("jtm", "je t'aime"), ("tfk", "tu fais quoi"), ("tfq", "tu fais quoi"), ("mtn", "maintenant"), ("mnt", "maintenant"),
        ("vrmt", "vraiment"), ("vrm", "vraiment"), ("jspr", "j'espère"), ("[aà] tte", "à tout à l'heure"), ("tte [aà] lh", "tout à l'heure"),
        ("tkt", "t'inquiète", _ANY, " pas\\b"), ("tkt", "t'inquiète pas"), ("bcp", "beaucoup"), ("dsl", "désolé"), ("rdv", "rendez-vous"), ("dvt", "devant"),
        ("tjrs", "toujours"), ("tjs", "toujours"), ("tjr", "toujours"), ("qd", "quand"), ("biz", "bisous,", _ANY, " [aà] "), ("biz", "bisous"), ("stp", "s'il te plaît"),
        ("svp", "s'il vous plaît"), ("ds", "dans"), ("pcq", "parce que"), ("pck", "parce que"), ("pk", "pourquoi"), ("pq", "pourquoi"),
        ("pkoi", "pourquoi"), ("slt", "salut"), ("cc", "coucou", "^$", _ANY), ("bjr", "bonjour"), ("bsr", "bonsoir"), ("tlm", "tout le monde"),
        ("ajd", "aujourd'hui"), ("auj", "aujourd'hui"), ("ojd", "aujourd'hui"), ("msg", "message"), ("jpp", "j'en peux plus"),
        ("jsp", "je sais pas"), ("qqn", "quelqu'un"), ("qqch", "quelque chose"), ("qqc", "quelque chose"), ("jms", "jamais"),
        ("tps", "temps"), ("lgtps", "longtemps"), ("pdt", "pendant"),
        ("pr", "pour", _ANY, r" (?:le|la|les|une?|ce|cet|cette|demain|toi|moi|lui|nous|vous|eux|mon|ma|mes|ton|ta|tes|son|sa|ses|que|pas|aller|faire|te|me|se|y|rien)\b| l['’]"),
        ("dc", "donc", _START, _MORE, _ANY, r" (?:je|tu|on|il|elle|ils|elles|nous|vous)\b| [cjt]['’]"),
        ("cv", "ça va", "^$", r" (?:et|toi|vous|bien|mieux|pas|merci|la famille|les)\b", "^$", _END, r"\b(?:slt|yo|bjr|bsr|hey|cc|oui|salut|merci|wesh|coucou|bonjour) $", _ANY),
        ("we", "week-end", r"\b(?:ce|le|du|au|un|bon|les) $", _ANY),
        ("pb", "problème", r"\b(?:de|un|le|du|mon|ton|son|gros|aucun|petit) $", _ANY),
        ("dac", "d'accord", _START, _ANY),
    ],
    "es": [
        ("ntp", "no te preocupes"), ("tqm", "te quiero mucho"), ("tkm", "te quiero mucho"), ("tmb", "también"), ("tb", "también"), ("tbn", "también"),
        *(row for x in ("xq", "pq") for row in ((x, "por qué", r"(?:^|¿|\b(?:s[eé]|di|sabes|sabe|dime) )$", _ANY, _ANY, r"\s*\?", r"[.!?,]\s+$", r"[^.!]*\?"), (x, "porque"))),
        ("xfa", "por favor"), ("xfis", "por favor"), ("grax", "gracias"), ("grx", "gracias"), ("bn", "bien"), ("mñn", "mañana"),
        ("msj", "mensaje"), ("msjs", "mensajes"), ("salu2", "saludos"), ("npi", "no tengo ni idea"), ("vdd", "verdad"), ("bss", "besos"), ("nmms", "no mames"),
        ("dnd", "dónde", r"(?:^|¿|^(?:de|a|por) |\b(?:s[eé]|sabes|dime) )$", _ANY), ("dnd", "donde"),
        ("cdo", "cuándo", "(?:^|¿)$", r"[^,]*\?| \w+s\s*$", r"\b(?:s[eé]|sabes|dime) $", _ANY), ("cdo", "cuando"),
        ("tp", "tampoco", "(?:^|\\b(?:yo|t[uú]|[eé]l) )$", _MORE, _ANY, _END), ("tpc", "tampoco"),
        ("ns", "no sé", _START, _ANY, r"\b(?:yo|pues) $", _ANY, _ANY, _END),
        ("toy", "estoy", r"(?<!\bun )(?<!\bel )$", r" (?:en|aqu[ií]|bien|mal|muy|ya|cansad[oa]|hart[oa]|\w+[aei]ndo)\b"),
    ],
}
_NAMES = {"pq", "np", "ty", "gn", "gm", "dw", "ig", "fr", "fs", "sm", "tn", "nm", "cc", "pr", "dc", "cv", "we", "pb", "ds", "tp", "ns", "bn", "tb", "att", "icl"}  # in capitals, something else
_STAYS = {"fyi": "FYI"}  # fine in polished writing too
MEANS = {code: {short: words for short, words, *_ in reversed(rows)} for code, rows in _ROWS.items()}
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
        new = _STAYS[typed.lower()] if grammar >= 3 else typed
        starts = not re.search(r"[^\s¿¡\"“(]", re.split(r"[.!?…]\s", out[: m.start()])[-1])
        if new.islower() and starts and m[0][0].isupper() and (grammar > 1 or words[0] != "i"):
            new = new[0].upper() + new[1:]
        back[m.start()] = (m.end(), new + " " * (m[0][-1] in "'’"))
    for start, (end, new) in sorted(back.items(), reverse=True):
        out = out[:start] + new + out[end:]
    return out
