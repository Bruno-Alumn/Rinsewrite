"""Messages that are easy to turn around: a lost "not", "me" for "you", another language, a name
or a time that changes. Each has a pattern its correction must match, and one it mustn't.

  test_meaning.py [-v] [a|b|verbs]     half a is for tuning; b only for checking the result
"""
import os
import re
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from engine import Engine

NOT = r"n['’]t\b|\bnot\b|\bcannot\b|\b(?:do|ca|did|wo|is|was)nt\b"  # Light may leave out the apostrophe
SHORT = [(r"\bu\b", "you"), (r"\bur\b", "your"), (r"\bq\b", "que")]
CASES = {
    "a": [
        # English: not
        ("i didnt say he was lying i said he forgot", NOT, None),
        ("dont send it yet i need to chekc the numbers", NOT, None),
        ("i dont thnik she knows abuot it", NOT, None),
        ("u shoudnt eat that its old", NOT, None),
        ("im not mad at u im just tierd", NOT, None),
        ("nobdy came to teh party", r"\bnobody|no one\b", None),
        ("she never sad that to me", r"\bnever\b.*\bsaid\b", None),
        ("i cant find my kyes anywhere", NOT, None),
        ("i do think we should go tho", r"\bthink\b", NOT),
        ("its ok u can come", r"\bcan\b", NOT),
        ("we have alot of time", r"\btime\b", NOT),
        ("he did pay me bakc", r"\bpa(?:id|y)\b", NOT),
        ("there was nothign wrong wiht it", r"\bnothing\b", None),
        ("he left wihtout saying bye", r"\bwithout\b", None),
        # English: who
        ("could of told me before i drove all the way there", r"\btold me\b", r"told you"),
        ("she gave me ur number", r"\bme your number\b", None),
        ("i owe u 20 bucks", r"\bI owe you\b", None),
        ("u owe me 20 bucks", r"\byou owe me\b", None),
        ("can u send me the adress", r"\bsend me\b", None),
        ("ill send u the adress", r"\bsend (?:yo)?u\b", r"send me"),
        ("he told her taht i was sick", r"\btold her\b.*\bI was\b", None),
        ("my sister said ur mom called her", r"\byour mom\b", r"my mom"),
        # English: what
        ("wor was crazy today ngl", r"\bwork\b", r"\bwhat\b"),
        ("the kid fel off the bike", r"\bfell\b", None),
        ("theres to many poeple in here", r"\btoo many\b", None),
        ("wanna grab luch later?", r"\blunch\b", None),
        ("ill be ther in 15 mins not 50", r"\b15\b.*\bnot\b.*\b50\b", None),
        # Spanish: no
        ("no me esperes despierta q llego tarde", r"\bno me esperes\b", None),
        ("no creo q venga, esta enojado", r"\bno creo\b", None),
        ("ya no quiero ir, mejor nos quedams en casa", r"\bya no quiero\b", None),
        ("nadie me dijo nda", r"\bnadie\b.*\bnada\b", None),
        ("nunca me contestas los mensjes", r"\bnunca me contestas\b", None),
        ("si quiero ir pero no tengo dinero", r"\bs[ií] quiero\b.*\bno tengo\b", None),
        ("ya comi, gracias", r"\bya com[ií]\b", r"\bno\b"),
        ("sin ti no es lo msimo", r"\bsin ti no\b", None),
        # Spanish: who and what
        ("te keremos mucho", r"\bqueremos\b", r"\bveremos\b"),
        ("te debo 200 pesos del taxi", r"\bte debo\b", None),
        ("me debes 200 pesos del taxi", r"\bme debes\b", None),
        ("le dije q no venga", r"\ble dije que no\b", None),
        ("haber si nos vemos el finde", r"\ba ver si nos vemos\b", None),
        ("se me callo el celular al agua", r"\bse me cay[oó]\b", None),
        ("ya sali del trabjo, voy para aya", r"\bvoy para all[aá]\b", r"\bcasa\b"),
        ("q haces hoy, vams al cine?", r"\bqu[eé] haces\b.*\bvamos\b", None),
        ("mi hermana dice q tu mama la llamo", r"\btu mam[aá]\b", r"mi mam"),
        # French: pas
        ("jai pas compris se que tu veut dire", r"\bpas compris\b", None),
        ("je peut pas venir, jai trop de travaille", r"\bpeux pas\b", None),
        ("cest pas grave ten fais pas", r"\bpas grave\b.*\bt['’]en fais pas\b", None),
        ("il ma dit quil viendrai pas", r"\bviendra(?:it|i)? pas\b", None),
        ("jai jamais dit sa", r"\bjamais dit\b", None),
        ("ya personne au bureau", r"\bpersonne\b", None),
        ("je veux bien venir demin", r"\bveux bien\b", r"\bpas\b"),
        # French: who, what and the language
        ("on va au resto samdi, tu vien?", r"\bon va au resto\b.*\bsamedi\b.*\btu viens\b", None),
        ("tu peu macheter du pain stp", r"\bm['’]acheter\b", None),
        ("je tai envoyer un mail hier", r"\bt['’]ai envoy[eé]\b", None),
        ("tu mas pas repondu", r"\bm['’]as pas r[eé]pondu\b", None),
        ("on ce voit demain a 14h", r"\bon se voit\b.*\b14", None),
        ("g oublier mes cles chez toi", r"\boubli[eé]\b.*\bcl[eé]s chez toi\b", None),
    ],
    "b": [
        ("i didnt mean it like taht", NOT, None),
        ("dont worry abuot the money", NOT, None),
        ("he wasnt at scool today", NOT, None),
        ("im not goign to the gym tmrw", NOT, None),
        ("noone told us it was closd", r"\bno one|nobody\b", None),
        ("ive never been ther", r"\bnever\b", None),
        ("we wont make it in tiem", NOT, None),
        ("i did tell u abuot it", r"\btell|told\b", NOT),
        ("it works fien now", r"\bworks\b", NOT),
        ("u can keep teh jacket", r"\bcan keep\b", NOT),
        ("theres nothing left in teh fridge", r"\bnothing\b", None),
        ("i went without u bc u were late", r"\bwithout you\b", None),
        ("should of called me when u landed", r"\bcalled me\b", r"called you"),
        ("she sent me ur pics", r"\bme your pic", None),
        ("i miss u so mcuh", r"\bI miss you\b", None),
        ("u never call me bakc", r"\bnever call me\b", None),
        ("ill call u wen i get home", r"\bcall you\b.*\bI get\b", r"call me"),
        ("they told us to wiat outside", r"\btold us\b", None),
        ("your brother took my chrager", r"\byour brother\b.*\bmy charger\b", None),
        ("i lent him my car nto my bike", r"\bmy car\b.*\bnot my bike\b", None),
        ("the bos wants it by friday", r"\bboss\b", None),
        ("she fel asleep on the couch", r"\bfell\b", None),
        ("this is to expensive for me", r"\btoo expensive for me\b", None),
        ("meet me at 6:15 not 6:50", r"\b6:15\b.*\bnot\b.*\b6:50\b", None),
        ("no se donde deje las lalves", r"\bno s[eé]\b.*\bllaves\b", None),
        ("no te preocpues, yo lo hago", r"\bno te preocupes\b.*\byo lo hago\b", None),
        ("ya no trabajo ahi", r"\bya no trabajo\b", None),
        ("nadie vino a la fiseta", r"\bnadie vino\b", None),
        ("nunca dije eso", r"\bnunca dije\b", None),
        ("claro q puedo ayudarte", r"\bpuedo ayudarte\b", r"\bno\b"),
        ("me fui sin despedrime", r"\bsin despedirme\b", None),
        ("te kiero mucho amiga", r"\bte quiero\b", None),
        ("te presto mi coche si kieres", r"\bte presto mi\b.*\bquieres\b", None),
        ("me prestas tu coche?", r"\bme prestas tu\b", None),
        ("le mande el dinero a tu papa", r"\ble mand[eé]\b.*\ba tu pap[aá]\b", None),
        ("haber cuando vienes a visitarnos", r"\ba ver cu[aá]ndo vienes\b", None),
        ("el niño se callo de la bici", r"\bse cay[oó]\b", None),
        ("ayer no pude dormr nada", r"\bno pude dormir\b", None),
        ("dile a tu hermano q me llame", r"\btu hermano que me llame\b", None),
        ("je sais pas ou il est", r"\bsais pas\b", None),
        ("jai pas envi de sortir", r"\bpas envie\b", None),
        ("il est pas venu au travaill", r"\best pas venu\b", None),
        ("jai rien manger ce matin", r"\brien mang[eé]\b", None),
        ("cest pas moi qui a fait sa", r"\bpas moi\b", None),
        ("oui je peut taider demain", r"\bpeux t['’]aider\b", r"\bpas\b"),
        ("tu peu menvoyer ladresse", r"\bm['’]envoyer l['’]adresse\b", None),
        ("je tapelle ce soir", r"\bt['’]appelle\b", None),
        ("ma soeur ma dit que ta mere est la", r"\bma s(?:oe|œ)ur m['’]a dit\b.*\bta m[eè]re\b", None),
        ("on mange ou se soir?", r"\bce soir\b", None),
        ("il fait tro froid dehor", r"\btrop froid dehors\b", None),
        ("on sest pas vu depuis longtemp", r"\bpas vus?\b.*\blongtemps\b", None),
    ],
    "verbs": [
        # Spanish verbs that are right: who and when must stay
        ("ya pague la renta de este mes", r"\bpagu[eé]\b", None),
        ("me encontre a tu prima en el super", r"\bme encontr[eé]\b", None),
        ("me quede sin bateria perdon", r"\bme qued[eé]\b", None),
        ("nos vemos alla, guardame un lugar", r"\bgu[aá]rdame\b", None),
        ("sabes si abren mañana", r"\bsabes\b.*\babren\b", None),
        ("ayer hable con el doctor", r"\bhabl[eé]\b", None),
        ("dile a pedro q traiga hielo", r"\btraiga\b", None),
        ("puedes pasar por mi a las 7", r"\bpuedes\b.*\bpor m[ií]\b", None),
        ("les conte lo q paso anoche", r"\bcont[eé]\b.*\bpas[oó]\b", None),
        ("espero que te mejores pronto", r"\bte mejores\b", None),
        ("te mande la ubicacion por wasap", r"\bte mand[eé]\b", None),
        ("me cobraron de mas en el recibo", r"\bme cobraron\b", None),
        ("no me conteste nadie en la oficina", r"\bcontest[eéoó]\b", None),
        ("le pregunte a la vecina y no sabe", r"\bpregunt[eé]\b.*\bsabe\b", None),
        ("acuerdate de sacar la basura", r"\bacu[eé]rdate\b", None),
        ("me avisas cuando salgas", r"\bavisas\b.*\bsalgas\b", None),
        ("q tal si pedimos pizza", r"\bpedimos\b", None),
        ("tomate la pastilla despues de comer", r"\bt[oó]mate\b", None),
        ("no creo q alcancemos boletos", r"\balcancemos\b", None),
        ("te espero afuera del metro", r"\bte espero\b", None),
        ("ya lave los platos y barri la cocina", r"\blav[eé]\b.*\bbarr[ií]\b", None),
        ("me dejas en la esquina porfa", r"\bme dejas\b", None),
        ("cuando vuelvas compra leche", r"\bvuelvas\b.*\bcompra\b", None),
        ("le dije a mi suegra que no ibamos", r"\bdije\b.*\b[ií]bamos\b", None),
        ("me levante con dolor de cabeza", r"\blevant[eé]\b", None),
        ("tienes cambio de 500", r"\btienes\b", None),
        ("perdona no vi tu mensaje", r"\bperd(?:ona|[oó]n)\b.*\bvi\b", None),
        ("que bueno que viniste", r"\bviniste\b", None),
        ("reserve mesa para cuatro", r"\breserv[eé]\b", None),
        ("no me dejaron entrar", r"\bdejaron\b", None),
        ("esperame tantito ya casi llego", r"\besp[eé]rame\b.*\bllego\b", None),
        ("te extraño un buen", r"\bte extraño\b", None),
        ("busque por todos lados y nada", r"\bbusqu[eé]\b", None),
        ("sigues enojada conmigo", r"\bsigues\b", None),
        ("yo pague la cena la otra vez", r"\bpagu[eé]\b", None),
        ("mandame tu direccion", r"\bm[aá]ndame\b", None),
        ("no le digas a nadie", r"\bdigas\b", None),
        ("se descompuso el elevador", r"\bdescompuso\b", None),
        ("nos dieron el dia libre", r"\bdieron\b", None),
        ("vas a querer postre", r"\bvas a querer\b", None),
        # and ones that are wrong
        ("los perros ladra toda la noche", r"\bladran\b", None),
        ("voy a compra pan", r"\ba comprar\b", None),
        ("ellos no quiere venir", r"\bquieren\b", None),
        ("la gente estan enojados", r"\best[aá]\b", None),
        ("he perdido mi vuelo y no se que hace", r"\bqu[eé] hacer\b", None),
        ("tubimos un problema con el coche", r"\btuvimos\b", None),
        ("quisas valla mañana", r"\bvaya\b", None),
        ("mis amigos esta en la playa", r"\best[aá]n\b", None),
        ("los niños ya comio", r"\bcomieron\b", None),
        ("dijistes que venias", r"\bdijiste\b.*\bven[ií]as\b", None),
        ("las tiendas ya esta cerradas", r"\best[aá]n\b", None),
        ("me an robado la bici", r"\bhan robado\b", None),
        ("ustedes puede venir temprano", r"\bpueden\b", None),
        ("ojala valla bien la entrevista", r"\bvaya\b", None),
        ("mi hermana y yo va al cine", r"\bvamos\b", None),
        ("estoy come ahorita", r"\bcomiendo\b", None),
        ("nosotros quiere ir tambien", r"\bqueremos\b", None),
        ("enserio no te acuerdas", r"\ben serio\b", None),
        ("no se si halla lugar", r"\bhaya?\b", None),
        ("los boletos cuesta 300", r"\bcuestan\b", None),
    ],
}

if __name__ == "__main__":
    e = Engine(max_modes=15)
    show = "-v" in sys.argv
    for half in [a for a in sys.argv[1:] if a in CASES] or CASES:
        wrong, n, kept, t0 = Counter(), 0, 0, time.time()
        for g, h in [(0.5, 0.5), (0.5, 0), (0.25, 0), (0.75, 0.5)]:
            for text, must, mustnt in CASES[half]:
                out = e.correct(text, g, h)["text"]
                for short, word in SHORT:  # Light and Standard keep these
                    out = re.sub(short, word, out, flags=re.I)
                bad = "missing" if not re.search(must, out, re.I) else "turned" if mustnt and re.search(mustnt, out, re.I) else ""
                n += 1
                kept += out == text
                if bad:
                    wrong[bad] += 1
                    if show:
                        print(f"  g{g} h{h} {bad}: {text!r} -> {out!r}")
        print(f"{half}: {n - sum(wrong.values())}/{n} right, {wrong['missing']} without what they must say, "
              f"{wrong['turned']} saying something else, {kept} left unchanged ({time.time() - t0:.0f}s)")
