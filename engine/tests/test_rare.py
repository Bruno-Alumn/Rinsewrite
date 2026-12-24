"""Less common words, spelled right, in messages with other mistakes: they must come back as they are.

  test_rare.py [-v]"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import prompts
from engine import Engine

CASES = [  # the words that must stay are in *stars*
    "can u *unblock* me on insta", "i need a *trowel* and some *grout* for teh bathroom", "the certificate is *untrusted* so it wont load",
    "we shoud *reframe* the question", "her *frankness* suprised me", "the ladder looks *unsteady* be carefull",
    "he got *stitches* on his *eyebrow* yesterday", "i forgot my *passcode* agian", "teh *plumber* said the *gasket* is worn",
    "my dog has *fleas* so i bougth a *flea* comb", "we planted *marigolds* and *thyme* last week", "dont *overinflate* the tires",
    "she is *allergic* to *shellfish* i think", "the *hinge* is *squeaky* can u oil it", "i *misplaced* the *stapler* sorry",
    "hay que *barajar* las cartas otra ves", "el *albañil* trajo la *escayola* ayer", "me duele el *menisco* desde el lunes",
    "compre un *taladro* en la *ferreteria*", "el *fontanero* arreglo el *desague*", "ponle *cilantro* y *comino* al caldo",
    "se me rompio la *cremallera* del abrigo", "la *cuñada* de ana vende *alfombras*", "tengo que *podar* los *rosales* el sabado",
    "no encuentro el *sacacorchos*", "el gato se subio al *tejado*", "hay q *desatornillar* la tapa primero",
    "le *sélecteur* marche pas", "il faut *dévaluer* la monnaie selon lui", "jai acheté un pull *maillé*",
    "mon chat est *tacheté*", "on va a la *patinoire* demin", "jai perdu mon *tournevis* encore",
    "tu peux ramener des *courgettes* et du *cerfeuil*", "la *serrure* est *grippée* depuis hier", "il a une *entorse* a la *cheville*",
    "faut *dégivrer* le *congélateur* se soir", "jai cassé la *bouilloire* de ma mere", "ma fille veut des *moufles* roses",
]


def words(text: str) -> set[str]:
    return {prompts._norm(w) for w in re.findall(r"[^\W\d_]+", text)}


if __name__ == "__main__":
    if "off" in sys.argv:  # what it was like without the lists
        prompts._rare = lambda code: frozenset()
    e, t0, n, lost = Engine(), time.time(), 0, 0
    for typed in CASES:
        text, rare = typed.replace("*", ""), re.findall(r"\*(.+?)\*", typed)
        for g, h in [(0.25, 0), (0.5, 0), (0.5, 0.5)]:
            out = e.correct(text, g, h)["text"]
            for w in rare:
                n += 1
                if prompts._norm(w) not in words(out):
                    lost += 1
                    if "-v" in sys.argv:
                        print(f"  g{g} h{h} {w}: {text!r} -> {out!r}")
    print(f"{lost} of {n} less common words changed ({time.time() - t0:.0f}s)")
