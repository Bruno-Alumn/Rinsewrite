"""Keeps what isn't prose exactly as typed: links, emails, handles, code, list markers, emoji,
and the words on the writer's own list.

The model rewrites whatever it sees, so it "fixes" links and email addresses into ones that
don't exist. mask() swaps each for a short stand-in the model copies reliably (https://a1.com,
a2@a.com, @a3), and unmask() puts the originals back. Plain text rules only, no model.
"""

from __future__ import annotations

import itertools
import re

_TOKEN = re.compile(
    r"""
      (?P<code>`[^`\n]+`)
    | (?P<link>\b(?i:https?|ftp|file)://[^\s<>"“”]+ | \b(?i:www)\.[^\s<>"“”]+)
    | (?P<mail>[\w.+-]+@[\w-]+(?:\.[\w-]+)+)
    | (?P<tag>(?<![\w&/])[@\#](?=\w*[^\W\d])\w(?:[\w.-]*\w)?)
    | (?P<domain>\b[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*
        (?:\.(?:com|org|net|io|dev|co|edu|gov)(?:\.[a-z]{2})?(?![\w@-])(?:/[^\s<>"“”]*)? | \.[a-z]{2,6}/[^\s<>"“”]+))
    | (?P<path>(?<![\w.~/])(?:~|\.{1,2})?/(?:[\w.@+-]+/)*[\w.@+-]*\w/?
        | \b\w[\w./-]*\.(?:swift|py|js|ts|tsx|jsx|json|md|txt|pdf|docx?|xlsx?|pptx?|csv|png|jpe?g|gif|mov|mp[34]|zip|dmg|html?|css|sh|ya?ml)\b)
    | (?P<long>[^\W\d_]{41,})
    | (?P<version>\bv\d+(?:\.\d+)+\b)
    | (?P<login>\b[A-Za-z]{3,}\d{3,}\b)
    | (?P<name>\b[a-z]{2,}[a-z0-9]*(?:[A-Z][a-z0-9]{2,})+\b(?:\(\))? | \b[A-Za-z]\w*_\w+\b(?:\(\))? | \b[A-Za-z]\w+\(\))
    """,
    re.X,
)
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
    # Not the number of something typed that looks like a stand-in ("#a1").
    typed = {int(n[:9]) for s in STAND_IN.findall(text) for n in re.findall(r"\d+", s)}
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


def lost(src: str, out: str) -> int:
    """How many stand-ins of the masked src are missing, repeated, made up or run into the
    next word ("https://a1.com/lol") in out."""
    before, after = _INTACT.findall(src), _INTACT.findall(out)
    return sum(before.count(s) != after.count(s) for s in {*before, *after})


def unmask(text: str, kept: dict[str, str]) -> str:
    return STAND_IN.sub(lambda m: kept.get(m.group(0), m.group(0)), text) if kept else text


def shouted(masked: str) -> bool:
    """A message in capitals: "CALL ME BACK PLEASE", not "NASA" or "OK LOL"."""
    prose = STAND_IN.sub(" ", masked)
    return prose.isupper() and len(re.findall(r"[^\W\d_]{2,}", prose)) >= 3 and not _SQL.match(prose)


_SQL = re.compile(r"\s*(?:SELECT\b.+\bFROM|INSERT INTO|DELETE FROM|UPDATE \S+ SET|CREATE TABLE|ALTER TABLE|DROP TABLE)\b")
_ACRONYM = r"\b(?:UK|FBI|CIA|NASA|NATO|NBA|NFL|NHL|MLB|UFC|FIFA|UEFA|CEO|CFO|CTO|VIP|FAQ|PDF|USB|GPS|API|SQL|HTML|CSS|URL|TV|DJ|DNI|EEUU|ONU|SNCF|TVA|RER|PDG)\b"
_ACRONYM_IN = {  # "eu", "usa" and "iva" are words too, and "atm" is "at the moment"
    "English": r"\b(?:USA|EU)\b|(?:(?<=\bTHE )|(?<=\bAN ))ATM\b",
    "Spanish": r"(?:(?<=\bEN )|(?<=\bDE )|(?<=\bA )|(?<=\bLOS ))USA\b|(?:(?<=\bEL )|(?<=\bDEL )|(?<=\bCON )|(?<=\bSIN )|(?<=\bM[AÁ]S ))IVA\b(?! A\b)",
    "French": r"(?:(?<=\bAUX )|(?<=\bLES )|(?<=\bDES ))USA\b",
}


def unshout(masked: str, lang: str | None = None) -> str:
    """masked in small letters, but for "USA" and the like: "usa" comes back as "use"."""
    return re.sub(rf"({_ACRONYM}|{_ACRONYM_IN[lang or 'English']})|\w+", lambda m: m[0] if m[1] else m[0].lower(), masked)


def shout(text: str) -> str:
    """text in capitals, but for the stand-ins."""
    return re.sub(rf"({STAND_IN.pattern})|[^\W\d_]+", lambda m: m[0] if m[1] else m[0].upper(), text)


def without_tokens(text: str) -> str:
    """The prose alone, for language detection: a link's words say nothing about the language."""
    masked, kept = mask(text)
    return STAND_IN.sub(" ", masked) if kept else text


# -- lines --------------------------------------------------------------------------------

BREAKS = re.compile(r"(\r\n|[\n\r\u2028\u2029\t])")
_MARKER = re.compile(r"\s*(?:(?:[-*•·◦▪‣–—+]|\d{1,3}[.)]|[a-zA-Z]\))\s+(?:\[[ xX]?\]\s+)?|\[[ xX]?\]\s+|#{1,6}\s+)")
_ENDS = ".!?…:;"


def split_marker(line: str) -> tuple[str, str]:
    """("  - ", "buy milk"): the indent and list marker, which the model tends to drop."""
    m = _MARKER.match(line)
    return (line[: m.end()], line[m.end() :]) if m else ("", line)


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
    "|[\U0001F300-\U0001FAFF\u2600-\u27BF\u231A\u231B\u23E9-\u23FA\u2B05-\u2B07\u2B50\u2B55\u203C\u2049\u2764]"
    "[\uFE0F\U0001F3FB-\U0001F3FF\U000E0020-\U000E007F]*"  # skin tones, and the letters in England's flag
    "(?:\u200D[\U0001F300-\U0001FAFF\u2600-\u27BF][\uFE0F\U0001F3FB-\U0001F3FF]*)*)"
)
_EMOJI_RUN = re.compile(rf"{_EMOJI.pattern}(?:\s*{_EMOJI.pattern})*")

_WORD = re.compile(rf"{STAND_IN.pattern}|[^\W_]+(?:'[^\W_]+)?")


def restore_emoji(out: str, src: str) -> str:
    """Puts back emoji the model dropped: at the start or end if that's where they were,
    otherwise after the same sentence or word as before."""
    runs = list(_EMOJI_RUN.finditer(src))
    if not runs or len(_EMOJI.findall(out)) >= len(_EMOJI.findall(src)):
        return out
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
