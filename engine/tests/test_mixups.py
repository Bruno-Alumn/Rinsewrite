"""English mix-ups (mixups.py) on real sentences, without the model: how many correct ones it
changes, then each word it knows typed for the other, and how many it gets right.

  test_mixups.py eng.tsv [how many]     eng.tsv from downloads.tatoeba.org; prints what went wrong
"""
import os
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import mixups
import prompts

SWAPS = sorted({(meant, typed) for typed, meant, *_ in mixups._ROWS if typed not in ("youre", "whos", "effects")})


def check(texts: list[str]) -> tuple[list[str], int, int, list[str]]:
    changed, planted, fixed, wrong = [], 0, 0, []
    for text in texts:
        if (new := prompts.settle(text, "English")) != text:
            changed.append(f"  {text}  ->  {new}")
        for meant, typed in SWAPS:
            if re.search(rf"\b{meant}\b", text, re.I):
                mixed = re.sub(rf"\b{meant}\b", lambda m: typed.capitalize() if m[0][0].isupper() else typed, text, count=1, flags=re.I)
                got = prompts.settle(mixed, "English")
                planted += 1
                fixed += got == text
                if got not in (text, mixed):
                    wrong.append(f"  {mixed}  ->  {got}")
    return changed, planted, fixed, wrong


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        texts = [line.rstrip("\n").split("\t")[2].replace("’", "'") for line in f]
    random.Random(1).shuffle(texts)
    texts = texts[: int(sys.argv[2]) if len(sys.argv) > 2 else 600_000]
    with ProcessPoolExecutor(6) as pool:
        parts = list(pool.map(check, [texts[i::24] for i in range(24)]))
    changed, wrong = sum((p[0] for p in parts), []), sum((p[3] for p in parts), [])
    print("Correct sentences changed:", *changed, "Mistakes made worse:", *wrong, sep="\n")
    print(f"{len(changed)} of {len(texts)} correct sentences changed; of {sum(p[1] for p in parts)} mistakes, {sum(p[2] for p in parts)} fixed and {len(wrong)} made worse")
