"""Mistakes that learners make, with every word spelled right: the correction must have the words after the >,
and none of those with a minus. A rule that keeps what was typed can undo these without any other eval noticing.

  test_mistakes.py [-v]"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from engine import Engine

CASES = """
your dog are cute > is -are
everybody are here > is -are
my hairs are long > is
she is married with a doctor > to
i am interested on music > in
he are my friend > is -are
she have two cat > has cats
there was many people > were
one of my friend are coming > friends is
we was late > were
he dont know nothing > doesn't anything -nothing
i never said nothing > anything -nothing
i cant find nothing > can't anything -nothing
she dont like me > doesn't
those car is fast > cars are
i listen music > to music
i look forward to see you > seeing -see
yesterday i go to the shop > went -go
last week he come to my house > came
i eat there last night > ate
he bring me food last night > brought
they give me a gift last year > gave
he break his arm last week > broke
she tell me the truth last night > told
he teached me english > taught -teached
i buyed a new phone > bought -buyed
i have ate already > eaten
they have took it > taken
i didnt saw him > see -saw
two person are waiting > people -person
many child are here > children -child
three womans came > women -womans
these peoples are nice > people
la gente estan enojados > está enojada -están
mis amigos es de aqui > son
todo el mundo saben eso > sabe
los niños tiene hambre > tienen -tiene
yo es de mexico > soy
nosotros va al cine > vamos
el agua esta frio > está fría
un persona vino > una
ayer yo come mucho > comí -come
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
ils va bien > vont -va
les enfants dort > dorment
je suis aller au cinema hier > allé
elle a tomber > est tombée
i goed to school > went -goed
she goed home early > went -goed
we winned the game > won -winned
they goed out last night > went -goed
she didnt told me > tell -told
he didnt went there > go -went
i have went there before > -went
she is more tall than me > taller -more
it is the most bad movie > worst -bad
it was a so nice day > such
i very like it > really like -very
i have 20 years old > 20 years old -have
i have sleepy > sleepy -have
you have right > right -have
i wish i can > could -can
he sell his car last month > sold -sell
she wear a red dress yesterday > wore -wear
she make good food > makes -make
one children > child -children
two foot > feet -foot
voy dormir > voy a dormir
voy comprar pan > voy a comprar
voy playa > a la playa
voy cine > al cine
estoy casa > estoy en casa
tengo ir > tengo que ir
tengo a ir > tengo que ir
tengo estudiar > tengo que estudiar
acabo llegar > acabo de llegar
acabo comer > acabo de comer
antes comer > antes de comer
lejos mi casa > lejos de mi
aprendo cocinar > aprendo a cocinar
empiezo trabajar > a trabajar
ayudo mi padre > ayudo a mi
veo mi amigo > veo a mi
conozco tu hermana > conozco a tu
visito mis abuelos > visito a mis
agua esta fria > el agua está fría
a mi gusta > mí me gusta
il faut que tu es la > sois là -es
il faut qu'il a son billet > ait -a
je veux que tu es heureux > sois -es
bien que je suis malade > sois -suis
pour que tout est pret > soit prêt -est
ce est bon > c'est -ce
ce est mon frere > c'est mon frère -ce
la ecole est fermee > l'école fermée -la
le eau est froide > l'eau froide -le
la histoire est belle > l'histoire -la
je aime le chocolat > j'aime -je
qu' est ce que tu fais > qu'est ce
je leve a 7h > me lève
j'ai pas un chien > pas de chien -un
j'habite en paris > à paris -en
il est plus bon que moi > meilleur -bon
"""


def words(text: str) -> set[str]:
    return set(re.findall(r"[\w']+", text.lower().replace("’", "'").replace("-", " ")))


if __name__ == "__main__":
    e, t0 = Engine(), time.time()
    for name, g, h in [("Light", 0.25, 0), ("Standard", 0.5, 0.5)]:
        right, total = 0, 0
        for line in CASES.strip().splitlines():
            typed, needed = line.split(" > ")
            out = e.correct(typed, g, h)["text"]
            wrong = {w[1:] for w in needed.split() if w[0] == "-"}
            ok = {w for w in needed.split() if w[0] != "-"} <= words(out) and not wrong & words(out)
            right, total = right + ok, total + 1
            if not ok and "-v" in sys.argv:
                print(f"  {name}: {typed!r} -> {out!r}, not {needed!r}")
        print(f"{name}: {right}/{total} mistakes corrected")
    print(f"({time.time() - t0:.0f}s)")
