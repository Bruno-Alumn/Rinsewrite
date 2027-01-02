"""Keeps what isn't prose exactly as typed: links, emails, handles, code, list markers, smileys, emoji,
and the words on the writer's own list.

The model rewrites whatever it sees, so it "fixes" links and email addresses into ones that
don't exist. mask() swaps each for a short stand-in the model copies reliably (https://a1.com,
a2@a.com, @a3), and unmask() puts the originals back. Plain text rules only, no model.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from difflib import SequenceMatcher

# Words in another alphabet, which the model leaves out or translates: "他 said hi". Those that are
# written without spaces may stand next to ours, and to digits: "hello你好", "10月5日". Those stay with them, as
# the model can't copy a stand-in in the middle of a word. Not the ฿ of "฿250", nor a lone "Ω".
_CLOSE = "\u0e00-\u0e3e\u0e40-\u0eff\u1100-\u11ff\u3041-\u30ff\u3400-\u9fff\uac00-\ud7af"
_APART = "\u0370-\u052f\u0590-\u0dff\u10a0-\u10ff"
_JOINED = r"(?:[^\W_]|(?<=\d)[.,:/-](?=\d))"
_SCRIPT = rf"""(?:(?<![^\W_])[$€£¥₩]?{_JOINED}{{0,40}}[{_CLOSE}]|[{_CLOSE}]|(?<![^\W_])(?![\u0370-\u03ff](?![{_APART}]))[{_APART}](?=[{_APART}]*(?![^\W_{_APART}])))
    (?:[{_CLOSE}{_APART}]|(?<=[{_CLOSE}]){_JOINED}+|\s+{_JOINED}{{0,40}}[{_CLOSE}]|\s+(?=[{_APART}]))*""".replace("\n    ", "")
# Smileys: the model breaks some ("ok <3" -> "OK, 3.") and leaves others out.
_FACE = r"(?<!\w)(?:>?[:;]['’]?-?(?:[()/|]+|\*(?!\*)|[DPpOo3]+)|=['’]?-?[()D]+|(?:</?3+)+|\(:(?![:)])|[xX]D+)(?![\w:])"
# ^_^, >_<, T_T, ( ͡° ͜ʖ ͡°), ¯\_(ツ)_/¯, ಠ_ಠ, (╯°□°)╯︵ ┻━┻. Not "(ドイツ)", nor "( ° )".
_KAOMOJI = r"""(?<!\S)(?:\\?\(?(?:\^[_o.]*\^|-_+-|>[_.]+<|;_+;|T_+T|[oO0]_+[oO0]|[xX]_+[xX]|[uU]_+[uU])\)?/?(?![^\s.,!?…])
    |[^\s()\w]{0,3}\((?=[^()\n]{0,24}[ಠ‿ᴥʖ◕•°´｡˘¬﹏╥⊙▽])(?=\s*[^\s()][^()\n]*[^\s()])[^()\nA-Za-z0-9]{2,24}\)(?:[^\s\w.,!?…]|[งづっノﾉ]){0,4}(?!\S)
    |[^\s()A-Za-z0-9]{0,4}\(ツ\)[^\s()A-Za-z0-9.,!?…]{0,4}(?!\S)
    |(?=\S*[ಠ‿ᴥ╯︵┻ʖ◕づง])(?=\S*[_°¯‿ᴥ╯︵┻◕(])\S+)""".replace("\n    ", "")

# The limits are there for a key of 20,000 letters, which would take half a minute without them.
_TOKEN = re.compile(
    r"""
      (?P<code>`[^`\n]+`)
    | (?P<link>\b(?i:https?|ftp|file)://[^\s<>"“”]+ | \b(?i:www)\.[^\s<>"“”]+)
    | (?P<mail>(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+)
    | (?P<tag>(?<![\w&/])[@\#](?=\w*[^\W\d])\w(?:[\w.-]*\w)?)
    | (?P<domain>\b[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){0,9}
        (?:\.(?:com|org|net|io|dev|co|edu|gov)(?:\.[a-z]{2})?(?![\w@-])(?:/[^\s<>"“”]*)? | \.(?:fr|eu|uk|ai|app|xyz|tv)(?![\w@-])(?:/[^\s<>"“”]*)? | \.es(?=\s*(?:$|[,.!?;:)])) | \.[a-z]{2,6}/[^\s<>"“”]+))
    | (?P<path>(?<![\w.~/])(?:~|\.{1,2})?/(?:[\w.@+-]+/)*[\w.@+-]*\w/?
        | \b\w[\w./-]{0,300}\.(?:swift|py|js|ts|tsx|jsx|json|md|txt|pdf|docx?|xlsx?|pptx?|csv|png|jpe?g|gif|mov|mp[34]|zip|dmg|html?|css|sh|ya?ml)\b)
    | (?P<long>[^\W\d_]{41,})
    | (?P<version>\bv\d+(?:\.\d+)+\b)
    | (?P<login>\b[A-Za-z]{3,}\d{3,}\b)
    | (?P<script>SCRIPT)
    | (?P<name>\b[a-z]{2}[a-z0-9]*(?:[A-Z][a-z0-9]{2,})+\b(?:\(\))? | \b[A-Za-z]\w*_\w+\b(?:\(\))? | \b[A-Za-z]\w+\(\))
    """.replace("SCRIPT", _SCRIPT.replace(" ", r"\ ")),
    re.X,
)
_FACE_ONLY = re.compile(_FACE)
_TRAILING = ".,;:!?'\"”’»"
STAND_IN = re.compile(r"https://a\d+\.com|\ba\d+@a\.com|[@#]a\d+\b|`a\d+`")
_INTACT = re.compile(rf"(?<![\w/@.])(?:{STAND_IN.pattern})(?![\w/@#=&-]|[.?]\w)")


def _trim(token: str) -> str:
    """Leaves out the sentence's own punctuation after a link: "(see x.com/a)." -> x.com/a"""
    while token:
        if token[-1] in _TRAILING:
            token = token[:-1]
        elif token[-1] in ")]}" and token.count(token[-1]) > token.count("([{"[")]}".index(token[-1])]):
            token = token[:-1]
        else:
            break
    return token


_XD_IS_A_NAME = re.compile(r"\b(?:an?|the|this|in|on|with|for|from|adobe|figma|or|el|la|una?|en|con|de|para|les?|une|du|dans|avec|sur|pour)\s+$", re.I)


def _smileys(text: str) -> dict[int, int]:
    """Where the smileys in the text are, {start: end}. A bracket that belongs to the text isn't part of one: "(see you :))",
    "(see pic :) and new shoes". Nor is Adobe XD one, or the end of "*Rappel :*"."""
    found = list(_FACE_ONLY.finditer(text))
    if not found:
        return {}
    apart = _FACE_ONLY.sub(lambda m: " " * len(m[0]), text)
    open_ = [0, *itertools.accumulate((c == "(") - (c == ")") for c in apart)]
    stars = [0, *itertools.accumulate(c == "*" for c in apart)]
    out = {}
    for m in found:
        start, end = m.span()
        if m[0][-1] == ")" and open_[start] > 0:
            if m[0].endswith("))"):
                end -= 1
            elif open_[-1] > 0:
                continue
        if m[0][-1] == "*" and stars[start] % 2 or m[0] == "XD" and _XD_IS_A_NAME.search(text[max(0, start - 12) : start]):
            continue
        out[start] = end
    return out


def mask(text: str, words: list[str] | tuple = ()) -> tuple[str, dict[str, str]]:
    """(text with stand-ins, {stand-in: original}).
    `words` are kept too, in any capitals, and come back spelled as they are on the list."""
    found = []  # (start, end, kind, what to put back)
    for m in _TOKEN.finditer(text):
        token = m.group(0) if m.lastgroup in ("code", "tag") else _trim(m.group(0))
        if token:
            found.append((m.start(), m.start() + len(token), m.lastgroup, token))
    if words:
        own = _own_words(text, words, found)  # a word that is a whole link or file name ("Next.js") replaces it
        found = sorted([f for f in found if not any(s <= f[0] and f[1] <= e for s, e, *_ in own)] + own)
    # Not the number of something typed that looks like a stand-in ("#a1", "A1 paper").
    typed = {int(n[:9]) for n in re.findall(r"\ba(\d+)", text, re.I)}
    numbers = (n for n in itertools.count(1) if n not in typed)
    kept: dict[str, str] = {}
    out, end = [], 0
    for start, stop, kind, token in found:
        n = next(numbers)
        stand_in = {"mail": f"a{n}@a.com", "tag": f"{token[0]}a{n}",
                    "link": f"https://a{n}.com", "domain": f"https://a{n}.com"}.get(kind, f"`a{n}`")
        kept[stand_in] = token
        out += [text[end:start], stand_in]
        end = stop
    return "".join(out) + text[end:], kept


def _own_words(text: str, words: list[str] | tuple, taken: list[tuple]) -> list[tuple]:
    """Where the words on the writer's list are, outside the links and code already found.
    The apostrophe in "O'Brien" is found typed either way, ' or ’."""
    spelled = {" ".join(w.split()).lower().replace("’", "'"): " ".join(w.split()) for w in words if w.strip()}
    if not spelled:
        return []
    longest_first = sorted(spelled, key=len, reverse=True)
    pattern = "|".join(r"\s+".join(map(re.escape, w.split())).replace("'", "['’]") for w in longest_first)
    own = []
    for m in re.finditer(rf"(?<!\w)(?:{pattern})(?!\w)", text, re.I):
        word = spelled.get(" ".join(m.group(0).split()).lower().replace("’", "'"))
        if word and not any(m.start() < stop and start < m.end() and not (m.start() <= start and stop <= m.end())
                            for start, stop, *_ in taken):
            own.append((m.start(), m.end(), "own", word))
    return own


_FACES = re.compile(rf"{_FACE}|({_KAOMOJI})")


def _faces(text: str, words: list[str] | tuple = ()) -> list[tuple[int, int]]:
    """Where the smileys and kaomoji are. `words` are the writer's own: "XD" may be one."""
    smileys = _smileys(text)
    found = [(m.start(), smileys.get(m.start(), m.end() if m[1] else m.start())) for m in _FACES.finditer(text)]
    return [(a, b) for a, b in found if a < b and text[a:b] not in words]


def around_faces(text: str, words: list[str] | tuple = ()) -> tuple[int, int]:
    """Where the text begins and ends without the smileys before and after it. Those say nothing about its
    words, but the model has written "I am so sad." for a heart."""
    faces = _faces(text, words)
    start, end = 0, len(text)
    for a, b in faces:
        if text[start:a].strip():
            break
        start = b + len((re.match(r"[.,!?…]+(?!\S)", text[b:]) or [""])[0])
    for a, b in reversed(faces):
        if a < start or text[b:end].strip(" \t.,!?…"):
            break
        end = a
    return start, end


_LESS_THAN = re.compile(r"<\s+\d|\b(?:less|under|below|fewer|three|(?:at|the) most|no more than|up to|within|max(?:imum)?|menos|tres|m[aá]ximo|no m[aá]s de|como mucho|hasta|moins|trois|(?:au|pas) plus|jusqu)\b", re.I)
_RATIO = re.compile(r"\d:3\b")
# Marks that belong to a word beside a smiley: "**so cool** :D", "20$ :(", "¿". The correction may move them or leave them out.
_MONEY = r"$£¥€\u20a0-\u20c0"
_BESIDE = rf"*_~`\"'“”„‘’‚«»%¿¡{_MONEY}"


def restore_smileys(out: str, src: str) -> str:
    """Puts back smileys that the model dropped or broke in the middle of a sentence: "We lost. Monday will be
    better." -> "We lost :( Monday will be better.". Only between the words they were typed between, or at the one
    stop near there: where that's not clear, out stays as it is, and so it does if they're all there."""
    typed, now = _faces(src), _faces(out)
    want, got = ([t[a:b] for a, b in faces] for t, faces in ((src, typed), (out, now)))
    if sorted(want) == sorted(got):
        return out
    fixed = _between_words(out, src, now, typed)
    if fixed is None and len(want) == len(got) and all(x[0] == y[0] and x[-1] == y[-1] for x, y in zip(want, got)):
        fixed = out  # ":'(" -> ":("
        for (a, b), face in reversed([*zip(now, want)]):
            fixed = fixed[:a] + face + fixed[b:]
    if fixed is None or [fixed[a:b] for a, b in _faces(fixed)] != want or sorted(_EMOJI.findall(fixed)) != sorted(_EMOJI.findall(out)):
        return out
    if sorted(_marks(fixed)) not in (sorted(_marks(out)), sorted(_marks(_without_rests(out, want)))):
        return out
    if not any(_same_marks(fixed, t) for t in (out, _without_rests(out, want))):
        return out
    return fixed if all(_open(fixed, *pair) == _open(src, *pair) for pair in ("()", "[]", '""', "“”", "«»")) else out


def _between_words(out: str, src: str, now: list[tuple[int, int]], typed: list[tuple[int, int]]) -> str | None:
    a, b = _words_apart(src, typed), _words_apart(out, now)
    at = _same_words(a, b)
    for i in reversed(range(len(a) - 1)):
        faces = [src[s:e] for s, e in typed if a[i].end() <= s < a[i + 1].start()]
        if not faces:
            continue
        heart = any(f[0] == "<" for f in faces)
        if heart and len(_LESS_THAN.findall(out)) > len(_LESS_THAN.findall(src)):
            return None  # "size is <3 mb" -> "The size is less than 3 MB."
        if ":3" in faces and len(_RATIO.findall(out)) > len(_RATIO.findall(src)):
            return None
        # What's left of a smiley may look like a word: "We won: D, so happy", "Merci bcp 3, t'es un ange".
        rest = set(re.findall(r"[^\W_]+", " ".join(faces).lower()))
        j, k = at.get(i), at.get(i + 1)
        if j is None and k is None or None not in (j, k) and k <= j:
            return None
        first, last = (k - 1 if j is None else j), (j + 1 if k is None else k)
        while j is None and first >= 0 and b[first][0].lower() in rest:
            first -= 1
        while k is None and last < len(b) and b[last][0].lower() in rest:
            last += 1
        if first < 0 or last >= len(b):
            return None
        between = [n for n in range(first + 1, last) if b[n][0].lower() not in rest]
        near = None not in (j, k) or last - first > 1
        spots = [(b[n].end(), b[n + 1].start()) for n in range(first, last)]
        stops = [x for x in spots if re.search(r"[.,:;!?]", out[slice(*x)])]
        if near and not between:
            start, end = b[first].end(), b[last].start()
        elif len(stops) == 1 and not heart:
            start, end = stops[0]
        else:
            return None
        gap, there = src[a[i].end() : a[i + 1].start()], out[start:end]
        asked = re.search(r"\s?[!?]+", there)
        if _marks(gap) or _marks(there):  # those of the correction
            if re.search(r"[^\W_]", there):  # "33%" for "<33%"
                if sorted(_marks(gap)) != sorted(_marks(there)):
                    return None
            else:
                there = _without_rests(there, faces)
                before = re.match(rf"(?:[{_BESIDE}.,;:!?…]|\s(?=[!?]|[»%{_MONEY}]+\W))*", there)[0]
                after = re.search(rf"(?:[{_BESIDE}]|(?<=«)\s)*$", there[len(before) :])[0]
                gap = _marks(gap, "")
                face = _faces(gap)[0][0] if _faces(gap) else 0
                if not re.search(r"[.,;:!?…]", gap[:face]):
                    before = re.sub(r"[.,;:…]", "", before)
                elif re.search(r"[.,;:!?…]", before):
                    gap = re.sub(r"[.,;:!?…]", "", gap[:face]) + gap[face:]
                gap = before + re.sub(r"\s{2,}", " ", gap) + after
        elif asked and not re.search(r"[!?]", gap):
            gap = asked[0] + gap
        out = out[:start] + gap + out[end:]
    return out


def _same_marks(fixed: str, out: str) -> bool:
    """Whether each word of fixed has the marks it has in out."""
    def marked(text: str) -> list[tuple[str, str, str]]:
        for a, b in _faces(text):
            text = text[:a] + " " * (b - a) + text[b:]
        return [(re.sub(rf"[^{_BESIDE}]", "", m[1]), m[2], re.sub(rf"[^{_BESIDE}]", "", m[3])) for m in re.finditer(r"([^\w\s]*)([^\W_]+)(?=([^\w\s]*))", text)]
    there = iter(marked(out))  # which may have what's left of a smiley too
    return all(word in there for word in marked(fixed))


def _without_rests(text: str, faces: list[str]) -> str:
    """text without what's left of smileys that have a mark in them: "a cenar:'. Ya es tarde", or marks beside no
    word: "She said no: ('.' and I cried."."""
    for rest in sorted({f[:n] for f in faces for n in range(2, len(f)) if _marks(f[:n])}, key=len, reverse=True):
        text = text.replace(rest, "")
    return re.sub(rf"(?<=\s)(?=\S*[*_~`\"'“”„‘’‚])[^\w\s«»%{_MONEY}]+(?=\s)", "", text)


def _marks(text: str, instead: str | None = None) -> str:
    """The marks in the text that aren't part of a smiley, or the text with something else for them."""
    faces = _faces(text)
    beside = {m.start() for m in re.finditer(rf"[{_BESIDE}]", text) if not any(a <= m.start() < b for a, b in faces)}
    if instead is None:
        return "".join(text[n] for n in sorted(beside))
    return "".join(instead if n in beside else c for n, c in enumerate(text))


def _words_apart(text: str, faces: list[tuple[int, int]]) -> list[re.Match]:
    """The words of the text, without the letters in its smileys."""
    for a, b in faces:
        text = text[:a] + " " * (b - a) + text[b:]
    return list(re.finditer(r"[^\W_]+(?:['’][^\W_]+)?", text))


def _same_words(a: list[re.Match], b: list[re.Match]) -> dict[int, int]:
    """Which word of b each word of a became, by its number."""
    x, y = ([unicodedata.normalize("NFD", m[0].lower()).encode("ascii", "ignore").decode() or m[0] for m in t] for t in (a, b))
    at = {}
    repeats = len(set(y)) * 10 < len(y)  # "i <3 u i <3 u ...", 6,000 letters of it, would take two minutes
    for op, i, i2, j, j2 in SequenceMatcher(None, x, y, autojunk=repeats).get_opcodes():
        if op == "equal":
            at |= zip(range(i, i2), range(j, j2))
        elif op == "replace":  # "tomorow" -> "tomorrow"
            for n in range(i, i2):
                like = [(SequenceMatcher(None, x[n], y[k]).ratio(), -k) for k in range(max([j - 1, *(at[p] for p in range(i, n) if p in at)]) + 1, j2)]
                if like and max(like)[0] >= 0.6:
                    at[n] = -max(like)[1]
    return at


def _open(text: str, a: str, b: str) -> int:
    """How many brackets or quotes are open at the end, not counting those in smileys."""
    for s, e in _faces(text):
        text = text[:s] + " " * (e - s) + text[e:]
    return text.count(a) % 2 if a == b else text.count(a) - text.count(b)


def before_smiley(out: str, src: str) -> str:
    """"Thank you <3", not "Thank you. <3", unless the period was typed."""
    return out[:-1] if out.endswith(".") and not out.endswith("..") and src.rstrip()[-1:] != "." else out


_NUMBER = re.compile(r"(?<![\w.,])(?:\d+(?:[.,]\d+)+|\d{1,3}(?:[ \u00a0\u202f'’]\d{3})+(?:[.,]\d+)?)(?![\d_]|[eE][+-]?\d)")


def numbers_as_typed(out: str, src: str) -> str:
    """out with the marks in its numbers that src has: "10.000" is ten thousand in Spanish, and "10,000" ten."""
    typed = [m[0] for m in _NUMBER.finditer(src)]
    if not typed:
        return out
    same: dict[tuple[str, ...], str | None] = {}
    for n in typed:
        k = tuple(re.findall(r"\d+", n))
        same[k] = n if k not in same or same[k] == n else None
    return _NUMBER.sub(lambda m: m[0] if m[0] in typed else same.get(tuple(re.findall(r"\d+", m[0]))) or m[0], out)


def apostrophes_as_typed(out: str, src: str) -> str:
    """out with curly apostrophes if src has no others. The model writes straight ones, and left "l’heure" beside "c'est"."""
    return re.sub(r"(?<=\w)'(?=\w)", "’", out) if "’" in src and "'" not in src else out


def lost(src: str, out: str) -> int:
    """How many stand-ins of the masked src are missing, repeated, made up or run into the
    next word ("https://a1.com/lol") in out."""
    whole, all_ = ([p.findall(t) for t in (src, out)] for p in (_INTACT, STAND_IN))
    return sum(any(a.count(s) != b.count(s) for a, b in (whole, all_)) for s in {*all_[0], *all_[1]})


def marked(out: str, src: str) -> str:
    """out with the marks of stand-ins that the model left out: "a letter from a1"."""
    for s in dict.fromkeys(STAND_IN.findall(src)):
        if s[0] == "`" and s not in out:
            out = re.sub(rf"(?<![\w`@#/.]){s[1:-1]}(?![\w`@])", s, out, count=1, flags=re.I)
    return out


def unmask(text: str, kept: dict[str, str]) -> str:
    return STAND_IN.sub(lambda m: kept.get(m.group(0), m.group(0)), text) if kept else text


def shouted(masked: str) -> bool:
    """A message in capitals: "CALL ME BACK PLEASE", not "NASA" or "OK LOL"."""
    prose = STAND_IN.sub(" ", masked)
    return prose.isupper() and len(re.findall(r"[^\W\d_]{2,}", prose)) >= 3 and not _SQL.match(prose)


_SQL = re.compile(r"\s*(?:SELECT\b.+\bFROM|INSERT INTO|DELETE FROM|UPDATE \S+ SET|CREATE TABLE|ALTER TABLE|DROP TABLE)\b")
_ACRONYM = re.compile(r"\b(?:USA|UK|EU|FBI|CIA|NASA|NATO|NBA|NFL|NHL|MLB|UFC|FIFA|UEFA|CEO|CFO|CTO|VIP|FAQ|PDF|USB|GPS|ATM|API|SQL|HTML|CSS|URL|TV|DJ|DNI|IVA|EEUU|ONU|SNCF|TVA|RER|PDG)\b")


# "EL USA MI COCHE", "IL USA MES NERFS", not "EN USA LA GENTE" or "LES USA ET LE CANADA".
_USES = {lang: re.compile("".join(rf"(?<!\b{w} )" for w in before.split()) + rf"\bUSA(?= (?:{after})\b)") for lang, before, after in [
    ("Spanish", "EN DE A PARA POR LOS DESDE HASTA", "MIS?|TUS?|SUS?|EL|L[AO]S?|UN[AO]?S?|ES[EA]|EST[EA]"),
    ("French", "LES AUX DES OU ET", "MON|MA|MES|TON|TA|TES|SON|SA|SES|LE|LA|LES|UNE?|DES|CE|CETT?E?")]}


def unshout(masked: str, lang: str | None = None) -> str:
    """masked in small letters, but for "USA" and the like: "usa" comes back as "use"."""
    if lang in _USES:
        masked = _USES[lang].sub("usa", masked)
    return re.sub(rf"({_ACRONYM.pattern})|\w+", lambda m: m[0] if m[1] and not (m[0] == "EU" and lang == "French") else m[0].lower(), masked)  # "J'AI PAS EU LE TEMPS"


def shout(text: str) -> str:
    """text in capitals, but for the stand-ins."""
    return re.sub(rf"({STAND_IN.pattern})|[^\W\d_]+", lambda m: m[0] if m[1] else m[0].upper(), text)


def without_tokens(text: str) -> str:
    """The prose alone, for language detection: a link's words say nothing about the language, another alphabet does."""
    masked, kept = mask(text)
    masked = STAND_IN.sub(lambda m: kept[m[0]] if re.match(_SCRIPT, kept.get(m[0], "")) else m[0], masked)
    return STAND_IN.sub(" ", masked) if kept else text


# -- lines --------------------------------------------------------------------------------

BREAKS = re.compile(r"(\r\n|[\n\r\x0b\x0c\x85\u2028\u2029\t])")
_MARKER = re.compile(r"\s*(?:(?:[-*•·◦▪‣–—+]|\d{1,3}[.)]|[a-zA-Z]\))\s+(?:\[[ xX]?\]\s+)?|\[[ xX]?\]\s+|#{1,6}\s+)")
_ENDS = ".!?…:;"


def split_marker(line: str) -> tuple[str, str]:
    """("  - ", "buy milk"): the indent and list marker, which the model tends to drop."""
    m = _MARKER.match(line)
    return (line[: m.end()], line[m.end() :]) if m else ("", line)


# "meet at 3. ", "St. Louis", "Mr. Smith", "p. ej.", "J. Smith": no sentence ends there.
_SHORT = re.compile(r"(?:^|[\s(])(?:\d{1,3}|[^\W\d_]|(?:mr?s?|dr|prof|st|jr|sr|vs|etc|approx|no|ex|e\.g|i\.e|sra?s?|dra|ud|uds|av|avda|p[aá]g|ej|mme|mlle|bd|env|cf)|[^\W\d_](?:\.[^\W\d_])+)\.$", re.I)


def portions(text: str, most: int) -> list[tuple[str, str]]:
    """A long paragraph cut between sentences, each part with the space after it. One slip in it would
    have all of it read again, up to five times."""
    if len(text) <= most:
        return [(text, "")]
    out, start, last = [], 0, None
    for m in re.finditer(r"(?<=[.!?…])[\"'”’»)]*(\s+)(?=\S)", text):
        if _SHORT.search(text[max(0, m.start() - 12) : m.start()]):
            continue
        if last and m.start(1) - start > most * 0.6:
            out.append((text[start : last.start(1)], last[1]))
            start = last.end()
        last = m
    if last and len(text) - start > most * 0.6 and last.end() > start:
        out.append((text[start : last.start(1)], last[1]))
        start = last.end()
    return [*out, (text[start:], "")]


def tidy_item(out: str, src: str) -> str:
    """A list item that didn't end in a period doesn't gain one, unless it's several sentences."""
    s, o = src.rstrip(), out.rstrip()
    if o.endswith(".") and not o.endswith("..") and s and s[-1] not in _ENDS and not re.search(r"[.!?]\s", o):
        return o[:-1] + out[len(o) :]
    return out


def has_words(text: str) -> bool:
    """False for a line of only links, numbers, punctuation or emoji: nothing to correct.
    Also for masked text, where it leaves out the stand-ins."""
    return any(c.isalpha() for c in STAND_IN.sub(" ", without_tokens(text)))


# -- emoji --------------------------------------------------------------------------------

_EMOJI = re.compile(
    "(?:[\U0001F1E6-\U0001F1FF]{2}|[0-9#*]\uFE0F?\u20E3"  # flags, and digits in a key cap
    "|[\U0001F000-\U0001F1E5\U0001F200-\U0001FAFF\u2600-\u27BF\u231A\u231B\u23E9-\u23FA\u2B05-\u2B07\u2B1B\u2B1C\u2B50\u2B55\u203C\u2049\u2194-\u21AA\u2934\u2935\u24C2\u3030\u303D\u3297\u3299]"
    "[\uFE0F\U0001F3FB-\U0001F3FF\U000E0020-\U000E007F]*"  # skin tones, and the letters in England's flag
    "(?:\u200D[\U0001F300-\U0001FAFF\u2600-\u27BF][\uFE0F\U0001F3FB-\U0001F3FF]*)*)"
)
_EMOJI_RUN = re.compile(rf"{_EMOJI.pattern}(?:\s*{_EMOJI.pattern})*")

_WORD = re.compile(rf"{STAND_IN.pattern}|[^\W_]+(?:'[^\W_]+)?")


def restore_emoji(out: str, src: str) -> str:
    """Puts back emoji the model dropped or took for others ("send me an 🆗" -> "an 👋"): at the start or
    end if that's where they were, otherwise after the same sentence or word as before."""
    runs, typed, now = list(_EMOJI_RUN.finditer(src)), _EMOJI.findall(src), _EMOJI.findall(out)
    if not runs or sorted(typed) == sorted(now):
        return out
    if len(typed) == len(now):
        left = iter(typed)
        return _EMOJI.sub(lambda m: next(left), out)
    out = re.sub(rf"(?<!\s)\s*{_EMOJI_RUN.pattern}(?=[.,!?])", "", out)
    out = re.sub(rf"(?<! ) *{_EMOJI_RUN.pattern} *", " ", out).strip()  # place them all again, in order
    end = len(out)
    for m in reversed(runs):
        before, after = src[: m.start()], src[m.end() :]
        if not _WORD.search(after):
            at = end
        elif not _WORD.search(before):
            at = 0
        else:
            at = _same_place(before, out, end)
        head, tail = out[:at].rstrip(), out[at:].lstrip()
        out = " ".join(p for p in (head, m.group(0), tail) if p)
        end = min(len(head), end)
    return out


def _same_place(before: str, out: str, limit: int) -> int:
    """Where in out the text before an emoji ends: after the matching word nearest the same
    relative position, and after that word's punctuation."""
    words = list(_WORD.finditer(before))
    ends = list(re.finditer(rf"(?:{_WORD.pattern})[.,!?…]*", out[:limit]))
    if not ends:
        return limit
    last = words[-1].group(0).lower()
    guess = min(len(words), len(ends)) - 1
    near = sorted(range(len(ends)), key=lambda i: abs(i - guess))
    for i in near[:7]:
        w = re.sub(r"[.,!?…]+$", "", ends[i].group(0)).lower()
        if w == last or (len(w) > 3 and w[:2] == last[:2] and abs(len(w) - len(last)) <= 2):
            return ends[i].end()
    return ends[guess].end()
