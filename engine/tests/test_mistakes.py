"""Mistakes that learners make, with every word spelled right: the correction must have the words after the >.
A rule that keeps what was typed can undo these without any other eval noticing.

  test_mistakes.py [-v]"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from engine import Engine

CASES = """
your dog are cute > is
everybody are here > is
my hairs are long > is
she is married with a doctor > to
i am interested on music > in
he are my friend > is
she have two cat > has cats
there was many people > were
one of my friend are coming > friends is
we was late > were
he dont know nothing > anything
i never said nothing > anything
i cant find nothing > anything
she dont like me > doesn't
those car is fast > cars are
i listen music > to
i look forward to see you > seeing
yesterday i go to the shop > went
last week he come to my house > came
i eat there last night > ate
he bring me food last night > brought
they give me a gift last year > gave
he break his arm last week > broke
she tell me the truth last night > told
he teached me english > taught
i buyed a new phone > bought
i have ate already > eaten
they have took it > taken
i didnt saw him > see
two person are waiting > people
many child are here > children
three womans came > women
these peoples are nice > people
la gente estan enojados > está
mis amigos es de aqui > son
todo el mundo saben eso > sabe
los niños tiene hambre > tienen
yo es de mexico > soy
nosotros va al cine > vamos
el agua esta frio > está fría
un persona vino > una
ayer yo come mucho > comí
los perros es grandes > son
las casas esta lejos > están
mis padres esta en casa > están
mi hermano y yo va al cine > vamos
ellos tiene razon > tienen
tout le monde sont la > est
les gens est mechant > sont méchants
mes amis est venu > sont venus
la plupart est partis > sont
il ont faim > ils
on ont mange > a mangé
je est content > suis
la travail est dur > le
les chien est dehors > chiens sont
nous est contents > sommes
les filles est parties > sont parties
vous est la > êtes là
ils va bien > vont
les enfants dort > dorment
je suis aller au cinema hier > allé
elle a tomber > est tombée
"""


def words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]+(?:'t)?", text.lower().replace("’", "'")))


if __name__ == "__main__":
    e, t0 = Engine(), time.time()
    for name, g, h in [("Light", 0.25, 0), ("Standard", 0.5, 0.5)]:
        right, total = 0, 0
        for line in CASES.strip().splitlines():
            typed, needed = line.split(" > ")
            out = e.correct(typed, g, h)["text"]
            ok = set(needed.split()) <= words(out)
            right, total = right + ok, total + 1
            if not ok and "-v" in sys.argv:
                print(f"  {name}: {typed!r} -> {out!r}, not {needed!r}")
        print(f"{name}: {right}/{total} mistakes corrected")
    print(f"({time.time() - t0:.0f}s)")
