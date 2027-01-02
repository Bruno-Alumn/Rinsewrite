"""The engine's plain-text rules, without the model: runs anywhere (CI too) in a second."""
import importlib.util
import os
import re
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import accents
import agree
import draft
import keep
import light
import minimal
import others
import french
import prompts
import shorthand
import typed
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


class Capitals(unittest.TestCase):
    def test_a_message_in_capitals(self):
        self.assertTrue(keep.shouted("CALL ME WEHN U GET HOEM https://a1.com"))
        for text in ["NASA", "OK LOL", "I AM Here now", "12:30"]:
            self.assertFalse(keep.shouted(text), text)
        self.assertEqual(keep.shout("call me at https://a1.com ñu"), "CALL ME AT https://a1.com ÑU")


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

    def test_other_alphabets(self):
        for text, kept in [("helo 你好 how are yuo", ["你好"]), ("他 said hi to yuo", ["他"]), ("hello你好", ["hello你好"]), ("me encanta שלום לכם jaja", ["שלום לכם"]),
                           ("привет means helo", ["привет"]), ("田中さん is hapy", ["田中さん"]),
                           ("meeting on 10月5日 ok", ["10月5日"]), ("my bday is 5월 3일", ["5월 3일"]), ("home网络 is down", ["home网络"]), ("iphone手机壳", ["iphone手机壳"]), ("a letter from Λευτέρης", ["Λευτέρης"])]:
            masked, back = keep.mask(text)
            self.assertEqual(list(back.values()), kept)
            self.assertEqual(keep.unmask(masked, back), text)
        for text in ["mаke it so", "5µm wide", "são paulo", "façade", "it was ฿250", "40฿ each", "about 5 Ω", "the α is smal"]:  # the first "а" is a Russian one
            self.assertEqual(keep.mask(text), (text, {}))
        self.assertEqual(keep.without_tokens("see x.com/a 你好 there"), "see   你好 there")
        self.assertEqual(others.name("привет, как дела"), "another alphabet")

    def test_an_accent_too_many(self):
        for text in ["ça vá", "voy à casa", "nos vemos à la salida", "está nochè no", "a demaìn"]:
            self.assertIsNone(others.name(text), text)
        self.assertEqual(others.parts("she has à dog and à cat", "English"), [("she has à dog and à cat", "English")])

    def test_long_keys_are_quick(self):  # 1.1.6 needed half a minute for one of 20,000 letters
        started = time.process_time()
        for text in ["a" * 6000, "a-" * 3000, "a." * 3000, "1" * 6000, "-_" * 3000]:
            keep.mask(text)
        keep.around_faces("i <3 " * 3000)
        self.assertLess(time.process_time() - started, 2)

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

    def test_breaks(self):
        self.assertEqual(keep.BREAKS.split("a\x0bb\x0cc\x85d\r\ne")[::2], list("abcde"))

    def test_a_long_paragraph_is_cut_between_sentences(self):
        text = " ".join(f"This is sentence number {i}, isn't it?  And so on." for i in range(60))
        parts = keep.portions(text, 1000)
        self.assertEqual("".join(a + b for a, b in parts), text)
        self.assertTrue(all(a[-1] in ".?" and 300 < len(a) <= 1000 for a, _ in parts))
        for text in ["short. text.", "no end " * 300]:
            self.assertEqual(keep.portions(text, 1000), [(text, "")])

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
            ("thats 🆒 send me an 🆗", "That's 👋, send me an 👋.", "That's 🆒, send me an 🆗."),  # taken for others
            ("vote 👎🏿 not 👍🏿", "Vote 👎, not 👍.", "Vote 👎🏿, not 👍🏿."), ("we \U0001f3f3\ufe0f\u200d\U0001f308 are", "We 🌈 are.", "We \U0001f3f3\ufe0f\u200d\U0001f308 are."),
            ("blood type \U0001f170\ufe0f is common", "Blood type is common.", "Blood type \U0001f170\ufe0f is common."), ("go back \u21a9\ufe0f", "Go back.", "Go back. \u21a9\ufe0f"),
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


class Languages(unittest.TestCase):
    """Which language a message is in (others.py)."""

    def test_names_what_is_not_corrected(self):
        for text, name in [("estic molt cansada avui", "Catalan"), ("oi tudo bem? to chegando em 5 minutos", "Portuguese"), ("ci vediamo domani sera a casa mia", "Italian"),
                           ("bis morgen dann, ich freue mich", "German"), ("привет как дела", "another alphabet")]:
            self.assertEqual(others.name(text), name, text)
        for text in ["i cant come tmrw sry", "no me llego el correo", "jsuis en retard dsl", "ok", "lol", "que tal el weekend?", "tahts not waht i siad", "wey no manches", "", "12:30"]:
            self.assertIsNone(others.name(text), text)

    def test_two_or_three_words_of_another_language(self):
        for text, name in [("tinc fam", "Catalan"), ("vull divertir-me", "Catalan"), ("quero desaparecer", "Portuguese"), ("non offenderti", "Italian"),
                           ("Són increïbles.", "Catalan"), ("L'aigua és vida.", "Catalan"), ("què fas", "Catalan"), ("Vocês são curiosas.", "Portuguese"), ("Marie é francesa.", "Portuguese"),
                           ("È un cardiologo.", "Italian"), ("Negò la voce.", "Italian"), ("Schließ die Tür!", "German")]:
            self.assertEqual(others.name(text), name, text)
        for text in ["im so tierd", "qué día es", "mas tarde", "me tiene harta", "i lvoe you", "ça va aller", "on y va", "no te preocupes", "sounds good",
                     "està lloviendo", "què te pasa", "trés bien", "à toi aussi", "él no viene", "tu et moi", "déjà vu", "a tí también", "où es tu"]:
            self.assertIsNone(others.name(text), text)

    def test_parts_of_a_mixed_message(self):
        for text, main, langs in [("que tal el weekend? we went to la playa", "Spanish", ["Spanish", "English", "Spanish"]), ("vale pues nos vemos at the station", "Spanish", ["Spanish", "English"]),
                                  ("i miss you ma belle on se voit bientot", "French", ["English", "French"]), ("moltes gracies por todo de verdad", "Spanish", [None, "Spanish"]),
                                  ("tu mas pas repondu", "French", ["French"]), ("tu las vu hier", "French", ["French"]), ("samis dog started barking", "English", ["English"]),
                                  ("mandame el file cuando puedas", "Spanish", ["Spanish"]), ("Che, papá está furioso", "Spanish", ["Spanish"])]:
            pieces = others.parts(text, main)
            self.assertEqual("".join(piece for piece, _ in pieces), text)
            self.assertEqual([lang for _, lang in pieces], langs, pieces)

    def test_joins_what_was_corrected_apart(self):
        self.assertEqual(others.join(["im so ", "cansado de esto"], ["I'm so.", "Cansado de esto."]), "I'm so cansado de esto.")
        self.assertEqual(others.join(["que tal? ", "we went home"], ["Qué tal?", "We went home."]), "Qué tal? We went home.")
        self.assertEqual(others.join(['he said "', 'no quiero pagar mas" ', "and left"], ['He said "', 'No quiero pagar más".', "And left."]), 'He said "no quiero pagar más" and left.')
        self.assertEqual(others.join(["pan y huevos... ", "and dont forget the food"], ["Pan y huevos...", "Don't forget the food."]), "Pan y huevos... and don't forget the food.")
        self.assertEqual(others.join(["mi hermana ", "is gonna be late"], ["Mi hermana.", "He's gonna be late."]), "Mi hermana is gonna be late.")
        self.assertEqual(others.join(["la cosa ", "is that's not mine"], ["La cosa.", "That's not mine."]), "La cosa is that's not mine.")

    def test_a_message_is_never_cut_inside_a_link(self):
        for text, want in [("llamame al 612345678 or send me an email to ana@acme.com cuando puedas", "ana@acme.com"), ("mira https://a.com/this-is-the-best-post/la-casa que te parece", "https://a.com/this-is-the-best-post/la-casa"),
                           ("hablamos mañana en la oficina, src/the-user-page/index.tsx is broken again", "src/the-user-page/index.tsx")]:
            masked, kept = keep.mask(text)
            pieces = [keep.unmask(piece, kept) for piece, _ in others.parts(masked, "Spanish")]
            self.assertEqual("".join(pieces), text)
            self.assertTrue(any(want in piece for piece in pieces), pieces)
        self.assertTrue(pieces[-1].startswith("src"), pieces)

    def test_a_name_or_one_word_is_no_other_language(self):
        for text in ["hi david", "salut joan", "hola marc", "non", "ah non", "onde andas", "cachai o no po", "merci bien", "do me a favor", "no les critiques", "a que hora cenas", "espero que ganes", "es hora de que te cases"]:
            self.assertIsNone(others.name(text), text)
        self.assertEqual(others.parts("we goed home early", "English"), [("we goed home early", "English")])
        for text, name in [("heel goed", "Dutch"), ("obrigado", "Portuguese"), ("bon dia", "Catalan"), ("danke schön", "German")]:
            self.assertEqual(others.name(text), name, text)

    def test_borrowed_words(self):
        for text, code, words in [("no puedo mas con este homework", "es", ["homework"]), ("je suis so tired la", "fr", ["tired"]), ("we went to la playa", "en", ["playa"]),
                                  ("mi roomate no esta", "es", ["roomate"]), ("the homwork is late", "en", []), ("tengo hambre", "es", [])]:
            self.assertEqual([text[i:].split()[0] for i in sorted(others.borrowed(text, code))], words, text)


class Drift(unittest.TestCase):
    def test_novel_numbers(self):
        self.assertEqual(prompts.novel_numbers("call at 3:30pm", "Call at 1:30 pm."), ["1"])
        self.assertEqual(prompts.novel_numbers("at 3pm, $1,249.99", "At 3:00 PM, $1249.99."), [])

    def test_hecho_is_no_form_of_hechar(self):  # with "hechar" among the words, "esta hecho" lost its accent
        self.assertEqual(accents.settle("el pan esta hecho de trigo", "Spanish"), "el pan está hecho de trigo")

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
        self.assertEqual(prompts.typo_hints("tu me rapportes du pain", "French"), [])
        self.assertEqual(prompts.typo_hints("oat milk in a wok", "English"), [])
        self.assertEqual(prompts.typo_hints("mi amiga genny", "Spanish"), [])  # a name: "gente" was offered
        # One of the prompt's examples has this word: other hints for it change what the model writes in every language.
        self.assertIn("Likely typos: llege → llegue or llegó or luego\n", prompts.prefix(0))
        self.assertEqual(accents.settle("Bonne courage !", "French"), "Bon courage !")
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
            ("Spanish", "cuando llege, que me pagen y que empieze ya", "cuando llegue, que me paguen y que empiece ya"),
            ("Spanish", "Vezes, luzes, hize, cojer, recojer, jente, elejir, elije", "Veces, luces, hice, coger, recoger, gente, elegir, elige"),
            ("Spanish", "busce y saqe, vergenza, averige, le dige", "busque y saque, vergüenza, averigüe, le dije"),
            ("Spanish", "yo saqe la basura. ya la apage. ayer no te page", "yo saqué la basura. ya la apagué. ayer no te pagué"),
            ("Spanish", "quiere que yo saqe la basura, si ya apage da igual", "quiere que yo saque la basura, si ya apague da igual"),
            ("Spanish", "cerrá la caja, un coce, mil grazie, el garage, zebra, un page, Llege", None),
            ("Spanish", "Jiro quiere agua, y jime y marce también", None),
            ("Spanish", "Jerald no viene", None),
            ("Spanish", "Jente que no llega", "Gente que no llega"),
            ("Spanish", "Gimenez y Geronimo, hablé con gimenez y jeronimo", None),
            ("Spanish", "un jiron de tela", None),
            ("Spanish", "el método gets devuelve una línea", None),
            ("Spanish", "ya haze mucho calor, yo porqe no sabía nada", "ya hace mucho calor, yo porque no sabía nada"),
            ("Spanish", "ya no me kree nada, mi amiga gimena, hablé con genny, jerardo", "ya no me cree nada, mi amiga Gimena, hablé con Genny, Jerardo"),
            ("Spanish", "@gimena, #genny, gimena@uni.es, gimena.com, GIMENA", None),
            ("Spanish", "voy a jijon, vivo en jijon, el señor jijon, fueron a jijon", "voy a Gijón, vivo en Gijón, el señor Jijón, fueron a Gijón"),
            ("Spanish", "dile que te page ayer no pudo, el parámetro ?user=gimena&q=vezes, @jijon", None),
            ("Spanish", "dile que te page ayer", "dile que te pagué ayer"),
            ("Spanish", "asique nada, derepente, porfabor, ya savemos", "así que nada, de repente, por favor, ya sabemos"),
            ("Spanish", "bamos sin vateria, no quiero hecharlo a perder", "vamos sin batería, no quiero echarlo a perder"),
            ("Spanish", "Asique nada. Bamos ya. ¿Bamos?", "Así que nada. Vamos ya. ¿Vamos?"),
            ("Spanish", "no me heches la culpa, lo han hechado, hechándole ganas", "no me eches la culpa, lo han echado, echándole ganas"),
            ("Spanish", "está hecha, los hechos, dicho y hecho, hechas a mano, hechizo", None),
            ("Spanish", "Me HECHARON ayer, no me HECHES la culpa, ASIQUE nada", "Me echaron ayer, no me eches la culpa, así que nada"),
            ("Spanish", "Vateria baja. me hechan, nos hechamos, hechale sal, hechándoselo", "Batería baja. me echan, nos echamos, echale sal, echándoselo"),
            ("Spanish", "Anne Heche, ?q=asique&b=vateria, ?jijon=1, asique.es, bamos=true, sin-vateria", None),
            ("Spanish", "dile que te page ayer por bizum", "dile que te pagué ayer por bizum"),
            ("Spanish", "HECHARON A MI JEFE", "ECHARON A MI JEFE"),
            ("Spanish", "aveces voy, alomejor no, esque no sé, estoy deacuerdo", "a veces voy, a lo mejor no, es que no sé, estoy de acuerdo"),
            ("Spanish", "sinembargo, apesar de todo, atravez de, almenos, talves", "sin embargo, a pesar de todo, a través de, al menos, tal vez"),
            ("Spanish", "donde as dejado las llaves, as visto mi móvil, por qué no as venido", "donde has dejado las llaves, has visto mi móvil, por qué no has venido"),
            ("Spanish", "tengo un as guardado, el as perdido, un as de la cocina, que as de copas", None),
            ("Spanish", "HECHAR A LUIS", "ECHAR A LUIS"),
            ("Spanish", "héchame una mano, voy a HECHAR una siesta (Asique nada)", "échame una mano, voy a echar una siesta (Así que nada)"),
            ("Spanish", "?vezes=2, ?q=hechar, hechar=true", None),
            ("English", "what's the whether like, the whether is nice", "what's the weather like, the weather is nice"),
            ("English", "the whether or not question, i asked whether it is nice", None),
            ("Spanish", "el señor Bamos, asta, ambre, un hecho, lo hecha", None),
            ("Spanish", "te page ayer, si te page ayer", "te pagué ayer, si te pagué ayer"),
            ("Spanish", "no te page ayer, hola te page anoche, ya te page", "no te pagué ayer, hola te pagué anoche, ya te pagué"),
            ("Spanish", "dile que, por favor, te page, lo que te page la semana pasada, cuando te page, si ya te page", None),
            ("Spanish", "no sé si me page hoy, si me page te invito, no sé si ya me page, no te page, me page, la home page", None),
            ("Spanish", "no sé si llege mañana, dime si te llege el correo", "no sé si llegue mañana, dime si te llegue el correo"),
            ("Spanish", "son 100 euros, iva a parte, ay muchas gracias", None),
            ("Spanish", "ya se apage la luz sola", "ya se apague la luz sola"),
            ("Spanish", "ya se lo entrege, ya le page y ayer averige todo", "ya se lo entregué, ya le pagué y ayer averigüé todo"),
            ("Spanish", "prozesó los datos, marqé el número y apagé la luz, paraplégico", "procesó los datos, marqué el número y apagué la luz, parapléjico"),
            ("Spanish", "espero q ya llege, quizás ya llege, aunqe ya llege tarde", "espero q ya llegue, quizás ya llegue, aunque ya llegue tarde"),
            ("Spanish", "quiere q yo saqe la basura", "quiere q yo saque la basura"),
            ("Spanish", "Fabrizio ganó, el lazio y maurizio, un zine de jive", None),
            ("Spanish", "Maurizio vino", None),
            ("Spanish", "Kedamos mañana", "Quedamos mañana"),
            ("Spanish", "Haber si vienes para aya, se me callo", "A ver si vienes para allá, se me cayó"),
            ("Spanish", "va a haber que esperar, se callo un rato", None),
            ("Spanish", "se callo por miedo, podría haber quien no venga, puede haber si quieres", None),
            ("Spanish", "el niño se callo de la bici", "el niño se cayó de la bici"),
            ("Spanish", "mis papas y mi mama, las papas fritas, el papa", "mis papás y mi mamá, las papas fritas, el papa"),
            ("French", "tes parti, tes la, tes cles, desole", "t'es parti, t'es là, tes cles, désolé"),
            ("French", "je mange avec elle ce soir, 100 g râpé, sa marche est lente", None),
            ("French", "sa marche pas, elle ce fait un the", "ça marche pas, elle se fait un thé"),
            ("Spanish", "vi un show en Kansas con mi email", None),
            ("English", "could of been worse, theres to many", "could have been worse, there's too many"),
            ("English", "i want to talk, it is up to many people", None),
            (None, "tu mas pas repondu", None),
        ]:
            self.assertEqual(prompts.settle(text, lang), want or text)

    def test_misspellings_the_word_lists_have(self):
        for lang, typed_, meant in [("English", "i definately recieved it", "i definitely received it"), ("Spanish", "me conosco el camino", "me conozco el camino"),
                                    ("French", "rapelle moi toujour", "rappelle-moi toujours")]:
            self.assertEqual(prompts.settle(typed_, lang), meant)
        self.assertEqual(prompts.typo_hints("wierd", "English"), [("wierd", ["weird"])])
        self.assertEqual(prompts.typo_hints("can we resheduel", "English"), [("resheduel", ["reschedule"])])
        for lang, real in [("Spanish", "nadaste calbotes traducirías vestidito"), ("French", "nagerai suspectais"), ("English", "speechlessly sublimest")]:  # not in the lists
            self.assertEqual(prompts.typo_hints(real, lang), [])

    def test_settles_more(self):
        for lang, rows in {
            "English": [("bring a umbrella", "bring an umbrella"), ("a used car and a url", None), ("she's more taller than me", "she's taller than me"), ("we need more older people", None),
                        ("lived here since 5 years", "lived here for 5 years"), ("it began since 5 years ago", None), ("i seen him yesterday", "i saw him yesterday"), ("have i seen him", None), ("haven't i seen you before", None),
                        ("since ten years later you'll regret it", None), ("how much does the tickets cost", "how much do the tickets cost"), ("how much does the bus cost", None),
                        ("who's coat is this", "whose coat is this"), ("who's coming is that ok", None), ("there car broke down", "their car broke down")],
            "Spanish": [("creo que deje la puerta abierta", "creo que dejé la puerta abierta"), ("no creo que deje el trabajo", None), ("quieres que te lleve", None), ("ya llegue a casa", "ya llegué a casa"),
                        ("espero que ya llegue", None), ("parece que este no va", None), ("me falto el agua", "me faltó el agua"), ("no puedo tengo dentista", "no puedo, tengo dentista"),
                        ("que pena", "qué pena"), ("dice que pena", None), ("oye donde estas", "oye dónde estás"),
                        ("ya estas listo", "ya estás listo"), ("estas mal hechas", None), ("esta lloviendo", "está lloviendo"), ("esta cuando", None), ("esta loca", None),
                        ("a que ora es", "a qué hora es"), ("se me olbido pagar", "se me olvidó pagar"), ("que haces hoy", "qué haces hoy")],
            "French": [("jachete pas", "j'achète pas"), ("jtrouve pas", "je trouve pas"), ("jtappelle", "je t'appelle"), ("jmen occupe", "je m'en occupe"), ("ya plus de lait", "y a plus de lait"),
                       ("jai perdue mon sac", "j'ai perdu mon sac"), ("la bague que j'ai perdue le jour", None), ("ils sont deja coucher", "ils sont déjà couchés"), ("en pane", "en panne"),
                       ("jaimerai bien partir", "j'aimerais bien partir"), ("mets toi a laise", "mets-toi à l'aise"), ("jai trop hate", "j'ai trop hâte"),
                       ("jespere que ta passer", "j'espère que t'as passé"), ("je shis indien", None), ("lexperience", "l'expérience"), ("il ma appeler", "il m'a appelé"), ("elle est pas la", "elle est pas là"), ("donne la", None),
                       ("on se rejoin devant", "on se rejoint devant"), ("il vien", "il vient")]}.items():
            for typed_, meant in rows:
                self.assertEqual(accents.settle(typed_, lang), meant or typed_)

    def test_light_and_standard_keep_shorthand(self):
        for code, src, out, want in [
            ("en", "i left it at ur place can u bring it tmrw", "I left it at your place. Can you bring it tomorrow?", "I left it at ur place. Can u bring it tmrw?"),
            ("en", "idk what's up", "I don't know what is up.", "Idk what's up."), ("en", "its been 2 weeks", "It's been two weeks.", "It's been 2 weeks."),
            ("en", "you know u can", "You know you can.", "You know u can."),
            ("es", "que haces el finde", "¿Qué haces el fin de semana?", "¿Qué haces el finde?"), ("fr", "t'as eu mon mail", "Tu as eu mon e-mail ?", "T'as eu mon mail ?")]:
            self.assertEqual(shorthand.as_typed(src, out, code), want)

    def test_written_out_for_the_model(self):
        for code, text, model, out, want in [
            ("fr", "ya plus de lait", "il y a plus de lait", "Il y a plus de lait.", "Y a plus de lait."), ("fr", "on y a mis du sel", "on y a mis du sel", "", ""),
            ("fr", "comme dab", "comme d'habitude", "Comme d'habitude.", "Comme dab."), ("es", "algo pal desayuno", "algo para el desayuno", "Algo para el desayuno.", "Algo pal desayuno."),
            ("es", "q haces hoy", "qué haces hoy", "Qué haces hoy?", "Q haces hoy?"), ("es", "dile q venga", "dile q venga", "", ""),
            ("en", "u free sat night", "u free saturday night", "U free Saturday night?", "U free sat night?"), ("en", "i sat down in the sun", "i sat down in the sun", "", "")]:
            written, used = shorthand.write_out(text, code)
            self.assertEqual(written, model)
            self.assertEqual(shorthand.put_back(out, used, 2), want)
        self.assertEqual(shorthand.put_back("Il y a plus de lait.", shorthand.write_out("ya plus de lait", "fr")[1], 3), "Il y a plus de lait.")

    def test_numbers_that_go_missing(self):
        self.assertEqual(prompts.lost_numbers("can u 100% confirm by 5", "Can you confirm by five?"), ["100"])
        self.assertEqual(prompts.lost_numbers("me and 2 friends at 7:30", "Me and two friends at 7:30"), [])

    def test_a_day_nobody_mentioned(self):
        self.assertEqual(typed.as_typed("on mange quoi ce soir", "Aujourd'hui, on mange quoi ce soir ?", "French", 2, 1), "On mange quoi ce soir ?")
        self.assertEqual(typed.as_typed("ajd on mange quoi", "Aujourd'hui, on mange quoi ?", "French", 3, 1), "Aujourd'hui, on mange quoi ?")
        self.assertEqual(prompts.novel_words("on mange quoi", "On mange quoi aujourd'hui ?"), ["aujourd'hui"])
        self.assertEqual(prompts.novel_words("see u tmrw", "See you tomorrow"), [])

    def test_rules_leave_what_is_right(self):
        """From a review: each rule beside what it must not touch."""
        for lang, src, want in [
            ("French", "j'ai remercie ton pere", "j'ai remercié ton père"), ("French", "il a apprecie le repas", "il a apprécié le repas"),
            ("French", "j'ai envie des frites", None), ("French", "j'ai perdue mon sac", "j'ai perdu mon sac"),
            ("French", "quand tu viendras j'aimerai te montrer la ville", None), ("French", "j'aimerai te montrer la ville", "j'aimerais te montrer la ville"), ("French", "j'aimerai savoir quand tu rentres", "j'aimerais savoir quand tu rentres"), ("French", "je m'on fous", "je m'en fous"),
            ("Spanish", "entiendo que quieres irte", None), ("Spanish", "no entiendo que pasa", "no entiendo qué pasa"),
            ("Spanish", "cuando estoy nerviosa me toco el pelo", None), ("Spanish", "me toco pagar otra vez", "me tocó pagar otra vez"),
            ("Spanish", "siempre lo dejo en visto", None), ("Spanish", "me dejo en visto", "me dejó en visto"),
            ("Spanish", "revisa lo que te paso por correo", None), ("Spanish", "no sabes lo que me paso ayer", "no sabes lo que me pasó ayer"),
            ("Spanish", "no sabes lo que me paso en el trabajo", "no sabes lo que me pasó en el trabajo"), ("Spanish", "lo que me paso el dia haciendo", "lo que me paso el día haciendo"), ("Spanish", "lo que me paso por el forro", None),
            ("Spanish", "lo que te paso ayer fue horrible", "lo que te pasó ayer fue horrible"), ("Spanish", "lo que le paso por correo", None), ("Spanish", "lo que te paso a ti es mi numero", "lo que te paso a ti es mi número"), ("Spanish", "lo que le paso por bizum", None),
            ("Spanish", "cuando escribe ella la dejo en visto", None), ("Spanish", "todas las noches le toco a ella el piano", None), ("Spanish", "desde ayer me toco la herida", None), ("Spanish", "me falto el respeto", "me faltó el respeto"), ("Spanish", "le falto el respeto", None), ("Spanish", "me falto comprar leche", "me faltó comprar leche"),
            ("Spanish", "no te falto al respeto", None), ("Spanish", "creo que tarde o temprano va a pasar", None), ("Spanish", "ya deje de molestar", None),
            ("Spanish", "creo que deje la estufa prendida", "creo que dejé la estufa prendida"), ("Spanish", "me pille un resfriado", "me pillé un resfriado"),
            ("Spanish", "pon estas aqui y las otras alla", "pon estas aquí y las otras allá"), ("Spanish", "ya estas aqui", "ya estás aquí"),
            ("Spanish", "mi hermano hacia el final se cayo", "mi hermano hacia el final se cayó"), ("Spanish", "mi abuela hacia el mejor pozole", "mi abuela hacía el mejor pozole"),
            ("Spanish", "nos vemos mas tarde", "nos vemos más tarde"), ("Spanish", "a que hora cenas", "a qué hora cenas"),
            ("English", "it saves time and lets teams work faster", None), ("English", "so lets meet at 5", "so let's meet at 5"),
            ("English", "since two weeks is too long", None), ("English", "he works at the Wellcome Trust", None), ("English", "plan a includes breakfast", None),
            ("English", "i have a idea", "i have an idea"), ("English", "there mom i did it", None), ("English", "what time does the mcdonalds close", None),
        ]:
            self.assertEqual(accents.settle(src, lang), want or src)

    def test_a_skipped_sentence(self):
        text = "je suis la. je n'ai aucune idée de ce que je dois dire. je sais que tu viens."
        self.assertTrue(prompts.skipped(text, "Je suis là. Je sais que tu viens."))
        self.assertFalse(prompts.skipped(text, "Je suis là. Je n'ai aucune idée de quoi dire. Je sais que tu viens."))
        parts = keep.portions(text, len(text) // 2)
        self.assertGreater(len(parts), 1)
        self.assertEqual("".join(p + gap for p, gap in parts), text)

    def test_smileys(self):
        for text, faces in [("ok <3", ["<3"]), ("te extraño :'(", [":'("]), ("xD que risa <3 <3", ["xD", "<3", "<3"]), ("thanks (: ok :3", ["(:", ":3"]), ("at :30 or 1:3", []),
                            ("if x<3 or 5 <30", []), ("it's 5:'30", []), ("(see you :))", [":)"]), ("idk ¯\\_(ツ)_/¯", ["¯\\_(ツ)_/¯"]), ("( ͡° ͜ʖ ͡°) hi", ["( ͡° ͜ʖ ͡°)"]), ("(ง •̀_•́)ง go", ["(ง •̀_•́)ง"]),
                            ("omg T_T. why -_-", ["T_T", "-_-"]), ("yes \\(^o^)/ ^_^", ["\\(^o^)/", "^_^"]), ("it is 20° (° C), see (•) and (¿?)", []), ("a - b >> c -- d", []), ("so mad >:(", [">:("]),
                            ("love you <3<3<3 bye", ["<3<3<3"]), ("ok :* bye :*", [":*", ":*"]), ("no puedo XD", ["XD"]), ("lol (ツ) ok", ["(ツ)"]), ("germany (ドイツ) is", []), ("シャツ(shirt)", []),
                            ("the XD card and Adobe XD", []), ("**Lieu :** salle 3, *Rappel :* 10h", []), ("a regex (:) here", []), ("a haircut (see pic :) and new shoes", []), ("the angle is ( ° ) today", [])]:
            self.assertEqual([text[a:b] for a, b in keep._faces(text)], faces, text)
        self.assertEqual(keep._faces("ok XD", ["XD"]), [])  # on the writer's list
        self.assertEqual(keep.mask("im sad :( ok ^_^"), ("im sad :( ok ^_^", {}))  # the model reads them as typed

    def test_around_smileys(self):
        for text, words in [("xD ok <3 <3", "ok"), ("i <3 u", "i <3 u"), ("<3!! love u <3!", "love u"), ("love u!! <3", "love u"), ("(just kidding :))", "(just kidding :))"), ("no smileys", "no smileys"), ("we design in XD", "we design in XD")]:
            start, end = keep.around_faces(text)
            self.assertEqual(text[start:end].strip(" !"), words, text)
        for out, src, want in [("Sorry. ", "sorry", "Sorry. "), ("Sorry.", "sorry", "Sorry"), ("Sorry.", "sorry.", "Sorry."), ("Ok...", "ok", "Ok..."), ("In St. Louis. It was nice.", "in st. louis. it was nice", "In St. Louis. It was nice")]:
            self.assertEqual(keep.before_smiley(out, src), want)

    def test_smileys_put_back(self):
        for src, out, want in [
            ("we lost :( monday will be better", "We lost. Monday will be better.", "We lost :( Monday will be better."),
            ("ok :) i will tell him, he is nice :) bye", "Okay! I'll tell him, he's nice. Bye.", "Okay! :) I'll tell him, he's nice :) Bye."),
            ("she left me :( sunday i was alone", "She left me. On Sunday, I was alone.", "She left me :( On Sunday, I was alone."),
            ("im so proud of you :') you did it", "I'm so proud of you :). You did it.", "I'm so proud of you :') You did it."),
            ("we won :D so happy", "We won: D, so happy.", "We won :D so happy."), ("si quieres :) voy contigo", "Si quieres: voy contigo.", "Si quieres :) voy contigo."),
            ("merci bcp <3 t'es un ange", "Merci beaucoup 3, t'es un ange.", "Merci beaucoup <3 t'es un ange."), ("i need <3 people", "I need 3 people.", "I need <3 people."),
            ("hey (: how are you", "Hey, how are you?", "Hey (: how are you?"), ("discount is <33% now", "The discount is 33% now.", "The discount is <33% now."),
            ("hoy no puedo :( lo siento :'( adios", "Hoy no puedo. Lo siento :'( Adiós.", "Hoy no puedo :( Lo siento :'( Adiós.")]:
            self.assertEqual(keep.restore_smileys(out, src), want)

    def test_only_the_smileys_come_back(self):
        """Not the marks typed beside them that the correction moved or left out."""
        for src, out, want in [
            ("this is **so cool** :D right", "This is so cool, right?", "This is so cool :D right?"), ("this is **so cool** :D right", "This is **so cool**, right?", "This is **so cool** :D right?"),
            ("it cost 20$ :( im broke", "It cost $20. I'm broke.", "It cost $20 :( I'm broke."), ("im broke :( 20$ gone", "I'm broke. $20 gone.", "I'm broke :( $20 gone."),
            ("me costó 20€ :( no tengo más", "Me costó 20 euros. No tengo más.", "Me costó 20 euros :( No tengo más."), ("me costó 20€ :( no tengo más", "Me costó 20 €. No tengo más.", "Me costó 20 € :( No tengo más."), ("me costó 20 :( no tengo más", "Me costó 20 €. No tengo más.", "Me costó 20 € :( No tengo más."),
            ("battery at 5% :( gotta go", "Battery at 5 percent. Gotta go.", "Battery at 5 percent :( Gotta go."), ("im goin' :) see u", "I'm going. See you.", "I'm going :) See you."),
            ("he said 'no' :( and left", "He said no and left.", "He said no :( and left."), ('he said "yes" :) "really"', "He said yes. Really.", "He said yes :) Really."),
            ('he said yes :) i said no', 'He said "yes." I said no.', 'He said "yes" :) I said no.'), ('he said "yes" :) really', 'He said, "Yes." Really.', 'He said, "Yes" :) Really.'),
            ("¿como estas? :) que haces hoy", "¿Cómo estás? ¿Qué haces hoy?", "¿Cómo estás? :) ¿Qué haces hoy?"), ("¿como estas :) que haces hoy", "¿Cómo estás? ¿Qué haces hoy?", "¿Cómo estás? :) ¿Qué haces hoy?"),
            ("battery is at 100% :D yay", "Battery is at 100%! Yay!", "Battery is at 100%! :D Yay!"), ("j'ai gagné 20€ :D trop bien", "J'ai gagné 20 € ! Trop bien !", "J'ai gagné 20 € ! :D Trop bien !"),
            ("i paid 20$ :( 30$ more tomorrow", "I paid $20. $30 more tomorrow.", "I paid $20 :( $30 more tomorrow."), ('he said "yes" :) no way', 'He said yes. "No way."', 'He said yes :) "No way."'),
            ("t'as vu titanic :) trop bien", "Tu as vu « Titanic » ? Trop bien !", "Tu as vu « Titanic » ? :) Trop bien !"), ("discount is <33% :) now", "The discount is 33% now.", "The discount is <33% :) now."),
            ('did he say "yes?" :) really', 'Did he say "yes?" Really.', 'Did he say "yes?" :) Really.'), ('he said yes! :) really', 'He said "yes!" Really.', 'He said "yes!" :) Really.'), ('he said "yes". :) bye', 'He said yes. Bye.', 'He said yes. :) Bye.'),
            ("ok ? :( 'no'", "OK? 'No'", "OK? :( 'No'"), ("he said no :'( bye", "He said 'no'. Bye.", "He said 'no' :'( Bye."), ("she said no :'( and i cried", "She said no: ('.' and I cried.", "She said no :'( and I cried."), ("love you :* see you", "Love you * see you.", "Love you :* see you."), ("he said **no** :* bye", "He said *no*. Bye.", "He said *no* :* Bye."), ("il a dit « oui » :) et voila", "Il a dit « oui ». Et voilà.", "Il a dit « oui » :) Et voilà."),
            ("vamos a cenar :'( ya es tarde", "Vamos a cenar:'. Ya es tarde.", "Vamos a cenar :'( Ya es tarde."), ("it is *great* ;) :P ok", "It is *great*. Ok.", "It is *great* ;) :P Ok.")]:
            self.assertEqual(keep.restore_smileys(out, src), want)

    def test_smileys_left_alone(self):
        for src, out in [
            ("size is <3 mb so ok", "The size is less than 3 MB, so ok."), ("if x <3 then stop", "If x < 3, then stop."), ("necesito <3 personas", "Necesito tres personas."),
            ("hey ;) are you free", "Are you free?"), ("we <3 you guys", "We like you guys."), ("im sad :( about the news", "I'm sad :( about the news."), ("wait <3 minutes please", "Please wait a few minutes."),
            ("the XD card is ok", "The XD card is OK."), ("je peux pas :'( une autre fois", "Je ne peux pas :' (une autre fois)"), ("pick :) or :( now", "Pick :( or :) now."), ("no smiley here", "No smiley. Here."),
            ("needs <3 mins", "It requires at most 3 minutes."), ("needs <3 mins", "It takes no more than 3 minutes."), ("tarda <3 minutos", "Tarda como máximo 3 minutos."), ("ça prend <3 minutes", "Ça prend au plus 3 minutes."),
            ("the score was 2 :3 for us", "The score was 2:3 for us.")]:
            self.assertEqual(keep.restore_smileys(out, src), out)

    def test_marks_left_out(self):
        self.assertEqual(keep.marked("A letter from a1.", "a letter from `a1`"), "A letter from `a1`.")
        self.assertEqual(keep.marked("A letter from `a1`, not a1.", "a letter from `a1`"), "A letter from `a1`, not a1.")
        self.assertEqual(list(keep.mask("size a1 or 你好")[1]), ["`a2`"])  # their own "a1"

    def test_long_paragraphs(self):
        filler = "This is a sentence that goes on for a while. " * 6
        for middle in ["He lives in St. Louis now. ", "Ask Mr. Smith about it. ", "Trae algo, p. ej. pan. ", "We met at 3. Then we left. ", "El Sr. Pérez vino. "]:
            parts = keep.portions(filler + middle + filler, 60)
            self.assertEqual("".join(p + gap for p, gap in parts), filler + middle + filler)
            self.assertFalse([p for p, _ in parts if p.endswith(("St.", "Mr.", "p.", "ej.", "3.", "Sr."))], middle)

    @unittest.skipUnless(importlib.util.find_spec("lingua"), "needs the engine's packages")
    def test_more(self):
        for src, out in [("is there more dinner left", "Is there dinner left?"), ("i need more water", "I need water."), ("we want more paper", "We want paper.")]:
            self.assertEqual(prompts.dropped_words(src, out), ["more"], src)

    @unittest.skipUnless(importlib.util.find_spec("lingua"), "needs the engine's packages")
    def test_digits_as_words(self):
        for src, out, lost in [("i need 2 pay", "I need to pay", []), ("ur gr8", "ur great", []), ("see u 2nite", "see u tonight", []),
                               ("meet at 4 for dinner", "meet for dinner", ["4"]), ("wait 10min", "wait", ["10"])]:
            self.assertEqual(prompts.lost_numbers(src, out), lost, src)
        for src, out in [("you goes first", "You go first."), ("she didnt told me", "She didn't tell me."), ("i have went there before", "I have been there before."), ("two foot", "Two feet."),
                         ("she is more tall than me", "She is taller than me."), ("this one is more big", "This one is bigger."), ("we winned", "We won."), ("i want more better one", "I want a better one.")]:
            self.assertEqual(prompts.dropped_words(src, out), [], src)
        self.assertEqual(prompts.dropped_words("she wants more tall ones", "She wants tall ones."), ["more"])

    @unittest.skipUnless(importlib.util.find_spec("lingua"), "needs the engine's packages")
    def test_a_dropped_word_beside_one_like_it(self):
        self.assertEqual(prompts.dropped_words("ceno contigo", "Contigo."), ["ceno"])

    def test_words_changed_for_others(self):
        for code, src, out, changed in [
            ("es", "nos apasiona la mecanica", "No me apasiona la mecánica.", True), ("es", "mas tarde", "Máscara tarde.", True), ("es", "a que hora cenas", "A qué hora cen?", True),
            ("en", "she go to school", "She goes to school.", False), ("en", "i going home", "I am going home.", False), ("en", "they was late", "They were late.", False),
            ("fr", "tu a raison", "Tu as raison.", False), ("fr", "ça va", "Ça va ?", False),
            ("en", "he no like coffee", "He doesn't like coffee.", False), ("en", "i want that he stops", "I want him to stop.", False), ("en", "i did a mistake", "I made a mistake.", False),
            ("en", "i enjoy to swim", "I enjoy swimming.", False), ("en", "it didnt happened", "It didn't happen.", False), ("en", "he didnt stopped", "He didn't stop.", False),
            ("es", "depende en el tiempo", "Depende del tiempo.", False), ("es", "nos da igual", "Nos me igual.", True), ("es", "hoy ceno contigo", "Hoy cen contigo.", True),
            ("fr", "je pense de toi", "Je pense à toi.", False), ("fr", "on y est", "On et je.", True), ("en", "i like the red one", "I like the blue one.", True),
            ("en", "my back hurts form sitting", "My back hurts from sitting.", False), ("en", "running late traffic is awful", "Running late in traffic is awful.", True), ("en", "i am waiting you", "I am waiting for you.", False), ("en", "i need 2 pay u", "I need to pay you.", False),
            ("es", "tengo dentista", "Tengo el dentista.", True), ("es", "la subo ahora", "Subo ahora.", True), ("es", "la problema es grave", "El problema es grave.", False), ("es", "el gente vienen", "La gente viene.", False),
            ("es", "me cobraron de mas", "Me cobraron más.", True), ("fr", "je sors du boulot", "Je sors le boulot.", True), ("fr", "si j'aurais su", "Si j'avais su...", False), ("fr", "j'aime bien", "J'adore bien.", True), ("en", "i have none", "None.", True), ("en", "he bring me food last night", "He brought me food last night.", False), ("en", "i never said nothing", "I never said anything.", False),
            ("en", "two person are waiting", "Two people are waiting.", False), ("en", "i dont have no money", "I don't have any money.", False), ("fr", "les filles est parties", "Les filles sont parties.", False),
            ("fr", "il faut que tu es sage", "Il faut que tu sois sage.", False), ("fr", "il faut qu'il a son billet", "Il faut qu'il ait son billet.", False), ("fr", "ce est bon", "C'est bon.", False),
            ("fr", "la ecole est fermee", "L'école est fermée.", False), ("fr", "qu' est ce que tu fais", "Qu'est-ce que tu fais ?", False), ("fr", "je aime le chocolat", "J'aime le chocolat.", False),
            ("fr", "laeroportt est loin", "L'aéroport est loin.", False), ("fr", "ce est moi", "Je suis moi.", True), ("fr", "c'est cher est bon", "C'est cher et bon.", True),
            ("en", "i have 20 years old", "I am 20 years old.", False), ("en", "i have sleepy", "I'm sleepy.", False), ("en", "you have right", "You're right.", False), ("en", "he wined and dined us", "He won and dined us.", True),
            ("es", "voy trabajo", "Voy a trabajar.", False), ("es", "voy dormir", "Voy a dormir.", False), ("es", "tengo ir", "Tengo que ir.", False), ("es", "acabo llegar", "Acabo de llegar.", False),
            ("es", "veo mi madre mañana", "Veo a mi madre mañana.", False), ("es", "llama tu hermano", "Llama a tu hermano.", True), ("es", "me la regalaron", "Me lo regalaron.", True), ("es", "ahora te bajo once", "Ahora te bajo en once.", True),
            ("en", ":'( they miss home", "They missed home :'(", False), ("en", "' ok", "", True), ("en", "we goed home early", "We went home early.", False),
            ("es", "voy playa", "Voy a la playa.", False), ("es", "voy cine", "Voy al cine.", False), ("es", "estoy casa", "Estoy en casa.", False), ("es", "agua esta fria", "El agua está fría.", False),
            ("es", "antes comer", "Antes de comer.", False), ("es", "lejos mi casa", "Lejos de mi casa.", False), ("es", "a mi gusta", "A mí me gusta.", False), ("es", "tengo a ir", "Tengo que ir.", False), ("es", "el iva a venir", "El iva que venir.", True),
            ("es", "ayudame cocinar", "Ayúdame a cocinar.", False), ("es", "te llama tu mama", "Te llama a tu mamá.", True), ("es", "nunca llevo traje", "Nunca llevo un traje.", True), ("es", "yo invito", "Yo te invito.", True), ("es", "ayer yo come mucho", "Ayer comí mucho.", False), ("es", "yo invito", "Invito.", True),
            ("fr", "je leve a 7h", "Je me lève à 7h.", False), ("fr", "j'ai pas un chien", "J'ai pas de chien.", False), ("fr", "j'habite en paris", "J'habite à Paris.", False),
            ("fr", "je veux un chien", "Je veux le chien.", True), ("fr", "c'est un chien", "C'est de chien.", True), ("en", "she make good food", "She makes good food.", False), ("en", "one children", "One child.", False),
            ("en", "how many money do you have", "How much money do you have?", False), ("fr", "elle a beaucoup des amis", "Elle a beaucoup d'amis.", False), ("fr", "on a pas dargent", "On a pas d'argent.", False), ("fr", "je me fiche de l'argent", "Je me fiche d'argent.", True), ("en", "i never seen this", "I have never seen this.", False), ("fr", "d'acc a demain", "D'accord demain.", True), ("fr", "j'crois pas", "Je crois pas.", True), ("fr", "bonne nuit mon coeur", "Bonne nuit à mon cœur.", True),
            ("fr", "demain pour laeroportt", "Demain pour l'aéroport ?", False), ("fr", "c'est celui-la que je prefere", "C'est celle que je préfère.", True), ("fr", "c'est celui la", "C'est celui-là.", False),
        ]:
            self.assertEqual(typed.reworded(src, out, code) > 0, changed, out)
        self.assertEqual(typed.as_typed("a que hora cenas", "A qué hora cen?", "Spanish", 2, 1), "A qué hora cenas?")
        self.assertEqual(typed.as_typed("that raises the stakes", "It raises the stakes.", "English", 2, 1), "That raises the stakes.")
        for src, out, lang in [("your dog are cute", "Your dog is cute.", "English"), ("married with a doctor", "Married to a doctor.", "English"),
                               ("la gente son amable", "La gente es amable.", "Spanish"), ("tout le monde sont la", "Tout le monde est là.", "French")]:
            self.assertEqual(typed.as_typed(src, out, lang, 2, 1), out)
        self.assertEqual(typed.as_typed("pan de muerto and flores", "Pan de muerto y flores.", "Spanish", 2, 0), "Pan de muerto and flores.")

    def test_what_nobody_would_write(self):
        for text in ["it was a so nice day", "i want more better one", "that are my books", "she is more tall than me", "it is the most bad", "i very like it", "i have thirsty"]:
            self.assertTrue(typed.mistaken(text, "en"), text)
        for text in ["a so called friend", "i want more", "the ones that are here", "most old people", "i have right here", "i have cold hands", "this is ok", "is it that bad"]:
            self.assertFalse(typed.mistaken(text, "en"), text)

    def test_names_in_small_letters(self):
        for lang in ("English", "Spanish", "French"):
            for name in ("temu", "shein", "eoin", "priya"):
                self.assertEqual(prompts.typo_hints(name, lang), [], name)

    def test_capitals(self):
        self.assertEqual(keep.unshout("USA VS IRAN AT `a1`"), "USA vs iran at `a1`")
        for lang, src, want in [("French", "ON A PAS EU LE TEMPS", "on a pas eu le temps"), ("English", "LEAVING THE EU", "leaving the EU"), ("Spanish", "TODO LLEVA IVA", "todo lleva IVA"),
                                ("Spanish", "SALGO PARA USA", "salgo para USA"),
                                ("Spanish", "EL USA MI COCHE", "el usa mi coche"), ("French", "IL USA MES NERFS", "il usa mes nerfs"),
                                ("Spanish", "EN USA LA GENTE COME", "en USA la gente come"), ("Spanish", "SALGO PARA USA EL LUNES", "salgo para USA el lunes"), ("French", "UE OU USA TU PREFERES QUOI", "ue ou USA tu preferes quoi"),
                                ("Spanish", "LA ROPA LA USA MI PRIMA", "la ropa la usa mi prima"), ("French", "LES USA ET LE CANADA", "les USA et le canada"), ("English", "THIS ATM IS OUT", "this ATM is out")]:
            self.assertEqual(keep.unshout(src, lang), want)
        self.assertTrue(keep.shouted("CALL ME WHEN YOU GET HOME"))
        self.assertFalse(keep.shouted("SELECT NAME FROM USERS WHERE ID = 5"))
        self.assertEqual(list(keep.mask("the password is casa2024")[1].values()), ["casa2024"])

    def test_numbers_and_apostrophes_as_typed(self):
        for typed_, written, want in [
            ("pagan 10.000 pesos", "Pagan 10,000 pesos.", "Pagan 10.000 pesos."), ("il a 377 650 €", "Il a 377,650 €.", "Il a 377 650 €."), ("son 1.500,50 euros", "Son 1,500.50 euros.", "Son 1.500,50 euros."),
            ("pesa 3,5 kilos", "Pesa 3.5 kilos.", "Pesa 3,5 kilos."),
            # Not one number, or no other than was typed.
            ("a las 6.45,6.50 o 7", "A las 6.45, 6.50 o 7.", "A las 6.45, 6.50 o 7."), ("1.50 or 15.0", "1.50 or 15.0.", "1.50 or 15.0."), ("we have 3,000", "We have 3,000.", "We have 3,000."),
            ("son 5.000", "Son cinco mil.", "Son cinco mil."), ("no numbers", "No numbers: 5,000", "No numbers: 5,000"),
        ]:
            self.assertEqual(keep.numbers_as_typed(written, typed_), want)
        for typed_, written, want in [("l’heure c’est", "l’heure, c'est", "l’heure, c’est"), ("l’heure c'est", "l'heure c'est", "l'heure c'est"), ("dont", "don't", "don't"), ("i’m 'ok'", "I'm 'ok'", "I'm 'ok'")]:
            self.assertEqual(keep.apostrophes_as_typed(written, typed_), want)

    def test_british_and_argentine_words_stay(self):
        for lang, typed_, written, want in [
            ("English", "the colour of ur new jumper", "The color of ur new jumper.", "The colour of ur new jumper."), ("English", "can u organise it", "Can u organize it?", "Can u organise it?"),
            ("English", "we travelled to the city centre", "We traveled to the city center.", "We travelled to the city centre."), ("English", "mum said the tyres are flat", "Mom said the tires are flat.", "Mum said the tyres are flat."),
            ("English", "she apologised for her behaviour", "She apologized for her behavior.", "She apologised for her behaviour."), ("English", "THE THEATRE", "THE THEATER", "THE THEATRE"), ("English", "i practised it", "I practiced it.", "I practised it."),
            ("English", "my favorite color", "My favourite colour.", "My favorite color."),
            # Other words, or none.
            ("English", "this is four you", "This is for you.", "This is for you."), ("English", "he won a prise", "He won a prize.", "He won a prize."), ("English", "i filed the glass", "I filled the glass.", "I filled the glass."),
            ("English", "the waitre is nice", "The waiter is nice.", "The waiter is nice."), ("English", "my favourit colur", "My favorite color.", "My favorite color."), ("English", "its there house", "It's their house.", "It's their house."),
        ]:
            self.assertEqual(typed.spelling_as_typed(typed_, written, lang), want)
        for typed_, written, want in [
            ("no sabés lo que pasó", "No sabes lo que pasó.", "No sabés lo que pasó."), ("comprá pan cuando vuelvas", "Compra pan cuando vuelvas.", "Comprá pan cuando vuelvas."), ("vení ya", "Veni ya.", "Vení ya."),
            ("está casa es mía", "Esta casa es mía.", "Esta casa es mía."), ("me dá igual", "Me da igual.", "Me da igual."), ("a tí te gusta", "A ti te gusta.", "A ti te gusta."), ("el vió todo", "Él vio todo.", "Él vio todo."),
            ("fué a casa", "Fue a casa.", "Fue a casa."), ("no sabes nada", "No sabés nada.", "No sabés nada."),
        ]:
            self.assertEqual(verbs.as_typed(typed_, written, "Spanish"), want)

    def test_light_keeps_capitals(self):
        for typed_, written, want in [
            ("Me encanta este momento !", "me encanta este momento !", "Me encanta este momento !"),
            ("Ola. Que tal", "hola. que tal", "Hola. Que tal"),
            ("Gusta mucho", "me gusta mucho", "Me gusta mucho"),
            ("Hoy no. Gusta poco", "hoy no. me gusta poco", "Hoy no. Me gusta poco"),
            ("jaja 😂 Que bueno", "jaja 😂 que bueno", "jaja 😂 Que bueno"),
            ("¿Vienes? “Claro.” Vale", "¿vienes? “claro.” vale", "¿Vienes? “Claro.” Vale"),
            ("@a1 Éric arrive", "@a1 éric arrive", "@a1 Éric arrive"),
            ("NO quiero, da igual: QUIERO una", "no quiero, da igual: QUiero una", "NO quiero, da igual: QUIERO una"),
            ("me voy A LA PLAYA PORFAVOR", "me voy a la playa por favor", "me voy A LA PLAYA POR FAVOR"),
            ("I want it SATURDAY", "I want it on Saturday", "I want it on SATURDAY"),
            # These may be corrections.
            ("los Colombianos son", "los colombianos son", "los colombianos son"),
            ("Hola. Que tal", "Hola, que tal", "Hola, que tal"),
            ("Hola. @a1 Que tal", "Hola. @a1 que tal", "Hola. @a1 Que tal"),
            ("STOP! A apple", "STOP! an apple", "STOP! An apple"),
            ("iPhone is great", "iphone is great", "iPhone is great"),
            ("Iphone nuevo", "iPhone nuevo", "iPhone nuevo"),
            ("i like it", "I like it", "I like it"),
            ("", "", ""),
        ]:
            self.assertEqual(light.as_typed(typed_, written, None), want)

    def test_light_keeps_words(self):
        for lang, typed_, written, want in [
            # Words that were right, added, left out or only twice on purpose.
            ("Spanish", "mañana empiezo la dieta", "mañana empiezo el día", "mañana empiezo la dieta"),
            ("Spanish", "uf que calor hace", "qué calor hace", "uf qué calor hace"),
            ("Spanish", "estoy harta de todo", "estoy harto de todo", "estoy harta de todo"),
            ("Spanish", "si querés vamos juntos", "si quieres vamos juntos", "si querés vamos juntos"),
            ("Spanish", "me gusta un poco, pero no", "me gusta mucho, pero no", "me gusta un poco, pero no"),
            ("Spanish", "no es pa tanto", "no es para tanto", "no es pa tanto"),
            ("Spanish", "nos vamos a pueblear", "nos vamos a pelear", "nos vamos a pueblear"),
            ("Spanish", "cantaba la la la", "cantaba la", "cantaba la la la"),
            ("Spanish", "léetelo otra vez", "leételo otra vez", "léetelo otra vez"),
            ("Spanish", "que triste si no sabes", "qué triste si no sepas", "qué triste si no sabes"),
            ("Spanish", "dijo \"ni loca\" y se fue", "dijo ni loco y se fue", "dijo \"ni loca\" y se fue"),
            ("Spanish", "¿me gusta la dieta?", "Me gusta el día?", "¿Me gusta la dieta?"),
            ("Spanish", "voy dormir y tengo dentista", "voy a dormir y tengo el dentista", "voy a dormir y tengo dentista"),
            ("Spanish", "me alegro de que vengas", "me alegro que vengas", "me alegro de que vengas"),
            ("Spanish", "a veces pasa", "aveces pasa", "a veces pasa"),
            ("French", "la fac c'est loin", "la famille c'est loin", "la fac c'est loin"),
            ("French", "elle adore se poser la", "elle adore se pose là", "elle adore se poser là"),
            ("French", "je suis aromantique", "je suis romantique", "je suis aromantique"),
            ("French", "iels arrivent en vélo", "ils arrivent à vélo", "iels arrivent en vélo"),
            ("English", "see you saturday", "see you on Saturday", "see you Saturday"),
            ("English", "they sympathise with us", "they sympathize with us", "they sympathise with us"),
            ("English", "comin home now", "coming home now", "comin home now"),
            ("English", "many many thanks", "many thanks", "many many thanks"),
            ("English", "its hard to believe", "it's hard to believing", "it's hard to believe"),
            ("English", "a lot of work", "alot of work", "a lot of work"),
            # Words that were mistyped, and those nobody can do without.
            ("Spanish", "kieren venir todos", "quieren venir todos", "quieren venir todos"),
            ("Spanish", "dijistes que venias", "dijiste que venías", "dijiste que venías"),
            ("Spanish", "estan hablnado de eso", "están hablando de eso", "están hablando de eso"),
            ("Spanish", "aver si vienes", "a ver si vienes", "a ver si vienes"),
            ("Spanish", "voy dormir ya", "voy a dormir ya", "voy a dormir ya"),
            ("Spanish", "vyo dormir ya", "Voy a dormir ya", "Voy a dormir ya"),
            ("Spanish", "es la la casa azul", "es la casa azul", "es la casa azul"),
            ("Spanish", "el el perro", "el perro", "el perro"),
            ("Spanish", "es la la csaa", "es la casa", "es la casa"),
            ("Spanish", "pienso de que si", "pienso que sí", "pienso que sí"),
            ("Spanish", "los cine estan cerrados", "los cines están cerrados", "los cines están cerrados"),
            ("Spanish", "abió la puerta y etas cosas", "abrió la puerta y estas cosas", "abrió la puerta y estas cosas"),
            ("Spanish", "puedes baarjar la música", "puedes bajar la música", "puedes bajar la música"),
            ("Spanish", "la diferiencia es clara", "la diferencia es clara", "la diferencia es clara"),
            ("Spanish", "la estrellla brilla", "la estrella brilla", "la estrella brilla"),
            ("French", "j'ai manger avec elle", "j'ai mangé avec elle", "j'ai mangé avec elle"),
            ("French", "jvais en ville", "je vais en ville", "je vais en ville"),
            ("French", "la ecole est fermee", "l'école est fermée", "l'école est fermée"),
            ("French", "la heure du dejeuner", "l'heure du déjeuner", "l'heure du déjeuner"),
            ("French", "tu peut venir", "tu peux venir", "tu peux venir"),
            ("French", "vous aez mon passpor", "vous avez mon passeport", "vous avez mon passeport"),
            ("French", "je dos partir", "je dois partir", "je dois partir"),
            ("French", "toujor la semene", "toujours la semaine", "toujours la semaine"),
            ("French", "boujour a la farmacie", "bonjour à la pharmacie", "bonjour à la pharmacie"),
            ("French", "c’est l’ordintauer", "c’est l’ordinateur", "c’est l’ordinateur"),
            ("French", "le le chat", "le chat", "le chat"),
            ("English", "she goed home", "she went home", "she went home"),
            ("English", "i want go home", "I want to go home", "I want to go home"),
            ("English", "i wnat go home", "I want to go home", "I want to go home"),
            ("English", "the most big house", "the biggest house", "the biggest house"),
            ("English", "she is more tall than me", "she is taller than me", "she is taller than me"),
            ("English", "the the cat", "the cat", "the cat"),
            ("English", "i woudln’tt know", "I wouldn’t know", "I wouldn’t know"),
            ("English", "very relevent and pacient", "very relevant and patient", "very relevant and patient"),
            ("English", "full independance and zealoS", "full independence and zealous", "full independence and zealous"),
            ("English", "a yatch and a tradegy", "a yacht and a tragedy", "a yacht and a tragedy"),
            ("English", "its to late", "it's too late", "it's too late"),
            ("English", "two cat", "two cats", "two cats"),
            ("English", "i brogth it, can we resheduel", "I brought it, can we reschedule", "I brought it, can we reschedule"),
            ("English", "rember wensday, im so board", "remember Wednesday, I'm so bored", "remember Wednesday, I'm so bored"),
        ]:
            self.assertEqual(light.as_typed(typed_, written, lang), want, typed_)
        # Skewed replace blocks and very long apostrophe-joined tokens must never raise.
        self.assertEqual(light._groups(light._Change("a " * 1000, "b c", "English"), 0, 1000, 0, 2), [])
        long_tok = "'".join(["abcdefghij" * 4] * 3)
        self.assertIsInstance(light.as_typed(long_tok, long_tok[:-1] + "k", "English"), str)

    def test_numbers_and_british_and_voseo_edge_cases(self):
        # Numbers sharing the same digits with different separators must never collide.
        self.assertEqual(keep.numbers_as_typed("1,000 euros and 10.00", "1.000 euros and 10.00"), "1.000 euros and 10.00")
        self.assertEqual(keep.numbers_as_typed("1.00 and 10.0", "1,00 and 10.0"), "1,00 and 10.0")
        self.assertEqual(keep.numbers_as_typed("version 1,34 and 13,4", "version 1.3.4 and 13.4"), "version 1,34 and 13.4")
        self.assertEqual(keep.numbers_as_typed("Pesa 3.5kg.", "pesa 3,5kg"), "Pesa 3,5kg.")
        # British spelling stays British (including possessives) without reverting real typos or idioms.
        for src, out, want in [
            ("my mum's car", "my mom's car", "my mum's car"),
            ("the theatre's roof", "the theater's roof", "the theatre's roof"),
            ("the centre's open", "the center's open", "the centre's open"),
            ("i wrote a cheque", "I wrote a check.", "I wrote a cheque."),
            ("please entre your name", "Please enter your name.", "Please enter your name."),
            ("three lettres", "Three letters.", "Three letters."),
            ("stay sobre tonight", "Stay sober tonight.", "Stay sober tonight."),
            ("add flor to the bowl", "Add flour to the bowl.", "Add flour to the bowl."),
            ("they scoured a goal", "They scored a goal.", "They scored a goal."),
            ("i refiled the bottle", "I refilled the bottle.", "I refilled the bottle."),
            ("keep mom about it", "Keep mum about it.", "Keep mum about it."),
        ]:
            self.assertEqual(typed.spelling_as_typed(src, out, "English"), want, src)
        # Argentine voseo stays, while real Spanish accent fixes are not reverted.
        for src, out, want in [
            ("no sabés nada", "No sabes nada.", "No sabés nada."),
            ("comprá pan", "Compra pan.", "Comprá pan."),
            ("me comprá pan", "Compra pan.", "Me comprá pan."),
            ("creo qué va a llover", "Creo que va a llover.", "Creo que va a llover."),
            ("esté libro es bueno", "Este libro es bueno.", "Este libro es bueno."),
            ("fui a pié", "Fui a pie.", "Fui a pie."),
            ("esto es pará ti", "Esto es para ti.", "Esto es para ti."),
            ("él bebé mucha agua", "Él bebe mucha agua.", "Él bebe mucha agua."),
            ("espero que no usé eso", "Espero que no use eso.", "Espero que no use eso."),
            ("el reporté del lunes", "El reporte del lunes.", "El reporte del lunes."),
        ]:
            self.assertEqual(verbs.as_typed(src, out, "Spanish"), want, src)
        # Spanish "as" + participle and identifier boundaries.
        self.assertEqual(prompts.settle("tu as comido ya?", "Spanish"), "tu has comido ya?")
        self.assertEqual(prompts.settle("que as echo hoy", "Spanish"), "que has hecho hoy")
        self.assertEqual(prompts.settle("as cuidado al perro", "Spanish"), "has cuidado al perro")
        self.assertEqual(prompts.settle("hechar&b=1&vezes&c=2", "Spanish"), "hechar&b=1&vezes&c=2")

    def test_humanize_leaves_what_a_person_typed(self):
        for lang, text in [("English", "omg yes, see you at 5!"), ("English", "See you at the station at five, I'll bring the tickets."), ("English", "No way!! That was so good."),
                           ("English", "Everything for the surprise party is still sitting in the corridor downstairs. could somebody please bring the decorations upstairs before Christopher notices?"),
                           ("Spanish", "Me gustaría verte mañana si puedes."), ("Spanish", "Necesito una camiseta de esto!!!"),
                           ("Spanish", "Me encanta el pan integral que venden en la panadería nueva de la esquina."),
                           ("Spanish", "Perdona por tardar tanto en responder, esta semana he tenido muchísimo trabajo en la oficina."),
                           ("French", "On se voit demain à la gare, je prends les billets."),
                           ("French", "Désolé de répondre seulement maintenant, j'ai eu une semaine complètement folle au bureau.")]:
            self.assertTrue(minimal.by_hand(text, lang), text)
        for lang, text in [("English", "Certainly! Here is a concise summary of the meeting we had yesterday."),
                           ("English", "Certainly, here is a short summary of the meeting."),
                           ("English", "We are excited to announce the launch of our innovative platform."),
                           ("English", "I would like to request a refund for my order."), ("Spanish", "Espero que este correo te encuentre bien. Quería hablar contigo del proyecto."),
                           ("Spanish", "Agradezco sinceramente sus valiosos comentarios y los tendré en cuenta."), ("French", "N'hésitez pas à me contacter si vous avez besoin d'aide."),
                           ("French", "Il est important de noter que la communication joue un rôle essentiel."), (None, "???")]:
            self.assertFalse(minimal.by_hand(text, lang), text)

    def test_nothing_typed_is_kept(self):
        import minimal

        others.is_borrowed("homework", "es")
        minimal._guesses("teh", "English")
        light.words("j'ai trouver", "j'ai trouvé", "French")
        verbs._is_vos("sabés")
        prompts.forget()
        for seen in (prompts._word_cands, others.is_borrowed, others._meant, light._letter, light._off, light._heard, light._verbs_fr, minimal._guesses, minimal._apart, minimal._theirs, verbs.infinitives, verbs._real_verb):
            self.assertEqual(seen.cache_info().currsize, 0, seen)

    def test_borrowed_and_casual_words_stay(self):
        for lang, src, out, want in [
            ("Spanish", "se me quedó en la ofi", "Se me quedó en la de.", "Se me quedó en la ofi."), ("English", "we went to la playa", "We went to the beach.", "We went to la playa."),
            ("Spanish", "el teacher nos dejó tarea", "El profesor nos dejó tarea.", "El teacher nos dejó tarea."), ("Spanish", "q hacemos wey ya es tarde", "Q hacemos ya es tarde.", "Q hacemos wey ya es tarde."),
            ("Spanish", "estoy harta de esto", "Estoy harto de esto.", "Estoy harta de esto."), ("French", "on part demain", "En part demain.", "On part demain."),
            ("French", "on mange quoi", "Je mange quoi ?", "On mange quoi ?"), ("French", "t'inquiète je gère", "En inquiète, je gère.", "T'inquiète, je gère.")]:
            self.assertEqual(typed.as_typed(src, out, lang, 2, 2), want)

    def test_english_mix_ups(self):
        for text, want in [
            ("your the best, thankyou", "you're the best, thank you"),
            ("i deleted the hole folder, my hole life", "i deleted the whole folder, my whole life"),
            ("the hole in my sock, your right to privacy, your home", None),
            ("mom wants to no if ur coming, no one knows", "mom wants to know if ur coming, no one knows"),
            ("i need to by a new phone by the way", "i need to buy a new phone by the way"),
            ("i have to much work, it's to late", "i have too much work, it's too late"),
            ("whos turn is it. were almost their", "whose turn is it. we're almost there"),
            ("were you there, were the kids ok, they were very late", None),
            ("were very late. were not going", "we're very late. we're not going"),
            ("id like three tickets, my id never works", "i'd like three tickets, my id never works"),
            ("i cant go and she wont either, as he was wont to do", "i can't go and she won't either, as he was wont to do"),
            ("hed say youd better go", "he'd say you'd better go"),
            ("can we reschedule something came up", "can we reschedule - something came up"),
            ("tell me if something came up", None),
            ("ill beat the gym at 6, we will beat the team", "ill be at the gym at 6, we will beat the team"),
            ("of course it should, a way of life, peace of mind", None),
            ("THEIR IS NO WAY, an I-beam", None),
        ]:
            self.assertEqual(prompts.settle(text, "English").replace("i'll", "ill"), want or text)

    def test_shorthand(self):
        for lang, text, want in [
            ("en", "nbd we can fix it", "no big deal we can fix it"),
            ("en", "idts he said no, idts", "i don't think he said no, i don't think so"),
            ("en", "ty for coming", "thank you for coming"),
            ("en", "ty is here, tell ty hi, NP hard, check my ig, GM cars", None),
            ("en", "i gtg", "i have to go"),
            ("fr", "slt cv et toi", "salut ça va et toi"),
            ("fr", "mon cv, je we, plus de PQ", None),
            ("fr", "pcq il pleut", "parce qu'il pleut"),
            ("es", "xq no vienes", "por qué no vienes"),
            ("es", "no fui xq llovia", "no fui porque llovia"),
            ("es", "salu2 y bss", "saludos y besos"),
            ("es", "cdo llegues me avisas", "cuando llegues me avisas"),
        ]:
            out, used = shorthand.write_out(text, lang)
            self.assertEqual(out, want or text)
            self.assertEqual(shorthand.put_back(out, used, 1), text)  # Light keeps it as typed
            self.assertEqual(shorthand.put_back(out, used, 3), out)
        self.assertEqual(shorthand.write_out("brb, tired tbh", "en")[0], "brb, tired tbh")  # the model knows these
        for text, out, grammar, want in [
            ("wya im outside", "Where are you? I'm outside.", 2, "Wya? I'm outside."),
            ("ily", "I love you", 1, "ily"),
            ("on my way, omw", "On my way, on my way.", 2, "On my way, omw."),
            ("fyi its closed", "For your information, it's closed.", 4, "FYI, it's closed."),
            ("nbd", "It's fine.", 2, "It's fine."),
        ]:
            self.assertEqual(shorthand.put_back(out, shorthand.write_out(text, "en")[1], grammar), want)
        self.assertEqual(shorthand.put_back("Je viens parce qu'il pleut.", shorthand.write_out("je viens pcq il pleut", "fr")[1], 2), "Je viens pcq il pleut.")

    def test_french_instructions(self):
        for text, want in [
            ("dis moi quand tu pars, et envoie moi la photo", "dis-moi quand tu pars, et envoie-moi la photo"),
            ("arrete de crier, tu menvoies le lien", "arrête de crier, tu m'envoies le lien"),
            ("desole pour le retard jai rate mon train", "désolé pour le retard, j'ai rate mon train"),
            ("jsuis en reunion desole, il a l'air desole", "je suis en reunion, désolé, il a l'air désolé"),
            ("tu mens, je tiens a toi, elle passe moi je reste", None),
            ("Marie lui a dit de venir", None),
            ("reste toi-même", None),
            ("passe nous voir", None),
            ("chuis en route, jvais rentrer", "je suis en route, je vais rentrer"),
            ("biz, a demain, on se voit la bas", "biz, à demain, on se voit là-bas"),
            ("g pas mange, 100 g pas plus", "j'ai pas mange, 100 g pas plus"),
        ]:
            self.assertEqual(prompts.settle(text, "French"), want or text)
        for src, out, want in [
            ("envoie ton adresse", "Envie-toi ton adresse.", "Envoie ton adresse."),
            ("envoie-moi la photo", "Envie-toi, envoie-moi la photo.", "Envoie-moi la photo."),
            ("regarde ca", "regardez ça", "regarde ça"),
            ("vous regarde quoi", "Vous regardez quoi ?", "Vous regardez quoi ?"),
            ("dis-moi ce que tu en penses", "Dis-lui ce que tu en penses.", "Dis-moi ce que tu en penses."),
            ("attends-moi devant", "J'attends-to devant.", "Attends-moi devant."),
            ("passe me voir demain", "Passe-moi de voir demain.", "Passe me voir demain."),
            ("pars contre il est là", "Par contre, il est là.", "Par contre, il est là."),
            ("arrête de crier", "Arrete de crier.", "Arrête de crier."),
            ("désolé pour le retard, j'ai raté mon train", "Désolé pour le retard que j'ai raté mon train.", "Désolé pour le retard, j'ai raté mon train."),
            ("arrête de m'embrasser", "Arrête de me embrasser.", "Arrête de m'embrasser."),
            ("vouliez-vous me l'offrir", "Vouliez-vous me offrir ?", "Vouliez-vous me l'offrir ?"),
        ]:
            self.assertEqual(typed.as_typed(src, out, "French", 2, 0), want)

    def test_nothing_made_up(self):
        for src, out, lang, want in [
            ("the meeting got pushed to 3", "The meeting got pushed to 3 PM.", "English", "The meeting got pushed to 3."),
            ("see u at 3pm", "See you at 3 PM.", "English", "See you at 3 PM."),
            ("voy tarde", "Voy a tarde.", "Spanish", "Voy tarde."),
            ("le resto était complet", "Le reste était complet.", "French", "Le resto était complet."),
        ]:
            self.assertEqual(typed.as_typed(src, out, lang, 2, 0), want)
        self.assertTrue(prompts.small_dropped("on ira a la mer", "Je vais aller à la mer.", "French"))
        self.assertFalse(prompts.small_dropped("ca me va", "Cela me va.", "French"))

    def test_puts_accents_in(self):
        for lang, text, want in [
            ("French", "ma belle mere debarque, il a de la fievre", "ma belle mère debarque, il a de la fièvre"),
            ("French", "on a croise ton oncle, jai casse la vitre et oublier mes cles", "on a croisé ton oncle, j'ai cassé la vitre et oublier mes clés"),
            ("French", "le chien a mange mes chaussons a cause de toi", "le chien a mangé mes chaussons a cause de toi"),
            ("French", "mon patron ma refuse mes conges", "mon patron m'a refusé mes congés"),
            ("French", "ferme ma porte, ta note des partiels", None),
            ("French", "ta mange ? elle est arrive, leur vol a été annuler", "t'as mangé ? elle est arrivée, leur vol a été annulé"),
            ("French", "elle est calme, c'est super, j'en ai marre, on a danse demain", None),
            ("French", "je les ai appeler, jai recu un colis abime", "je les ai appelés, j'ai reçu un colis abîmé"),
            ("French", "ca te va, il est age de 5 ans, l'age de pierre", "ça te va, il est âgé de 5 ans, l'âge de pierre"),
            ("French", "tu jetais un oeil, l'été commence, les avions décoller", None),
            ("French", "ou est ce que tu vas, tu viens ou pas", "où est ce que tu vas, tu viens ou pas"),
            ("French", "click on the general settings of the region", None),
            ("French", "ON A MANGE A LECOLE", None),
            ("Spanish", "se me perdio el telefono el sabado", "se me perdió el teléfono el sábado"),
            ("Spanish", "tiene 5 anos, el ano que viene, traeme agua", "tiene 5 años, el año que viene, tráeme agua"),
            ("Spanish", "me quede dormido, les mande la factura", "me quedé dormido, les mande la factura"),
            ("Spanish", "te guste o no, que me quede aquí, se vio bien, nos mando", "te guste o no, que me quede aquí, se vio bien, nos mandó"),
            ("Spanish", "trabaja en canada con paris y la version web", "trabaja en canada con parís y la versión web"),
            ("French", "bonne fete, on fete ca", "bonne fête, on fête ça"),
            ("French", "le medecin ma prescrit du repos, la voisine a porte plainte", "le médecin m'a prescrit du repos, la voisine a porté plainte"),
            ("Spanish", "el gato araño el sofa, el cartero dejo un aviso", "el gato arañó el sofá, el cartero dejó un aviso"),
            ("Spanish", "la verdad me quedo en casa, el curso completo la semana que viene, se rio", None),
            ("Spanish", "la gente estan enojados, las fotos de la gente estan borrosas", "la gente está enojados, las fotos de la gente están borrosas"),
            ("Spanish", "la sopa esta sosa, mi hermana esta noche viene, la chica esta me dijo", "la sopa está sosa, mi hermana esta noche viene, la chica esta me dijo"),
            ("Spanish", "no se donde esta, no se lo dije, ya no se", "no sé dónde esta, no se lo dije, ya no sé"),
            ("Spanish", "nos cobraron de mas, cuanto te costo, te llego mi correo", "nos cobraron de más, cuánto te costó, te llegó mi correo"),
            (None, "ma mere", None),
        ]:
            self.assertEqual(accents.settle(text, lang), want or text)

    def test_who_did_it_must_stay(self):
        self.assertTrue(prompts.negation_changed("nos cobraron de más", "No nos cobraron más."))
        self.assertTrue(prompts.negation_changed("nos da igual", "No me importa."))
        self.assertFalse(prompts.negation_changed("nos se que hacer", "No sé qué hacer."))
        self.assertTrue(prompts.negation_changed("me dijo que descansara", "Me dijo que deje de descansar."))
        self.assertFalse(prompts.negation_changed("para ya de gritar", "Deja de gritar ya."))
        self.assertEqual(prompts.small_dropped("on a croisé ton oncle", "On un croisé de ton oncle.", "French"), ["a"])
        self.assertEqual(prompts.small_dropped("on a croisé ton oncle au marché", "On un croisement de ton oncle à la gare.", "French"), ["a"])
        self.assertEqual(prompts.small_dropped("on a raté la séance", "J'ai raté la séance.", "French"), ["on", "a"])
        for src, out in [("on a raté la séance", "Nous avons raté la séance."), ("j'ai pas vu", "Je n'ai pas vu."), ("t'as mangé", "Vous avez mangé ?")]:
            self.assertEqual(prompts.small_dropped(src, out, "French"), [])

    def test_words_stay_as_typed(self):
        for lang, step, src, out, want in [
            ("French", 2, "prête ta perceuse", "Prête ta percerce.", "Prête ta perceuse."),
            ("French", 2, "mon ordi rame grave", "Mon cœur est grave.", "Mon ordi rame grave."),
            ("French", 2, "ils ont un chaton", "Ils ont un chat.", "Ils ont un chaton."),
            ("French", 2, "les poubelles dsl", "Les poubelles d'les.", "Les poubelles dsl."),
            ("French", 2, "pk tu viens pas", "Pas, tu viens pas?", "Pk, tu viens pas?"),
            ("French", 3, "pk tu viens pas", "Tu viens pas?", "Pourquoi tu viens pas?"),
            ("French", 3, "viens stp", "Viens, s'il te plaît.", None),
            ("French", 2, "il m'a passé son dossier", "Il a passé son dossier.", "Il m'a passé son dossier."),
            ("French", 2, "les enfant sont parti", "Les enfants sont partis.", None),
            ("French", 2, "tu me rapportes du pain", "Tu me rapportés du pain.", "Tu me rapportes du pain."),
            ("French", 2, "faut que je rende les livres", "Il faut que je rendes les livres.", "Il faut que je rende les livres."),
            ("French", 2, "les tomates c'est abusé", "Les tomates est abusé.", "Les tomates c'est abusé."),
            ("French", 2, "si ça t'arrange", "Si ça te arrange.", "Si ça t'arrange."),
            ("French", 3, "on a raté la séance", "J'ai raté la séance.", "On a raté la séance."),
            ("French", 2, "on a croisé ton oncle", "Oui, tu as croisé ton oncle.", "On a croisé ton oncle."),
            ("French", 4, "on a raté la séance", "Nous avons raté la séance.", None),
            ("French", 2, "elle a accouché", "Elle est accouchée.", "Elle a accouché."),
            ("French", 2, "elle a arrivé hier", "Elle est arrivée hier.", None),
            ("Spanish", 2, "mi cuñado se compró una moto", "Mi tío compró una moto.", "Mi cuñado se compró una moto."),
            ("Spanish", 2, "acuérdate de sacar la basura", "Recuerda sacar la basura.", "Acuérdate de sacar la basura."),
            ("Spanish", 2, "a ver cuándo vienes", "Para ver cuándo vienes.", "A ver cuándo vienes."),
            ("Spanish", 2, "yo tan bien quiero ir", "Yo también quiero ir.", None),
            ("Spanish", 2, "un montón de deberes", "Un montón de deberas.", "Un montón de deberes."),
            ("Spanish", 2, "ahí está, otra ves", "Aquí está, otra vez.", "Ahí está, otra vez."),
            ("Spanish", 2, "le dieron el alta", "Le diieron el alta.", "Le dieron el alta."),
            ("Spanish", 3, "xq no me avisaste", "No me avisaste.", "Por qué no me avisaste."),
            ("English", 3, "lmk when you're here", "Thanks for letting me know you're here.", "Let me know when you're here."),
            ("English", 2, "omw just getting my coat", "Oh, just getting my coat.", "Omw, just getting my coat."),
            ("English", 2, "she go to school", "She goes to school.", None),
            ("English", 2, "i went their", "I went there.", None),
            ("English", 2, "the house is lovely", "The mouse is lovely.", "The house is lovely."),
            ("Spanish", 2, "me tiene harta", "Me tiene carta blanca.", "Me tiene harta."),
        ]:
            self.assertEqual(typed.as_typed(src, out, lang, step, 0), want or out)
        hints = [("rapportes", ["rapportés"])]
        self.assertEqual(typed.as_typed("tu me rapportes du pain", "Tu me rapportés du pain.", "French", 2, 0, hints), "Tu me rapportes du pain.")

    def test_whom_stays(self):
        self.assertEqual(verbs.whom_as_typed("tu mamá la llamó", "Tu mamá me llamó.", "Spanish"), "Tu mamá la llamó.")
        self.assertEqual(verbs.whom_as_typed("lo llamé ayer", "Le llamé ayer.", "Spanish"), "Le llamé ayer.")

    def test_spanish_pronouns_stay_as_typed(self):
        for src, out, want in [
            ("se me perdió el cargador, me prestas el tuyo", "Me perdió el cargador, te prestas el tuyo.", "Se me perdió el cargador, me prestas el tuyo."),
            ("nos subieron el alquiler", "No subieron el alquiler.", "Nos subieron el alquiler."),
            ("cuando me pagas lo que te presté", "Cuando te pagas lo que te presté?", "Cuando me pagas lo que te presté?"),
            ("quería avisarle que no voy", "Quería avisarte que no voy.", "Quería avisarle que no voy."),
            ("os quedáis a cenar", "Qué quedáis a cenar?", "Os quedáis a cenar?"),
            ("échale sal", "Échala sal.", "Échale sal."),
            ("me lo dijo ayer", "Me lo dijo ayer.", None),
        ]:
            self.assertEqual(verbs.whom_as_typed(src, out, "Spanish"), want or out)
        for src, out, want in [
            ("me tiene harta", "Me lo tiene harta.", "Me tiene harta."),
            ("ya te dije", "Ya te lo dije.", "Ya te dije."),
            ("me lo dijo ayer", "Me lo dijo ayer.", None),
            ("te las traigo luego", "Te las traigo luego.", None),
            ("no me dijo nada me lo dijo ella", "No me dijo nada, me lo dijo ella.", None),
            ("ella lo dejo en visto", "Ella lo lo dejó en visto.", "Ella lo dejó en visto."),
        ]:
            self.assertEqual(verbs.it_as_typed(src, out, "Spanish"), want or out)

    def test_rare_words_are_looked_up_in_their_file(self):
        for code in ("en", "es", "fr"):
            words = prompts._rare(code)
            every = sorted(words)
            self.assertGreater(len(every), 1000)
            for w in [every[0], every[-1], *every[:: len(every) // 50]]:
                self.assertIn(w, words)
                self.assertNotIn(w + "zq", words)
            for w in ("", "\n", "a\nb", "zzzzzz", "ÿÿÿ"):
                self.assertNotIn(w, words)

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
            ("he comido mucho", "Comí mucho", "He comido mucho"), ("he perdido las llaves", "Me perdí las llaves", "He perdido las llaves"), ("has llegado tarde", "Llegó tarde", "Has llegado tarde"),
            ("me he perdido", "Me perdí", "Me he perdido"), ("ya he comido", "Ya he comido", None),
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
            ("hace mucho que no nos vemos", "Ha mucho que no nos veamos", "Hace mucho que no nos vemos"),
            ("el médico me dijo que descansara", "El médico me dijo que descanse", "El médico me dijo que descansara"),
            ("está lloviendo llévate un paraguas", "Está lloviendo y llevas un paraguas", "Está lloviendo y llévate un paraguas"),
        ]:
            self.assertEqual(verbs.as_typed(src, out, "Spanish"), want or out, src)
        self.assertEqual(verbs.as_typed("me mandas eso", "Me manda eso", "Spanish", formal=True), "Me manda eso")
        self.assertEqual(verbs.as_typed("jai manger", "J'ai mangé", "French"), "J'ai mangé")

    def test_spanish_verbs_that_need_no_judgement(self):
        for text, want in [
            ("me a pasado, no e visto nada", "me ha pasado, no he visto nada"),
            ("se me olvido decirte, se te cayo", "se me olvidó decirte, se te cayó"),
            ("ellos no quiere venir", "ellos no quieren venir"),
            ("mis papas viene el sabado", "mis papás vienen el sabado"),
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

    def test_french_verbs_that_need_no_judgement(self):
        for text, want in [
            ("tu peut venir si tu veut", "tu peux venir si tu veux"),
            ("on vas manger, il fais froid", "on va manger, il fait froid"),
            ("jai fais les courses", "j'ai fait les courses"),
            ("elle a prit le bus", "elle a pris le bus"),
            ("vous avez finit vos devoirs", "vous avez fini vos devoirs"),
            ("on a etait au cinema", "on a été au cinéma"),
            ("je suis allez au marché", "je suis allé au marché"),
            ("il c'est endormi, on c'est bien amusé", "il s'est endormi, on s'est bien amusé"),
            ("je c'est pas quoi faire", "je sais pas quoi faire"),
            ("je lui est donné mon numéro", "je lui ai donné mon numéro"),
            ("il mon dit de venir", "ils m'ont dit de venir"),
            ("il son partis sans nous", "ils sont partis sans nous"),
            ("tu leurs a dit quoi", "tu leur as dit quoi"),
            ("sait tu ou est mon chargeur", "sais-tu où est mon chargeur"),
            ("c'est toi qui a raison", "c'est toi qui as raison"),
            ("j'aurai du t'écouter", "j'aurais dû t'écouter"),
            ("tu pense quoi, tu sera là", "tu penses quoi, tu seras là"),
            ("je voulait te dire, il voulais pas", "je voulais te dire, il voulait pas"),
            ("tes parents sont déjà partit", "tes parents sont déjà partis"),
            ("elle s'est casse la jambe", "elle s'est cassé la jambe"),
            ("appel moi des que tu peux", "appelle-moi dès que tu peux"),
            ("on c'est trompe de route", "on s'est trompé de route"), ("je suis pas prete", "je suis pas prête"),
            ("quand il s'est arrete", "quand il s'est arrêté"), ("elle s'est leve tard", "elle s'est levée tard"),
            ("la ou tu habites", "là où tu habites"), ("dis-moi si il vient", "dis-moi s'il vient"), ("jy vais", "j'y vais"), ("vous etiez ou hier soir", "vous étiez où hier soir"),
            ("ca marche a plus tard", "ça marche à plus tard"), ("on part a quelle heure", "on part à quelle heure"),
            ("elle dis quelle est malade", "elle dit qu'elle est malade"), ("dis-moi quelle est ta couleur", None),
            ("ta manger quoi", "t'as manger quoi"), ("le livre que tu ma prete", "le livre que tu m'as prêté"),
            # nothing wrong with these
            ("la soupe que j'ai était chaude", None), ("as-tu fait tes devoirs", None), ("c'est nous qui sommes venus", None),
            ("il y a dis donc du monde", None), ("il n'a jamais dit ça", None), ("il est assez tard, il est chez lui", None),
            ("j'ai du pain et du mal à dormir", None), ("j'ai du faire-part", None), ("il y a des que je connais pas", None), ("tu et moi", None), ("il y a peu de monde", None),
            ("vrai ou faux, tu viens ou tu restes", None), ("elle c'est ma sœur", None), ("que veux-tu, que fait-il", None),
        ]:
            self.assertEqual(accents.settle(text, "French"), want or text)

    def test_one_verb_for_one_subject(self):
        self.assertEqual(french.as_typed("quelle heure on doit partir", "Quelle heure faut-on doit partir ?", 2, 0), "Quelle heure on doit partir ?")
        self.assertEqual(french.as_typed("wesh t'as fini", "Wesh, as-t'as fini ?", 2, 0), "Wesh, t'as fini ?")
        self.assertEqual(french.as_typed("tu veux venir", "Veux-tu venir ?", 2, 0), "Veux-tu venir ?")

    def test_french_stays_as_typed(self):
        for src, out, want in [
            ("je lui dirai demain", "Je dirai demain.", "Je lui dirai demain."),
            ("il y en a plus", "Il y a plus.", "Il y en a plus."),
            ("tu avais faim", "Tu as faim.", "Tu avais faim."),
            ("son mari est la", "Ton mari est là.", "Son mari est là."),
            ("je suis prête", "Je suis prêt.", "Je suis prête."),
            ("penses-tu venir", "Pensez-vous venir ?", "Penses-tu venir ?"),
            ("où puis-je apprendre", "Où je peux apprendre ?", "Où puis-je apprendre ?"),
            ("tu as ouvert la porte", "Tu es ouvert la porte.", "Tu as ouvert la porte."),
            ("comment appelle-t-on ça", "Comment appelle ça ?", "Comment appelle-t-on ça ?"),
            ("je ne pense pas que ce soit vrai", "Je ne pense pas que c'est vrai.", "Je ne pense pas que ce soit vrai."),
            ("on part samedi", "On part ce samedi.", "On part samedi."),
            ("on s'est pas vu", "On ne se voit pas vu.", "On ne s'est pas vu."),
            ("on s'est pas vu", "On ne se voit pas.", "On ne s'est pas vu."),
            ("j'en peux plus de lui", "Je ne peux plus supporter lui.", None),
            ("j'en peux plus", "Je peux plus.", "J'en peux plus."),
            ("ne t'approche pas, il est contagieux", "Ne pas t'approcher pas, il est contagieux.", "Ne t'approche pas, il est contagieux."),
            ("on mange a midi", "On mange midi.", "On mange à midi."),
            ("son frère et lui sont proches", "Tu frère et il sont proches.", "Son frère et lui sont proches."),
            ("je suis trop contente pour toi", "Je suis trop contents pour toi.", "Je suis trop contente pour toi."),
            ("nos voisins font du bruit", "Nous voisins font du bruit.", "Nos voisins font du bruit."),
            ("quel âge avais-tu quand tu as fait ça", "Quel âge avais-tu quand tu as fait ça ?", None),
            ("quel âge avais-tu quand tu as fait ça", "Quel âge as-tu quand tu as fait ça ?", "Quel âge avais-tu quand tu as fait ça ?"),
            ("désolé si je t'ai causé des ennuis", "Désolé si j'ai causé des ennuis.", "Désolé si je t'ai causé des ennuis."),
            ("je l'ai surprise à mentir", "Je me suis surprise à mentir.", "Je l'ai surprise à mentir."),
            ("laisse ton oncle y réfléchir", "Laisse ton oncle et réfléchir.", "Laisse ton oncle y réfléchir."),
            ("ne te décourage pas", "Ne pas te décourager.", "Ne te décourage pas."),
            ("ne pas te décourager", "Ne pas te décourager.", None),
            ("s'il vient cet après-midi", "Si il vient ce après-midi.", "S'il vient cet après-midi."),
            ("comme si j'étais là", "Comme si je suis là.", "Comme si j'étais là."),
            ("je le ferai demain", "Je ferai cela demain.", "Je ferai cela demain."),
            ("t'as mis où les clés", "T'as mis où sont les clés ?", "T'as mis où les clés ?"),
            ("on va chez lea", "On va chez la.", "On va chez Lea."),
            # a mistake is no reason to go back
            ("elle a prit le bus", "Elle a pris le bus.", None),
            ("vous avez finit", "Vous avez fini.", None),
            ("je suis allez au marché", "Je suis allé au marché.", None),
            ("c'est moi qui a fait ça", "C'est moi qui ai fait ça.", None),
            ("on a etait au cinéma", "On était au cinéma.", None),
            ("je lui est donné", "Je lui donne.", None),
            ("il voulais venir", "Il voulait venir.", None),
            ("hier je mange chez lui", "Hier, j'ai mangé chez lui.", None),
            ("on a manger", "On a mangé.", None),
            ("je lui aide", "Je l'aide.", None),
            ("il les parle", "Il leur parle.", None),
            ("nous avons été au parc", "Nous sommes allés au parc.", None),
            ("il est plus grand de moi", "Il est plus grand que moi.", None),
        ]:
            self.assertEqual(french.as_typed(src, out, 2, 0), want or out)
        for src, out, grammar in [  # Polished and Formal put things another way on purpose
            ("tu peux venir", "Vous pouvez venir.", 4), ("t'as vu mon message", "Avez-vous vu mon message ?", 4), ("penses-tu venir", "Pensez-vous venir ?", 4),
            ("dis-moi quand t'es là", "Dites-moi quand vous serez là.", 4), ("je t'appelle", "Je vous appelle.", 4), ("je veux te parler", "Je souhaiterais vous parler.", 4),
            ("on se voit demain", "Nous nous voyons demain.", 4), ("on a fini", "Nous avons fini.", 3), ("je veux un café", "Je voudrais un café.", 3),
        ]:
            self.assertEqual(french.as_typed(src, out, grammar, 0), out)

    @unittest.skipUnless(importlib.util.find_spec("lingua"), "needs the engine's packages")
    def test_language_of_short_messages(self):
        for text, want in [("on va au resto samdi, tu vien?", "French"), ("on part a quwelle heure", "French"),
                           ("me voy al cine con tu hermano", "Spanish"), ("we go to the resto on sunday", "English"),
                           ("j'adore dormir", "French"), ("jadore ca", "French"), ("tu es bavard", "French"), ("jadmire ta perseverance", "French"),
                           ("no me acuses", "Spanish"), ("ntp", "Spanish"), ("voy a dormir", "Spanish"), ("je m'en vais a partir de 17h", "French"), ("d'you mind", "English")]:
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

    def test_minimal(self):
        for lang, src, out, want in [
            # the model corrects all of it; only the garbled words are taken from it
            ("English", "dont forget teh keys, she want them bakc", "Don't forget the keys, she wants them back.", "dont forget the keys, she want them back"),
            ("English", "Thansk for the the help", "Thanks for the help.", "Thanks for the help"),
            ("English", "i got it form my brother", "I got it from my brother.", "i got it from my brother"),
            ("English", "sooo tired, cu tmrw", "So tired, see you tomorrow.", "sooo tired, cu tmrw"),
            ("English", "me and him was late", "He and I were late.", "me and him was late"),
            ("English", "im on the 4th floor", "I'm on the 4 the floor", "im on the 4th floor"),
            ("English", "i went forthe milk", "I went for the milk.", "i went for the milk"),
            ("Spanish", "cuando lo metio no me creyo", "cuando lo metí no me creo", "cuando lo metio no me creyo"),
            ("Spanish", "esta pesadisima, sugeri otra", "está pesadilla, sugerir otra", "esta pesadisima, sugeri otra"),
            ("Spanish", "te mando el docmuento mañana xfa", "Te mando el documento mañana, por favor.", "te mando el documento mañana xfa"),
            ("Spanish", "la emjor", "la emjor", "la mejor"),
            ("Spanish", "mi telfono no carga, fuistes tu", "Mi teléfono no carga, ¿fuiste tú?", "mi teléfono no carga, fuistes tu"),
            ("Spanish", "nos vemos el mircoles", "Nos vemos el miércoles.", "nos vemos el miércoles"),
            ("English", "can we resheduel", "Can we reschedule?", "can we reschedule"),
            ("English", "tahts not it", "That's not it.", "thats not it"),
            ("English", "i brogth snacks", "I brought snacks.", "i brought snacks"),
            ("French", "je suis so tired", "Je suis son tire.", "je suis so tired"),
            ("French", "jpeux pas, jai oublier mes clés", "Je ne peux pas, j'ai oublié mes clés.", "jpeux pas, jai oublier mes clés"),
            ("French", "vous avez manger au retsaurant ?", "Avez-vous mangé au restaurant ?", "vous avez manger au restaurant ?"),
            ("French", "promets de pas t'enerver", "promets de ne pas énerver", "promets de pas t'enerver"),
        ]:
            self.assertEqual(minimal.as_written(src, out, lang), want, src)
        self.assertTrue(minimal.is_typed("hey can u send me that", "English"))
        self.assertTrue(minimal.is_typed("Nos vemos mañana", "Spanish"))
        self.assertFalse(minimal.is_typed("Moreover, this pivotal solution lets us delve into the details.", "English"))
        self.assertFalse(minimal.is_typed("I'll see you tomorrow.", "English"))
        # Formal / AI text without a final period is not typed-by-hand, while casual "!!" is.
        for lang, text in [
            ("English", "I would like to request a refund for my order"),
            ("Spanish", "Claro, espero que este mensaje te ayude"),
            ("French", "Veuillez trouver ci-joint le document"),
            ("French", "N'hésitez pas à me contacter si vous avez besoin d'aide"),
        ]:
            self.assertFalse(minimal.is_typed(text, lang), text)
            self.assertFalse(minimal.by_hand(text, lang), text)
        for text in ("It is so good!!", "I am so excited!!"):
            self.assertTrue(minimal.by_hand(text, "English"), text)

    def test_smart_quotes_and_all_caps_and_false_positives(self):
        # macOS Smart Quotes (’): contractions stay intact in typo_hints, same_words, draft, and French proper names.
        for text in ("I couldn’t find it.", "She wasn’t ready.", "We weren’t invited.", "He hasn’t called.", "They hadn’t arrived.", "You shouldn’t go."):
            self.assertEqual(prompts.typo_hints(text, "English"), [], text)
        self.assertEqual(draft.guess("I couldn’t find it.", "English", 2, prompts.typo_hints("I couldn’t find it.", "English")), "I couldn’t find it.")
        self.assertTrue(prompts.same_words("I didn’t go there", "I didn't go there."))
        self.assertEqual(prompts.dropped_words("I couldn’t find it.", "I couldn't find it."), [])
        self.assertEqual(prompts.novel_words("I couldn’t find it.", "I couldn't find it."), [])
        self.assertEqual(french.as_typed("j'ai vu N’Golo Kanté", "J'ai vu N’Golo Kanté.", 2, 0), "J'ai vu N’Golo Kanté.")
        self.assertEqual(french.as_typed("tu connais M’Bappé ?", "Tu connais M’Bappé ?", 2, 0), "Tu connais M’Bappé ?")
        self.assertEqual(french.as_typed("j’crois que oui", "J’crois que oui.", 2, 0), "J’crois que oui.")
        self.assertEqual(french.as_typed("je vais a ndjamena", "Je vais à N'Djamena.", 2, 0), "Je vais à N'Djamena.")
        # IndexError guard when French model output has no words.
        self.assertEqual(french.as_typed("Bonjour", "😊", 2, 0), "😊Bonjour ")
        self.assertEqual(french.as_typed("A", "", 2, 0), "A ")
        # Light demonstrative at index 0 and all-caps preservation through accents.settle + light.as_typed.
        self.assertEqual(light.as_typed("esta casa es grande", "este casa es grande", "Spanish"), "esta casa es grande")
        self.assertEqual(light.as_typed("este libro es bueno", "esta libro es bueno", "Spanish"), "este libro es bueno")
        self.assertEqual(accents.settle("ayudame PORFAVOR te lo pido", "Spanish"), "ayúdame POR FAVOR te lo pido")
        self.assertEqual(accents.settle("please DONT do that", "English"), "please DON'T do that")
        self.assertEqual(accents.settle("I CANT believe it", "English"), "I CAN'T believe it")
        self.assertEqual(accents.settle("literally NOONE cares", "English"), "literally NO ONE cares")
        self.assertEqual(accents.settle("that is ALOT of money", "English"), "that is A LOT of money")
        self.assertEqual(accents.settle("no lo creo ENSERIO", "Spanish"), "no lo creo EN SERIO")
        raw = "me voy A LA PLAYA PORFAVOR"
        self.assertEqual(light.as_typed(accents.settle(raw, "Spanish"), "me voy a la playa, por favor.", "Spanish", raw=raw), "me voy A LA PLAYA, POR FAVOR.")
        raw2 = "ayudame AVECES no puedo"
        self.assertEqual(light.as_typed(accents.settle(raw2, "Spanish"), "ayúdame, a veces no puedo.", "Spanish", raw=raw2), "ayúdame, A VECES no puedo.")
        # Spanish _HAVE subject agreement & abeces/beces split.
        for text in ("el as perdido de la baraja", "tengo el as guardado", "ella as dicho eso", "el e visto eso", "el an venido"):
            self.assertEqual(accents.settle(text, "Spanish"), text)
        self.assertEqual(accents.settle("el a venido y yo e visto", "Spanish"), "el ha venido y yo he visto")
        self.assertEqual(prompts.settle("a beces voy al cine", "Spanish"), "a veces voy al cine")
        self.assertEqual(prompts.settle("muchas beces te dije", "Spanish"), "muchas veces te dije")
        self.assertEqual(prompts.settle("abeces voy al cine", "Spanish"), "a veces voy al cine")
        # UK/US loanword non-pairs.
        self.assertEqual(typed.spelling_as_typed("notre dame", "noter dame", "English"), "noter dame")
        # English mixups & prompts.settle false positives.
        for text in (
            "please no!", "Oh please no, not again", "I changed my answer from yes to no.",
            "It's just past my bedtime", "We drove just past the store", "I need an I.D. card",
            "the pay of the workers", "the switch of my phone", "some shoes of my sister",
            "I went though it was raining",
            "Because something came up at work.", "He said something came up.", "Unfortunately something came up.",
        ):
            self.assertEqual(prompts.settle(text, "English"), text)
        self.assertEqual(prompts.settle("please no that I care", "English"), "please know that I care")
        self.assertEqual(prompts.settle("I don't no.", "English"), "I don't know.")
        # French false positives in french.py, agree.py, accents.py.
        self.assertEqual(french.as_typed("tu as mis te chaussures", "Tu as mis tes chaussures.", 2, 0), "Tu as mis tes chaussures.")
        self.assertEqual(french.as_typed("j'ai vu me amis", "J'ai vu mes amis.", 2, 0), "J'ai vu mes amis.")
        self.assertEqual(french.as_typed("je heurte le mur", "Je heurte le mur.", 2, 0), "Je heurte le mur.")
        self.assertEqual(french.as_typed("la SA a décidé", "La SA a décidé.", 2, 0), "La SA a décidé.")
        self.assertEqual(agree.settle("on utilise Jest pour les tests", prompts._freqs("fr")), "on utilise Jest pour les tests")
        self.assertEqual(agree.settle("j'est mangé", prompts._freqs("fr")), "j'ai mangé")
        self.assertEqual(accents.settle("va sur ca.fr pour voir", "French"), "va sur ca.fr pour voir")
        self.assertEqual(accents.settle("déployé sur ca-central-1", "French"), "déployé sur ca-central-1")
        self.assertEqual(accents.settle("il est genre trop sympa", "French"), "il est genre trop sympa")
        self.assertEqual(accents.settle("elle est genre super cool", "French"), "elle est genre super cool")
        # Shorthand bare sentence-end "sat" stays past tense, while explicit weekday contexts still expand.
        for text in ("the teacher sat.", "my friend sat.", "while John sat.", "where everyone sat."):
            self.assertEqual(shorthand.write_out(text, "en")[0], text)
        self.assertEqual(shorthand.write_out("see you on sat", "en")[0], "see you on saturday")
        self.assertEqual(shorthand.write_out("dinner sat night", "en")[0], "dinner saturday night")

    def test_engine_rule_invariants(self):
        # keep.py: balanced URL brackets, regex metachar own words, and numbers_as_typed edge separators.
        masked, kept = keep.mask("see https://en.wikipedia.org/wiki/Foo_(bar) and C++ today", ["C++"])
        self.assertEqual(keep.unmask(masked, kept), "see https://en.wikipedia.org/wiki/Foo_(bar) and C++ today")
        self.assertEqual(keep.numbers_as_typed("1,000 and 1.000", "1.000 and 1,000"), "1,000 and 1.000")
        self.assertEqual(keep.numbers_as_typed("10,000 CHF", "10'000 CHF"), "10'000 CHF")
        self.assertEqual(keep.numbers_as_typed("10,000 €", "10\u202f000 €"), "10\u202f000 €")
        # others.py: line_language switches only on clear lines, join keeps stand-ins intact.
        self.assertEqual(others.line_language("ok", "English"), "English")
        self.assertEqual(others.line_language("on se voit demain soir", "English"), "French")
        self.assertEqual(others.line_language("nos vemos mañana por la tarde", "English"), "Spanish")
        # verbs.py: going_as_typed restores dropped "voy a" and skips non-Spanish.
        self.assertEqual(verbs.going_as_typed("no se si voy a poder ir", "No sé si poder ir.", "Spanish"), "No sé si voy a poder ir.")
        self.assertEqual(verbs.going_as_typed("voy a poder", "poder", "English"), "poder")
        # agree.py: direct subject-verb & participle agreement invariants.
        fr = prompts._freqs("fr")
        self.assertEqual(agree.settle("vous faisez quoi et nous somme prêts", fr), "vous faites quoi et nous sommes prêts")
        self.assertEqual(agree.settle("c'est moi qui a raison", fr), "c'est moi qui ai raison")
        self.assertEqual(agree.settle("elles sont parti tôt", fr), "elles sont parties tôt")
        self.assertEqual(agree.settle("j'ai perdue mon sac", fr), "j'ai perdu mon sac")
        self.assertEqual(agree.settle("j'ai oublie mon sac", fr), "j'ai oublie mon sac")
        # light.py: loose mode skips word reversions while keeping capitals.
        self.assertEqual(light.as_typed("Hello WORLD", "greetings, universe.", "English", loose=True), "Greetings, UNIVERSE.")
        # engine.py: mixed-language line starting with a stand-in URL/email is not uppercased, and tabbed blockquotes stay quoted.
        self.assertTrue(keep.STAND_IN.match("https://a1.com es genial"))
        self.assertTrue(keep.STAND_IN.match("a1@a.com es mi correo"))
        parts = keep.BREAKS.split("> quoted\tcol2\nnormal line")
        in_quote = False
        corrected_indices = []
        for idx in range(0, len(parts), 2):
            at_start = idx == 0 or parts[idx - 1] != "\t"
            if at_start:
                in_quote = parts[idx].lstrip().startswith(">")
            if not in_quote:
                corrected_indices.append(parts[idx])
        self.assertEqual(corrected_indices, ["normal line"])

    def test_right_as_typed(self):
        """Everyday text that a rule took for a mistake, with the mistake next to it that the rule is for."""
        same = None
        for lang, text, want in [
            ("English", "when i feel down i call my mom", same), ("English", "i feel off today", same), ("English", "they feel over the moon", same),
            ("English", "i feel down the stairs", "i fell down the stairs"), ("English", "he feel asleep", "he fell asleep"),
            ("English", "i fell sick last week", same), ("English", "i dont fell sick", "i don't feel sick"),
            ("English", "is this the way to hot springs", same), ("English", "on my way to big bear", same), ("English", "this is way to hard", "this is way too hard"),
            ("English", "i know something came up", same), ("English", "maybe something came up", same),
            ("English", "sorry something came up", "sorry - something came up"), ("English", "cant make it something came up", "can't make it - something came up"),
            ("English", "fix your wrong answers", same), ("English", "your starting salary is 50k", same), ("English", "your hungry customers", same),
            ("English", "your going away party", same), ("English", "your wrong about that", "you're wrong about that"), ("English", "your planning to go", "you're planning to go"),
            ("English", "let it form a crust", same), ("English", "i got it form him", "i got it from him"), ("English", "it's so nice here it never rains", same),
            ("English", "good to here from you", "good to hear from you"), ("English", "i took that dose this morning", same), ("English", "that dose not work", "that does not work"),
            ("English", "take a piece off the top", same), ("English", "can i sue that company", same), ("English", "can i sue it", "can i use it"), ("English", "are you new", same), ("English", "i new you would", "i knew you would"),
            ("English", "take your shoes of", "take your shoes off"), ("English", "the shoes of my sister", same),
            ("French", "il a 30 ans et a plus d'expérience que moi", same), ("French", "il est sérieux et a toute ma confiance", same),
            ("French", "salut a plus les gars", "salut à plus les gars"), ("French", "a toute", "à toute"), ("French", "on lance les dés demain", same),
            ("French", "dés que tu peux", "dès que tu peux"), ("French", "c'est un meme drôle", same), ("French", "dans un meme temps", "dans un même temps"),
            ("French", "alors quelle est vraiment la différence", same), ("French", "je pense quelle est partie", "je pense qu'elle est partie"),
            ("Spanish", "haver si vienes", "a ver si vienes"),
            # What a narrower rule must still correct.
            ("English", "he doesnt fell sick", "he doesn't feel sick"), ("English", "if your hungry i can cook", "if you're hungry i can cook"), ("English", "your wrong bro", "you're wrong bro"),
            ("English", "when your planning for the week", "when you're planning for the week"), ("English", "your acting so weird", "you're acting so weird"), ("English", "that dose the trick", "that does the trick"),
            ("English", "a piece off the cake", "a piece of the cake"), ("English", "she feel down yesterday", "she fell down yesterday"), ("English", "i feel off my bike", "i fell off my bike"), ("English", "i feel off my game", same),
            ("English", "cant talk something came up", "can't talk - something came up"), ("English", "can you hear me form there", "can you hear me from there"), ("English", "do it form home", "do it from home"),
            ("English", "im on the way to there house", "i'm on the way to their house"),
            ("French", "je pense quelle est vraiment gentille", "je pense qu'elle est vraiment gentille"), ("French", "parce quelle est vraiment la meilleure", "parce qu'elle est vraiment la meilleure"),
            ("French", "je crois quelle a leur numéro", "je crois qu'elle a leur numéro"), ("French", "alors quelle est leur adresse", same), ("French", "alors quelle est vraiment gentille", "alors qu'elle est vraiment gentille"),
            ("French", "a plus on se voit demain", "à plus on se voit demain"), ("French", "et a plus le temps", same), ("French", "appelle les dés que tu peux", "appelle les dès que tu peux"),
        ]:
            self.assertEqual(accents.settle(text, lang), want or text)
        for lang, text, want in [
            ("en", "she is an rn at the hospital", same), ("en", "im busy rn", "im busy right now"), ("en", "moving to nashville tn", same), ("en", "see you tn", "see you tonight"),
            ("fr", "j'ai un ds de maths", same), ("fr", "mets les ds le sac", "mets les dans le sac"), ("en", "do you want to tn", "do you want to tonight"), ("en", "i moved to tn", same), ("fr", "je suis ds le bus", "je suis dans le bus"), ("fr", "il reste du pq ?", same), ("fr", "pq tu dis ça", "pourquoi tu dis ça"),
            ("es", "un disco de 2 tb", same), ("es", "yo tb voy", "yo también voy"),
        ]:
            self.assertEqual(shorthand.write_out(text, lang)[0], want or text)
        for text, want in [("we are open monday - friday 9 - 5", same), ("open 9am - noon", same), ("lun - ven 9h - 18h", same), ("june – august", "june - august"),
                           ("worked there 2019 - present", same), ("the plan is good - lets do it", "the plan is good, lets do it"), ("born in may - she was born in june", "born in may, she was born in june")]:
            self.assertEqual(prompts.humanize_post(text, "English"), want or text)
        self.assertIsNone(others.name("haver si vienes"))
        self.assertEqual(others.name("vaig haver de marxar"), "Catalan")
        self.assertEqual(prompts.typo_hints("N'Golo Kanté est là", "French"), [])
        for text, kept in [("va sur ca.fr pour voir.", ["ca.fr"]), ("mira en marca.es", ["marca.es"]), ("try example.ai, or bbc.co.uk", ["example.ai", "bbc.co.uk"]), ("vale.es verdad", []), ("ok.merci", []),
                           ("check bbc.co.uk/news/dont-miss-this", ["bbc.co.uk/news/dont-miss-this"]), ("open myapp.app/teh-guide?ref=rn now", ["myapp.app/teh-guide?ref=rn"]), ("lemonde.fr/ecole/a-venir", ["lemonde.fr/ecole/a-venir"])]:
            self.assertEqual(list(keep.mask(text)[1].values()), kept, text)

    def test_right_corrections_stay(self):
        """What the model corrects, and putting back what was typed would undo."""
        # Shorthand left alone because of the words before it isn't written out at Polished either.
        for lang, text, out, want in [("English", "she is an rn at the hospital", "She is an engineer at the hospital.", "She is an rn at the hospital."),
                                      ("French", "il reste du pq ?", "Il reste du pain ?", "Il reste du pq ?"), ("Spanish", "un disco de 2 tb", "Un disco de 2 litros.", "Un disco de 2 tb.")]:
            self.assertIn(typed.as_typed(text, out, lang, 3, 0), (want, out))
        self.assertEqual(typed.as_typed("she is an rn at the hospital", "She is a RN at the hospital.", "English", 2, 0), "She is an RN at the hospital.")
        for typed_, out in [("les gens qui habite ici", "Les gens qui habitent ici."), ("ceux qui pense ca", "Ceux qui pensent ça."), ("mes voisins qui fait du bruit", "Mes voisins qui font du bruit.")]:
            self.assertEqual(french.as_typed(typed_, out, 2, 0), out)
        for typed_ in ("la fille qui habite ici", "les amis de ma soeur qui habite ici"):  # one
            out = typed_.replace("habite", "habitent")
            self.assertEqual(french.as_typed(typed_, out, 2, 0), typed_)
        self.assertEqual(light.as_typed("je l'ai parlé hier", "Je lui ai parlé hier.", "French"), "Je l'ai parlé hier.")


if __name__ == "__main__":
    unittest.main()
