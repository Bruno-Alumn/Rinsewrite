"""Checks that a rinse keeps what isn't prose: links, emails, handles, code, numbers, list
markers, emoji, and sentences that only look like a chatbot's. Every slider combination."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import prompts
from engine import Engine

CASES = [  # (typed, what must still be there exactly; "a|b" is either)
    ("heres the link https://github.com/Bruno-Alumn/Rinsewrite/issues/12?tab=coments chek it out",
     ["https://github.com/Bruno-Alumn/Rinsewrite/issues/12?tab=coments"]),
    ("chekc https://exmaple-shop.co/prodcts/blu-shoess_v2.html i thnk its teh one",
     ["https://exmaple-shop.co/prodcts/blu-shoess_v2.html"]),
    ("www.tiktok.com/@userr/video/7291 lol wach this", ["www.tiktok.com/@userr/video/7291"]),
    ("my email is jhon.smtih@gmial-corp.com send it their", ["jhon.smtih@gmial-corp.com"]),
    ("mandame un correo a marria.lopz@corrreo.mx porfa", ["marria.lopz@corrreo.mx"]),
    ("regarde https://exmple.fr/vidéos/drole cest trop bien", ["https://exmple.fr/vidéos/drole"]),
    ("cna u ask @marcoss_dev and @lil.anaa abuot the #relase-chanel", ["@marcoss_dev", "@lil.anaa", "#relase-chanel"]),
    ("the file is in ~/Projcts/app/src/mian.swift i thikn", ["~/Projcts/app/src/mian.swift"]),
    ("run `git psuh --force` and tehn `npm isntall` pls", ["`git psuh --force`", "`npm isntall`"]),
    ("i think getUserNmae() returns null wehn the db is emtpy", ["getUserNmae()"]),
    ("join teh call at 3:30pm, the code is 4471-A92B", ["3:30", "4471-A92B"]),
    ("were open 9–5 mon–fri", ["9-5|9–5|9 to 5"]),
    ("things to by:\n- mlik\n- egss\n\nalso call mom", ["\n- ", "\n\n"]),
    ("todo:\n  1. fix teh login bug\n  2. updaet docs\n  3. mrege the pr", ["\n  1. ", "\n  2. ", "\n  3. "]),
    ("> did u see it\nyes i saw it yesterdya", ["> did u see it\n"]),
    ("WHAT ARE U DOIGN 😭😭 stopp", ["😭😭"]),
    ("im free at 5. let me know if u wanna come", ["5", "et me know if"]),
    ("dinner is at 8. would you like to join us?", ["8", "join us?"]),
    ("my foster dog is so cuet", ["foster dog"]),
]
if __name__ == "__main__":
    e = Engine(max_modes=15)
    lost = total = left = 0
    for typed, must in CASES:
        for g in range(prompts.G):
            for h in range(prompts.H):
                r = e.correct(typed, g / (prompts.G - 1), h / (prompts.H - 1))
                total += 1
                if r["text"] == typed:
                    left += 1
                    if "-v" in sys.argv:
                        print(f"g{g} h{h} unchanged {typed!r}")
                missing = [m for m in must if not any(x in r["text"] for x in m.split("|"))]
                if missing:
                    lost += 1
                    print(f"g{g} h{h} {typed!r} -> {r['text']!r}  lost {missing}")
    print(f"{lost}/{total} lost something, {left} left unchanged")
