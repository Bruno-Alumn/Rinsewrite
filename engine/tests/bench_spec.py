"""Speed of guessing ahead against writing one token at a time, and that both write the same. The same
for retries that make use of the attempt before them."""
import os
import sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from engine import Engine
LONG = ("hey so i talked to sarah about the trip and she said shes down to go but only if we leave on friday "
        "morning instead of thursday night cuz she has a exam on thursday afternoon that she cant miss. "
        "i think thats fine honestly, we can just drive striaght there and get to the cabin by like 2pm. "
        "also her brother might come to, he has a truck so we could fit all the gear and the kayaks in the back "
        "wich would be super helpfull. let me know what u think and if u already booked anything we might need "
        "to change the dates, i dont want us to lose the deposit lol")
MED = "Im so sorry i couldnt make it yesterday, my car broke down on the highway and i had to wait 3 hours for the tow truck 😩"
SHORT = "can u send me the adress again i lost it"
e = Engine()
for name, txt in [("short", SHORT), ("med", MED), ("long", LONG)]:
    for s in (0.0, 0.5, 1.0):
        res = {}
        for spec in (False, True):
            e.speculative = spec
            e.correct(txt, s, 0)  # warm this shape
            ts = []
            for _ in range(3):
                t = time.time(); r = e.correct(txt, s, 0); ts.append((time.time() - t) * 1000)
            dt = sorted(ts)[1]
            res[spec] = (r, dt, f"passes={e.passes}" if spec else "")
        same = res[False][0]["text"] == res[True][0]["text"]
        print(f"{name:5} s={s} plain={res[False][1]:.0f}ms spec={res[True][1]:.0f}ms "
              f"x{res[False][1]/res[True][1]:.2f} tokens={res[True][0]['tokens']} {res[True][2]} same={same}")
        if not same:
            print("  PLAIN:", res[False][0]["text"]); print("  SPEC: ", res[True][0]["text"])

RETRIED = ["mañana no puedo tengo dentista a las 9", "mon fils est malade je peut pas venir travailler", "that movie was sooo good i cried like 3 times",
           "te qeuda bien el rojo, pero me gusta mas el verde", "lowkey kinda miss living alone", "on part dans 2 semaine jai trop hate", "hoy ceno contigo"]
again, decode, passes = Engine._again, Engine._decode, []


def counted(self, *args, **kw):
    out = decode(self, *args, **kw)
    passes.append(len(self.passes))
    return out


Engine._decode = counted
for txt in RETRIED:
    res = []
    for reuse in (False, True):
        Engine._again = again if reuse else lambda *_: ([], [])
        passes.clear()
        res.append((e.correct(txt, 0.5, 0.5)["text"], len(passes), sum(passes)))
    (plain, *was), (reused, *now) = res
    print(f"retries: {was[0]} attempts in {was[1]} passes, now {now[0]} in {now[1]} same={plain == reused} {reused}")
