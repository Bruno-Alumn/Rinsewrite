"""Keeps what isn't prose exactly as typed: links, emails, handles, code, list markers, smileys, emoji,
and the words on the writer's own list.

The model rewrites whatever it sees, so it "fixes" links and email addresses into ones that
don't exist. mask() swaps each for a short stand-in the model copies reliably (https://a1.com,
a2@a.com, @a3), and unmask() puts the originals back. Plain text rules only, no model.
"""

from __future__ import annotations

import itertools
import re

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
    | (?P<face>FACE)
    | (?P<kaomoji>KAOMOJI)
    | (?P<link>\b(?i:https?|ftp|file)://[^\s<>"“”]+ | \b(?i:www)\.[^\s<>"“”]+)
    | (?P<mail>(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+)
    | (?P<tag>(?<![\w&/])[@\#](?=\w*[^\W\d])\w(?:[\w.-]*\w)?)
    | (?P<domain>\b[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){0,9}
        (?:\.(?:com|org|net|io|dev|co|edu|gov)(?:\.[a-z]{2})?(?![\w@-])(?:/[^\s<>"“”]*)? | \.[a-z]{2,6}/[^\s<>"“”]+))
    | (?P<path>(?<![\w.~/])(?:~|\.{1,2})?/(?:[\w.@+-]+/)*[\w.@+-]*\w/?
        | \b\w[\w./-]{0,300}\.(?:swift|py|js|ts|tsx|jsx|json|md|txt|pdf|docx?|xlsx?|pptx?|csv|png|jpe?g|gif|mov|mp[34]|zip|dmg|html?|css|sh|ya?ml)\b)
    | (?P<long>[^\W\d_]{41,})
    | (?P<version>\bv\d+(?:\.\d+)+\b)
    | (?P<login>\b[A-Za-z]{3,}\d{3,}\b)
    | (?P<script>SCRIPT)
    | (?P<name>\b[a-z]{2}[a-z0-9]*(?:[A-Z][a-z0-9]{2,})+\b(?:\(\))? | \b[A-Za-z]\w*_\w+\b(?:\(\))? | \b[A-Za-z]\w+\(\))
    """.replace("SCRIPT", _SCRIPT.replace(" ", r"\ ")).replace("FACE", _FACE).replace("KAOMOJI", _KAOMOJI),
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
    smileys = _smileys(text)
    for m in _TOKEN.finditer(text):
        if m.lastgroup == "face":
            token = text[m.start() : smileys.get(m.start(), m.start())]
        else:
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


def around_faces(text: str, words: list[str] | tuple = ()) -> tuple[int, int]:
    """Where the text begins and ends without the smileys before and after it. Those say nothing about its
    words, but the model has written "I am so sad." for a heart. `words` are the writer's own: "XD" may be one."""
    smileys = _smileys(text)
    faces = [(m.start(), smileys.get(m.start(), m.end() if m[1] else m.start())) for m in _FACES.finditer(text)]
    faces = [(a, b) for a, b in faces if a < b and text[a:b] not in words]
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


# A heart as a verb: "i <3 ny", "who doesnt <3 fridays". And "less than": "size is <3 mb", "wait <3 minutes".
_LOVES = re.compile(r"(?:^|[.!?…,;]\s+|\b(?:and|y|et)\s+)(?:i|we|you|u|they|yo|t[uú]|je|on|nous)(?:\s+(?:really|still|just|all|also|both|do))?$|\b(?:do|does|did)(?:n?['’]?t)?$", re.I)
_LESS = re.compile(r"(?:^|\s)(?:if|is|are|than|under|only|need|needs|time|versions?|solo|s[oó]lo|necesito|menos de|moins de|seulement|\w)$|\b(?:if|si)\s+\S+$", re.I)
_UNITS = re.compile(r"""(?:\d|(?:[kmgt]b|[ckm]?m|k?g|lbs?|secs?|seconds?|segundos?|secondes?|mins?|minut[eo]s?|hrs?|hours?|horas?|heures?|days?|d[ií]as?|jours?|weeks?|semanas?|semaines?
    |months?|mes(?:es)?|mois|years?|a[nñ]os?|ans|times|veces|fois|people|persons?|personas?|personnes?|euros?|dollars?|d[oó]lares|stars?|left)\b)""".replace("\n    ", ""), re.I)


def between_faces(masked: str, kept: dict[str, str], words: list[str] | tuple = ()) -> list[tuple[str, str]]:
    """masked cut at its smileys, for when the model leaves one out of the whole: [("no puedo", " `a1` "),
    ("otro dia", "")]. Not in a quote, in brackets or in bold: "he said "haha :) ok" to me"."""
    out, start = [], 0
    for m in re.finditer(r"(?<!\s)\s+(?:`a\d+`[.,!?…]*\s+)+", masked):
        before, faces = masked[start : m.start()], [kept.get(s, "") for s in STAND_IN.findall(m[0])]
        heart = faces[0].startswith("<") and (_LOVES.search(before[-60:]) or _LESS.search(before[-60:]) or _UNITS.match(masked, m.end()))
        inside = before.count('"') % 2 or before.count("**") % 2 or any(before.count(a) > before.count(b) for a, b in ("()", "[]", "“”", "«»"))
        if all(f not in words and _FACES.fullmatch(f) for f in faces) and not heart and not inside:
            out.append((before, m[0]))
            start = m.end()
    return [*out, (masked[start:], "")]


def before_smiley(out: str, src: str) -> str:
    """"Thank you <3", not "Thank you. <3", unless the period was typed."""
    return out[:-1] if out.endswith(".") and not out.endswith("..") and src.rstrip()[-1:] != "." else out


def lost(src: str, out: str) -> int:
    """How many stand-ins of the masked src are missing, repeated, made up or run into the
    next word ("https://a1.com/lol") in out."""
    whole, all_ = ([p.findall(t) for t in (src, out)] for p in (_INTACT, STAND_IN))
    return sum(any(a.count(s) != b.count(s) for a, b in (whole, all_)) for s in {*all_[0], *all_[1]})


def left_out(src: str, out: str) -> list[str]:
    """The stand-ins of src that aren't in out."""
    return [s for s in dict.fromkeys(STAND_IN.findall(src)) if s not in out]


def beside_smileys(out: str, src: str, kept: dict[str, str]) -> str:
    """out without the commas and periods the model put next to a smiley: "Thank you, <3! You are the best."."""
    for s, face in kept.items():
        if s[0] == "`" and _FACES.fullmatch(face):
            if not re.search(rf"[.,;]\s*{s}", src):
                out = re.sub(rf"(?<![.,;])[.,;](\s*{s})", r"\1", out)
            if not re.search(rf"{s}\s*[.,;!?]", src):
                out = re.sub(rf"({s})\s*[.,;!?](?=\s)", r"\1", out)
    return out


def marked(out: str, src: str) -> str:
    """out with the marks of stand-ins that the model left out, "a letter from a1", and without the quotes it put around them."""
    for s in dict.fromkeys(STAND_IN.findall(src)):
        if s[0] == "`" and s not in out:
            out = re.sub(rf"(?<![\w`@#/.]){s[1:-1]}(?![\w`@])", s, out, count=1, flags=re.I)
        if s[0] == "`" and not re.search(rf"[\"'“‘«]\s?{s}", src):
            out = re.sub(rf"[\"'“‘«]{s}[\"'”’»]", s, out)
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
