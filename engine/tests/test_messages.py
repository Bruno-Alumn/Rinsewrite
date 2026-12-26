"""Real-looking messages at every slider position: English, Spanish, French, two languages in one
message, languages Rinsewrite doesn't correct, and odd inputs. The messages and what is expected of
them are in messages.txt. The rules were written with those; messages_unseen.txt has others, to be
scored without reading what went wrong.

  test_messages.py [-v] [part/parts] [file]     -v lists what went wrong; 1/3 does every third message

Minimal must match to the letter (a repaired word may have its accent or not). Standard must have the
same words as one of the answers. "kept" counts, over all 15 slider positions, the results that lost
something the message says; a message in another language must come back as it was typed."""
import itertools
import os
import re
import sys
import time
import unicodedata
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))


def load(path: str) -> list[dict]:
    rows, section = [], ""
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line[0] == "#":
                continue
            if m := re.fullmatch(r"\[(.+)\]", line):
                section = m[1]
            elif line[0] != " ":
                typed = line.replace("\\n", "\n")
                rows.append({"in": section, "typed": typed, "minimal": typed, "standard": [], "keep": []})
            elif line[2] == "=":
                rows[-1]["minimal"] = line[4:].replace("\\n", "\n")
            elif line[2] == ">":
                rows[-1]["standard"] = [w for answer in line[4:].replace("\\n", "\n").split("|") for w in either(answer)]
            else:
                rows[-1]["keep"] = re.split(r" ! ", line[4:])
    return rows


def either(answer: str) -> list[str]:
    """"i [don't/do not] know" -> both ways to say it."""
    parts = [p[1:-1].split("/") if p[:1] == "[" else [p] for p in re.split(r"(\[[^\]]*/[^\]]*\])", answer)]
    return ["".join(p) for p in itertools.product(*parts)]


# Standard may leave these as typed or write them out; which of the two says nothing about the correction.
_SAME = dict(pair.split(":") for pair in """u:you ur:your r:are pls:please plz:please thx:thanks tmrw:tomorrow yday:yesterday idk:i_don't_know btw:by_the_way
    gonna:going_to wanna:want_to kinda:kind_of nah:no ok:okay sry:sorry q:que xq:porque pq:porque porfa:por_favor finde:fin_de_semana min:minutes""".split())


def words(text: str) -> list[str]:
    typed = re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text.lower().replace("’", "'").replace("œ", "oe").replace("-", " "))
    full = " ".join(_SAME.get(w, w) for w in typed).replace("_", " ")
    for short, long in (("n't", " not"), ("'re", " are"), ("'m", " am"), ("'ll", " will"), ("'ve", " have"), ("that's", "that is"), ("what's", "what is"), ("it's", "it is")):
        full = full.replace(short, long)
    return full.split()


def bare(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn" and c not in "'’")


def as_written(out: str, row: dict) -> bool:
    """out is what Minimal should give, or differs from it in the accents or apostrophe of a repaired word."""
    if out == row["minimal"]:
        return True
    a, b, typed = out.split(" "), row["minimal"].split(" "), row["typed"].split()
    return len(a) == len(b) and all(x == y or y not in typed and bare(x) == bare(y) for x, y in zip(a, b))


def main() -> None:
    from engine import Engine
    args = sys.argv[1:]
    show = "-v" in args
    part, parts = next((map(int, a.split("/")) for a in args if re.fullmatch(r"\d+/\d+", a)), (1, 1))
    path = next((a for a in args if a.endswith(".txt")), os.path.join(HERE, "messages.txt"))
    rows = load(path)[part - 1 :: parts]
    engine, score, t0 = Engine(max_modes=15), Counter(), time.time()

    def note(row: dict, what: str, g: int, h: int, good: bool, out: str) -> None:
        score[row["in"], what, good] += 1
        if show and not good:
            print(f"  {row['in']} {what} g{g} h{h}: {row['typed']!r} -> {out!r}")

    for row in rows:
        for g in range(5):
            for h in range(3):
                out = engine.correct(row["typed"], g / 4, h / 2)["text"]
                if not row["standard"]:  # another language
                    note(row, "kept", g, h, out == row["typed"], out)
                    continue
                if g == 0:
                    note(row, "minimal", g, h, as_written(out, row), out)
                if g == 2 and h < 2:
                    note(row, "standard", g, h, any(words(out) == words(s) for s in row["standard"]), out)
                if row["keep"]:
                    note(row, "kept", g, h, all(re.search(k, out, re.I) for k in row["keep"]), out)
    for section in dict.fromkeys(r["in"] for r in rows):
        print(f"{section}: " + ", ".join(f"{what} {score[section, what, True]}/{n}" for what in ("minimal", "standard", "kept")
                                         if (n := score[section, what, True] + score[section, what, False])))
    print(f"({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
