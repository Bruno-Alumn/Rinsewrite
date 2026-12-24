"""The engine's plain-text rules, without the model: runs anywhere (CI too) in a second."""
import importlib.util
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import draft
import keep
import prompts
import verbs


class Guess(unittest.TestCase):
    """The draft: what the engine expects the model to write (draft.py)."""

    def test_follows_the_grammar_step(self):
        text, hints = "hey i cant find teh keys, r u home", [("teh", ["the"])]
        for grammar, want in [(0, "hey i cant find the keys, r u home"), (1, "hey i can't find the keys, r u home"),
                              (2, "Hey I can't find the keys, r u home."), (3, "Hey I can't find the keys, are you home.")]:
            self.assertEqual(draft.guess(text, "English", grammar, hints), want)
        self.assertEqual(draft.guess("ola q tal", None, 3, []), "Ola q tal.")

    def write(self, target, guess, prompt=45):
        """Writes target the way engine._decode does, with a stand-in for the model that knows
        it by heart. Returns the text and the number of tokens in each pass."""
        ids, texts = {}, []

        def tokens(text):
            for t in re.findall(r"\n| ?\w+| ?[^\w\s]", text):
                if t not in ids:
                    ids[t] = len(texts)
                    texts.append(t)
                yield ids[t]

        target, guess, end = list(tokens(target + "\n</x")), list(tokens(guess + "\n")), list(tokens("</x"))
        ahead, out, passes, queued = draft.Draft(guess, end, texts.__getitem__), [], [], prompt
        while True:
            sent = ahead.next(queued, 200)
            passes.append(queued + len(sent))
            rest = target[len(out) :]
            kept = 0
            while kept < len(sent) and sent[kept] == rest[kept]:
                kept += 1
            # Past a wrong guess it goes on from the guessed word, or agrees if the text doesn't have it.
            pred = rest[: kept + 1]
            for i in range(kept, len(sent)):
                near = [j for j in range(max(0, i - 3), len(rest) - 1) if rest[j] == sent[i]]
                pred.append(rest[near[0] + 1] if near else (sent + end)[i + 1])
            out += rest[: kept + 1]
            if len(out) >= len(target):
                return "".join(texts[t] for t in out[: -len(end) - 1]), passes
            ahead.checked(len(sent), kept, pred)
            queued = 1

    def test_right_guess_takes_one_pass(self):
        text = "Can you send me the address again?"
        self.assertEqual(self.write(text, text), (text, [57]))

    def test_recovers_from_a_wrong_word(self):
        guess = "Hey we should go to the beech tomorrow if its not too cold, what do you think?"
        for target in [guess.replace("beech", "beach"), guess.replace("Hey we", "Hey, we"), guess.replace("the ", ""),
                       guess.replace("Hey we", "We"), guess.replace("go to", "all go to")]:
            text, passes = self.write(target, guess)
            self.assertEqual(text, target)
            self.assertLessEqual(len(passes), 4, (target, passes))

    def test_stops_guessing_when_the_text_is_rewritten(self):
        target = "Our new app makes it easier for teams to work together and get more done."
        text, passes = self.write(target, "Great question - this isn't a tool, its a robust solution that empowers people")
        self.assertEqual(text, target)
        self.assertLess(sum(passes[1:]), 60)

    def test_pass_sizes(self):
        ahead = draft.Draft(list(range(200)), [], lambda t: f" w{t}")
        self.assertEqual(45 + len(ahead.next(45, 500)), 64)  # the rest of the prompt's last block
        self.assertEqual(64 + len(ahead.next(64, 500)), 96)
        self.assertEqual(len(ahead.next(45, 3)), 3)
        self.assertLessEqual(1 + len(ahead.next(1, 500)), 32)


class Mask(unittest.TestCase):
    def kept(self, text):
        masked, kept = keep.mask(text)
        self.assertEqual(keep.unmask(masked, kept), text)
        return list(kept.values())

    def test_finds_what_must_not_change(self):
        for text, want in [
            ("see https://github.com/a/b?tab=coments pls", ["https://github.com/a/b?tab=coments"]),
            ("(see https://en.wikipedia.org/wiki/Foo_(bar)).", ["https://en.wikipedia.org/wiki/Foo_(bar)"]),
            ("www.tiktok.com/@userr/video/7 lol", ["www.tiktok.com/@userr/video/7"]),
            ("goto youtu.be/abc and exmaple.com!", ["youtu.be/abc", "exmaple.com"]),
            ("mail jhon.smtih@gmial-corp.com, ok?", ["jhon.smtih@gmial-corp.com"]),
            ("ask @marcoss_dev in #relase-chanel", ["@marcoss_dev", "#relase-chanel"]),
            ("run `git psuh` or getUserNmae() or my_vaar", ["`git psuh`", "getUserNmae()", "my_vaar"]),
            ("its in ~/Projcts/mian.swift or v2.final.pdf.", ["~/Projcts/mian.swift", "v2.final.pdf"]),
            ("Https://marca.es/a and Www.marca.es ok", ["Https://marca.es/a", "Www.marca.es"]),
            ("mira google.com.mx y bbc.co.uk.", ["google.com.mx", "bbc.co.uk"]),
        ]:
            self.assertEqual(self.kept(text), want, text)
        self.assertEqual(keep.mask("mira google.com.mx")[0], "mira https://a1.com")

    def test_keeps_words_on_the_list(self):
        words = ["Siobhan", "Acme  Corp", "Acme"]
        masked, kept = keep.mask("ask siobhan's boss at ACME corp or acme, not siobhans", words)
        self.assertEqual(masked, "ask `a1`'s boss at `a2` or `a3`, not siobhans")
        self.assertEqual(keep.unmask(masked, kept), "ask Siobhan's boss at Acme Corp or Acme, not siobhans")
        self.assertEqual(keep.mask("see acme.com/siobhan", words)[1], {"https://a1.com": "acme.com/siobhan"})
        self.assertFalse(keep.has_words(keep.mask("siobhan!", words)[0]))

    def test_words_typed_another_way(self):
        def back(text, words):
            return keep.unmask(*keep.mask(text, words))

        # the apostrophe macOS types, and one typed on the list
        self.assertEqual(back("ask o’brien or trader joe's", ["O'Brien", "Trader Joe’s"]), "ask O'Brien or Trader Joe’s")
        # a word that is a file name, a site or a handle still gets its capitals
        self.assertEqual(back("i use next.js, monday.com and @brunoc", ["Next.js", "Monday.com", "@BrunoC"]),
                         "i use Next.js, Monday.com and @BrunoC")
        text = "see next.js.org and acme.com/next.js and @brunoc"  # but not inside a longer link or handle
        self.assertEqual(back(text, ["Next.js", "Acme.com", "BrunoC"]), text)

    def test_typed_text_that_looks_like_a_stand_in(self):
        text = "price a1@a.com and https://real.com/secret, see #a2 or `a10`"
        self.assertEqual(self.kept(text), ["a1@a.com", "https://real.com/secret", "#a2", "`a10`"])
        masked, _ = keep.mask(text)
        self.assertEqual(masked, "price a3@a.com and https://a4.com, see #a5 or `a6`")
        self.assertEqual(keep.lost(masked, masked.replace("https://a4.com", "it")), 1)

    def test_leaves_prose_alone(self):
        for text in ["no puedo.es que estoy malo", "ok.me too", "and/or w/ 24/7 on 12/04/2026", "we r #1 lol @ 5pm",
                     "hello.How are you", "e.g. this", "my iPhone and GitHub", "3.5 million", "WHAT are u doing"]:
            self.assertEqual(self.kept(text), [], text)

    def test_lost(self):
        src = "check https://a1.com and @a2"
        self.assertEqual(keep.lost(src, "Check https://a1.com. And @a2!"), 0)
        self.assertEqual(keep.lost(src, "Did you check https://a1.com and @a2?"), 0)
        self.assertEqual(keep.lost(src, "Check the link and @a2."), 1)
        self.assertEqual(keep.lost(src, "Check https://a1.com/lol and @a2."), 1)
        self.assertEqual(keep.lost(src, "Check https://a1.com, https://a1.com and @a2."), 1)

    def test_nothing_to_correct(self):
        for text in ["", "?", "👍", "555-0142", "https://example.com/teh"]:
            self.assertFalse(keep.has_words(text), text)
        self.assertTrue(keep.has_words("ok"))


class Lines(unittest.TestCase):
    def test_markers(self):
        for line, want in [("  - buy milk", "  - "), ("1. fix", "1. "), ("• x", "• "), ("- [x] done", "- [x] "),
                           ("— Hola", "— "), ("2026. it was", ""), ("-5 degrees", ""), ("hey - you", "")]:
            self.assertEqual(keep.split_marker(line)[0], want, line)

    def test_list_items_gain_no_period(self):
        self.assertEqual(keep.tidy_item("Milk.", "mlik"), "Milk")
        self.assertEqual(keep.tidy_item("Milk.", "mlik."), "Milk.")
        self.assertEqual(keep.tidy_item("Fix it. Then ship.", "fix it then ship"), "Fix it. Then ship.")


class Emoji(unittest.TestCase):
    ENGLAND = "\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f"  # a flag spelled in tag letters

    def test_put_back_where_they_were(self):
        for src, out, want in [
            ("WHAT ARE U DOIGN 😭😭 stopp", "What are you doing? Stop.", "What are you doing? 😭😭 Stop."),
            ("i waited 3 hours 😩", "I waited three hours.", "I waited three hours. 😩"),
            ("👋 hi there", "Hi there.", "👋 Hi there."),
            ("i luv it 😍 see https://a1.com 👀", "I love it. See https://a1.com.", "I love it. 😍 See https://a1.com. 👀"),
            ("same 😛", "Same 😛.", "Same 😛."),
            ("😭 ... ok", "Ok.", "😭 Ok."),
            ("1\ufe0f\u20e3 buy milk 2\ufe0f\u20e3 eggs", "Buy milk, eggs.", "1\ufe0f\u20e3 Buy milk, 2\ufe0f\u20e3 eggs."),
            ("\u23f0 wake up \u203c\ufe0f go \u2b06\ufe0f up", "Wake up. Go up.", "\u23f0 Wake up. \u203c\ufe0f Go \u2b06\ufe0f up."),
            ("come on england " + self.ENGLAND, "Come on England.", "Come on England. " + self.ENGLAND),
            ("name:  x   y 😀", "Name:  x   y", "Name:  x   y 😀"),  # the writer's own spacing stays
        ]:
            self.assertEqual(keep.restore_emoji(out, src), want)


class Humanize(unittest.TestCase):
    def test_keeps_what_people_write(self):
        for text in ["I'm free at 5. Let me know if you want to come.", "Hey! Want me to pick you up?",
                     "Dinner is at 8. Would you like to join us?", "Of course! See you there.",
                     "It costs 5 - 10 dollars.", "My foster dog is so cute.", "We have no leverage here.",
                     "  - buy milk", "   indented", "line\r",
                     "I love Jodie Foster movies and order from Seamless.", "That gives us leverage.",
                     "Open 9am - 5pm, $5 - $10.", "Thanks! — Bob", "Thanks! - Bob"]:
            self.assertEqual(prompts.humanize_post(text), text)

    def test_removes_ai_tells(self):
        for text, want in [
            ("Great question! It's a seamless tool. I hope this helps!", "It's a smooth tool."),
            ("Our plan — robust and simple. Let me know if you have any questions.", "Our plan, solid and simple."),
            ("Absolutely! I can help — just ask.", "I can help, just ask."),
            ("We foster a robust culture and leverage AI.", "We build a solid culture and use AI."),
            ("Our plan — simple. Certainly! Great question! Here it is.", "Our plan, simple. Here it is."),
            ("Our plan — simple. I hope this helps! Let me know if you have any questions.", "Our plan, simple."),
            ("Our plan — simple. I hope this helps with v2.0 of the app. More soon.", "Our plan, simple. More soon."),
            ("Our plan — simple. Feel free to let me know if 2.5 works... Bye.", "Our plan, simple. Bye."),
            ("It isn’t just a tool. I hope this helps!", "It isn't just a tool."),
        ]:
            self.assertEqual(prompts.humanize_post(text), want)

    def test_ranges_and_articles(self):
        self.assertEqual(prompts.humanize_post("Open 9–5, Mon–Fri."), "Open 9-5, Mon-Fri.")
        self.assertEqual(prompts.humanize_post("9am – 5pm, 9 AM – 5 PM, $5–$10, 5%–10%."), "9am-5pm, 9 AM-5 PM, $5-$10, 5%-10%.")
        self.assertEqual(prompts.humanize_post("It's a crucial step."), "It's an important step.")


class Drift(unittest.TestCase):
    def test_novel_numbers(self):
        self.assertEqual(prompts.novel_numbers("call at 3:30pm", "Call at 1:30 pm."), ["1"])
        self.assertEqual(prompts.novel_numbers("at 3pm, $1,249.99", "At 3:00 PM, $1249.99."), [])

    def test_typo_hints(self):
        hints = dict((w, c) for w, c in prompts.typo_hints("danm i reely wath compatance", "English"))
        self.assertEqual(hints["danm"][0], "damn")
        self.assertIn("really", hints["reely"])
        self.assertIn("what", hints["wath"])
        self.assertIn("competence", hints["compatance"])

    def test_hints_prefer_fast_typing_mistakes(self):
        if not prompts._freqs("en") or not prompts._freqs("fr"):
            self.skipTest("no word lists")
        first = {typed: fixes[0] for typed, fixes in prompts.typo_hints(
            "send the invoce and the recipt, my walet is in the libary", "English")}
        self.assertEqual(first, {"invoce": "invoice", "recipt": "receipt", "walet": "wallet", "libary": "library"})
        # French words joined by an apostrophe are looked up apart: "j'ai" is no typo of "jean"
        self.assertEqual(prompts.typo_hints("j'ai oublié de t'envoyer l'adresse, c'est bon", "French"), [])
        self.assertEqual(prompts.typo_hints("j'ai un apel", "French")[0], ("apel", ["appel", "avec", "avez"]))
        # a missing accent first, and the accented spelling before the bare one
        fixes = dict(prompts.typo_hints("tu etais faché, prends la deuxiem", "French"))
        self.assertEqual((fixes["faché"][0], fixes["deuxiem"][0]), ("fâché", "deuxième"))

    def test_slang_is_not_a_typo(self):
        for lang, text in [("English", "tysm hbu? nvm its lowkey my bday ttyl"), ("Spanish", "ntp tkm guey, mandame msj"),
                           ("French", "wsh frr askip tlm vient ajd")]:
            hinted = [typed for typed, _ in prompts.typo_hints(text, lang)]
            self.assertFalse(set(hinted) - {"mandame"}, hinted)

    def test_a_no_that_comes_or_goes(self):
        for src, out, want in [
            ("jai pas compris se que tu veut dire", "J'ai compris ce que tu veux dire.", True),
            ("i do think so", "I don't think so.", True),
            ("me fui sin despedirme", "Me fui despedirme.", True),
            ("no creo q venga", "Creo que venga.", True),
            ("im not mad", "I'm not mad.", False),
            ("i dun wanna go nto today", "I don't want to go, not today.", False),
            ("i no that", "I know that.", False),
            ("are u coming or nah", "Are you coming?", False),
            ("Our app isn't just a tool, it's a platform", "Our app is a platform.", False),
            ("Don't hesitate to reach out", "Reach out.", False),
        ]:
            self.assertEqual(prompts.negation_changed(src, out), want, src)
        self.assertTrue(prompts.turned("could have told me before i left", "I could have told you before I left."))
        self.assertFalse(prompts.turned("me and jake went", "Jake and I went."))

    def test_small_spanish_words(self):
        self.assertEqual(prompts.small_dropped("le dije q no venga", "Dije que no vengo.", "Spanish"), ["le"])
        self.assertEqual(prompts.small_dropped("q haces hoy", "Haces hoy?", "Spanish"), ["q"])
        self.assertEqual(prompts.small_dropped("le voy a decir q si", "Voy a decirle que sí.", "Spanish"), [])
        self.assertEqual(prompts.small_dropped("je le vois", "Je vois.", "French"), [])

    def test_settles_what_is_certain(self):
        for lang, text, want in [
            ("French", "tu mas pas repondu, jai vu ta mere", "tu m'as pas repondu, j'ai vu ta mere"),
            ("French", "tu peu macheter du pain, je tapelle", "tu peux m'acheter du pain, je t'appelle"),
            ("French", "on ce voit se soir, sa va", "on se voit ce soir, ça va"),
            ("French", "il ma dit quil vient, g oublié", "il m'a dit qu'il vient, j'ai oublié"),
            ("French", "un tas de larmes, elle savait que sa selle et ma mere", None),
            ("French", "Laura mange avec ma soeur, tes amis", None),
            ("French", "je suis tanné, la dune est belle, tas vu ce mas", "je suis tanné, la dune est belle, t'as vu ce mas"),
            ("French", "en lavant la voiture de jakob au parking, koi de neuf", "en lavant la voiture de jakob au parking, quoi de neuf"),
            ("French", "le sélecteur, un pull maillé, des chats marbrés et le nautisme", None),
            ("French", "il meut, ils taillent, ça munit, faut saler et dévaluer, 5 metres", None),
            ("French", "Dune est un film, SEK 100", None),
            ("French", "SEK 100, dune part", "SEK 100, d'une part"),
            ("French", "jutilise ton tel, jespere que tu mapelles", "j'utilise ton tel, j'espère que tu m'appelles"),
            ("French", "letat, lecole et lhotel, jattend", "l'etat, l'école et l'hôtel, j'attend"),
            ("Spanish", "el alfabeto kana, una okupa, mis pekes, el komodo", None),
            ("Spanish", "te keremos mucho wapa", "te queremos mucho guapa"),
            ("Spanish", "Haber si vienes para aya, se me callo", "A ver si vienes para allá, se me cayó"),
            ("Spanish", "va a haber que esperar, se callo un rato", None),
            ("Spanish", "se callo por miedo, podría haber quien no venga, puede haber si quieres", None),
            ("Spanish", "el niño se callo de la bici", "el niño se cayó de la bici"),
            ("French", "je mange avec elle ce soir, 100 g râpé, sa marche est lente", None),
            ("French", "sa marche pas, elle ce fait un the", "ça marche pas, elle se fait un the"),
            ("Spanish", "vi un show en Kansas con mi email", None),
            ("English", "could of been worse, theres to many", "could have been worse, theres too many"),
            ("English", "i want to talk, it is up to many people", None),
            (None, "tu mas pas repondu", None),
        ]:
            self.assertEqual(prompts.settle(text, lang), want or text)

    def test_rare_words_are_not_typos(self):
        for lang, text, hinted in [
            ("English", "a trowel and some spackle, frankness, an untrusted certificate", []),
            ("French", "le sélecteur, il faut dévaluer, un chat tacheté", []),
            ("Spanish", "el albañil trajo la escayola, barajar", []),
            ("English", "anther thing i recieve, rlly, trippin", ["anther", "recieve", "rlly", "trippin"]),
            ("Spanish", "no se pede, cuado vienes", ["pede", "cuado"]),
        ]:
            self.assertEqual([w for w, _ in prompts.typo_hints(text, lang)], hinted, text)

    def test_spanish_verbs_stay_as_typed(self):
        for src, out, want in [  # None: the model's change stands
            ("ya vistes el video que te mande", "Ya viste el video que te manda", "Ya viste el video que te mande"),
            ("tu crees que llueva hoy", "Tú cree que llueva hoy", "Tú crees que llueva hoy"),
            ("ya esta la comida vengan", "Ya está la comida, vienen", "Ya está la comida, vengan"),
            ("oigan les aviso que", "Oigan los avisos que", "Oigan les aviso que"),
            ("dile q me llame", "Dile que me llamaré", "Dile que me llame"),
            ("has visto el partido", "Ha visto el partido", "Has visto el partido"),
            ("yo mande el correo", "Yo mando el correo", "Yo mande el correo"),
            ("deje las llaves en la mesa", "Déjale las llaves en la mesa", "Deje las llaves en la mesa"),
            ("le pregunte a la vecina", "Pregúntale a la vecina", "Le pregunte a la vecina"),
            ("tomate la pastilla", "Tomé la pastilla", "Tomate la pastilla"),
            ("me dejas en la esquina porfa", "Dejas en la esquina por favor", "Me dejas en la esquina por favor"),
            ("hoy le dije a mi suegra", "Hoy dije a mi suegra", "Hoy le dije a mi suegra"),
            ("me me gusta", "Me gusta", None), ("ya me voy a irme", "Ya voy a irme", None),
            ("me puedes ayudar", "Puedes ayudarme", None), ("da me eso", "Dame eso", None),
            ("los chavos de la oficina quiere ir", "Los chavos de la oficina quieren ir", None),
            ("tengo que recoger a los niño", "Tengo que recoger a los niños", None),
            ("voy a come algo", "Voy a comer algo", None), ("he come mucho", "He comido mucho", None),
            ("los niños ya comio", "Los niños ya comieron", None), ("ya barri la cocina", "Ya barra la cocina", "Ya barri la cocina"),
            ("ayer voy al cine", "Ayer fui al cine", None), ("yo quiere ir", "Yo quiero ir", None),
            ("tu no sabe lo que dices", "No sabes lo que dices", None),
            ("espero que estas bien", "Espero que estés bien", None),
            ("quiero que vienes conmigo", "Quiero que vengas conmigo", None),
            ("la gente dicen que si", "La gente dice que sí", None),
            ("los trabajo son duros", "Los trabajos son duros", None),
            ("ya se fue la luz otra ves", "Ya se fue la luz otra vez", None),
        ]:
            self.assertEqual(verbs.as_typed(src, out, "Spanish"), want or out, src)
        self.assertEqual(verbs.as_typed("me mandas eso", "Me manda eso", "Spanish", formal=True), "Me manda eso")
        self.assertEqual(verbs.as_typed("jai manger", "J'ai mangé", "French"), "J'ai mangé")

    def test_spanish_verbs_that_need_no_judgement(self):
        for text, want in [
            ("me a pasado, no e visto nada", "me ha pasado, no he visto nada"),
            ("se me olvido decirte, se te cayo", "se me olvidó decirte, se te cayó"),
            ("ellos no quiere venir", "ellos no quieren venir"),
            ("mis papas viene el sabado", "mis papas vienen el sabado"),
            ("mi hermana y yo va al cine", "mi hermana y yo vamos al cine"),
            ("tu siempre llega tarde, tu no me quiere", "tu siempre llegas tarde, tu no me quieres"),
            ("tu mamá viene, tu tele está rota", None),
            ("no hiba a decir nada, que valla bien", "no iba a decir nada, que vaya bien"),
            ("una de ellas tiene razón, los lunes viene mi mamá", None),
            ("el hijo de mis vecinos viene, a mis papás le gusta", None),
            ("ya a las 5, que a veces no, no a todos les gusta", None),
            ("se me hace raro, se lo dije, la valla es alta, el iva a pagar", None),
        ]:
            self.assertEqual(verbs.settle(prompts.settle(text, "Spanish"), "Spanish"), want or text)

    @unittest.skipUnless(importlib.util.find_spec("lingua"), "needs the engine's packages")
    def test_language_of_short_messages(self):
        for text, want in [("on va au resto samdi, tu vien?", "French"), ("on part a quwelle heure", "French"),
                           ("me voy al cine con tu hermano", "Spanish"), ("we go to the resto on sunday", "English")]:
            self.assertEqual(prompts.detect_lang(text), want, text)

    def test_who_is_speaking(self):
        for src, out, flipped, lost in [
            ("me avisas cuando llegues", "Te aviso cuando llegues.", True, ["me"]),
            ("me debes una comida", "Debes una comida.", False, ["me"]),
            ("je te dois 20 euros", "Je dois 20 euros.", False, ["te"]),
            ("me puedes ayudar", "Puedes ayudarme?", False, []),
            ("can u call me", "Can you call me?", False, []),
            ("me and him was late", "He and I were late.", False, []),
            ("tu m'aides samedi", "Tu aide samedi.", False, ["m'aides"]),
            ("elle t'attend", "Elle attend.", False, ["t'attend"]),
            ("t'as besoin de moi", "Tu as besoin de moi.", False, []),
            ("i don't know", "I do not know.", False, []),
            ("tu peux venir", "Vous pouvez venir.", False, []),
        ]:
            self.assertEqual(prompts.person_changed(src, out), flipped, src)
            self.assertEqual(prompts.person_words(src, out), lost, src)
            self.assertEqual(prompts.person_dropped(src, out), bool(lost), src)
        # Spanish leaves "yo" out all the time
        self.assertFalse(prompts.person_dropped("yo voy al cine", "Voy al cine."))

    def test_clean(self):
        for out, src, want in [
            ("100% sure, 100x better.", "100 percent sure, 100x better", "100% sure, 100x better."),
            ("I worked 100% this month.", "i worked 100h this month", "I worked 100h this month."),
            ("It's 50% off.", "its 50% off", "It's 50% off."),
            # the model's notes, closed or cut short; the writer's own brackets stay
            ("Voy al super necesitas algo? (This seems like a typo or incomplete sentence; I'll keep",
             "voy al super necesitas algo", "Voy al super necesitas algo?"),
            ("Ok. (This seems like a typo; I'll keep it.)", "ok", "Ok."),
            ("See you at 6 (or 7).", "see u at 6 (or 7)", "See you at 6 (or 7)."),
            ("¿Vienes?", "vienes?", "Vienes?"),
        ]:
            self.assertEqual(prompts.clean(out, src), want)
        self.assertTrue(prompts.has_note("Ok. (This seems", "ok"))
        self.assertFalse(prompts.has_note("At 6 (or 7).", "at 6 (or 7)"))
        self.assertTrue(prompts.same_words("voy al super, necesitas algo", "Voy al súper. Necesitas algo?"))
        self.assertFalse(prompts.same_words("voy al super", "Voy a super"))


if __name__ == "__main__":
    unittest.main()
