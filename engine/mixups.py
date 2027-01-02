"""English words typed for others: "your the best", "the hole folder", "i dont no", "home form work".

The model reads many of these as they stand ("your the best" -> "Your is the best"). A row says
which word was meant and next to which words that's certain; the lists were picked from what two
million everyday sentences have next to one word and never next to the other."""
from __future__ import annotations

import re

_START = "^ , and but because cuz cause bc if when think thinks thought hope hoping know knew say says said so that lol wow omg yeah yes ok okay sure glad til until while since bet guess tho"
_ME = "me you him her them us it"
_THING = "a an some new one more these those any another tickets food groceries milk bread coffee beer wine clothes stuff something anything everything " + _ME
_WHAT = "what whats how who whos where when why if whether that which exactly"
_WILL = "to will wont cant can could couldnt should shouldnt would wouldnt might may must dont didnt doesnt never gonna gotta wanna ill youll theyll id lets please"
_TIME = "in at by on for with now today tonight tomorrow soon until til till and but if when before after"
_LONG = "time times day days week weekend month year night morning afternoon evening thing story family world point team class school house folder file book movie way life lot place building town city country project cake pizza bottle document company office group crew gang situation experience summer winter bunch song show season game trip reason truth sandwich burger meal dinner lunch breakfast chicken turkey plate menu pack kitchen apartment flat closet body face"

_ENDS = "$ but lol haha tho though about because if when now today tonight tomorrow again for to at with rn as so u you"
# typed, meant, words before ("" for any), words after ("" for any), and those after that.
# ^ starts a sentence, "," comes after other punctuation, $ ends a clause.
_ROWS = [
    ("your", "you're", "", "the so gonna gunna kidding joking overreacting an probably definitely able already still"),
    ("your", "you're", "", "mistaken wrong hungry", _ENDS + " about and here there by in it its im i he she we they the this that them not no or my dont just then please even since until already let lets go come grab eat bro man dude babe mate girl guys sorry sometimes always too"),
    ("your", "you're", "", "welcome", "$ to and but for"),
    ("your", "you're", "", "supposed allowed", "to"),
    ("your", "you're", _START, "not going trying doing getting making done gone lying scared interested always never too really in on at a my just all both like as sure "
                               "probably absolutely here there"),
    ("your", "you're", _START, "planning acting starting", "to a the on like it this that my our your all weird crazy strange funny so very too up out as off different suspicious sus childish stupid something school work college uni monday tuesday wednesday thursday friday saturday sunday " + _TIME),
    ("your", "you're", _START, "right late early awesome amazing crazy funny cute beautiful sweet busy free sick tired good fine ok okay back home ready lucky mad angry sorry pretty very coming leaving", _ENDS),
    ("you're", "your", "", "own favorite favourite"),
    ("youre", "your", "", "own favorite favourite"),
    ("you're", "your", "in of to on for with about at from by whats wheres hows whos love like lost forgot did check use", "life name help mom mum dad mother father car house room phone wife husband family dog brother sister friend friends hair work job face money hand hands heart birthday boyfriend girlfriend address number place advice opinion idea"),
    ("their", "there", "", "is are was were isnt arent wasnt werent"),
    ("their", "there", "is are was were isnt arent wasnt werent be been stay stayed go going went get got getting over stand sit live lived work right almost out up down hi hey hello", "$ a any anything anyone going " + _TIME),
    ("their", "they're", _START, "not going gonna gunna doing still trying supposed planning the always getting afraid saying at willing taking my here so never already on in a an all both just too done back"),
    ("their", "they're", _START, "really very good great nice cute amazing awesome beautiful funny crazy sick tired happy ready late out asleep coming leaving", _ENDS + " home over back"),
    ("their", "they're", "", "gonna gunna trying supposed"),
    ("there", "they're", _START, "gonna gunna planning afraid tired happy willing busy angry sick selling scared lonely exhausted jealous hungry moving getting coming trying supposed taking doing making"),
    ("there", "their", "", "own"),
    ("there", "their", "into change wash use lose lost sold sell clean call missed forgot love like hate met meet saw see visit visited for of to at with about", "house car kids parents mom mum dad names phones clothes jobs faces dog wedding"),
    ("there", "their", _START, "car house dog cat boss flight wedding"),
    ("they're", "their", "in of to for with about at from by love like lost", "house car kids parents mom mum dad names phones clothes jobs faces dog wedding own"),
    ("to", "too", "have has had got ate eat eating drank drink drinking spent spend spending paid cost costs take takes took thats worry worrying think thinking work works working worked love asking not way wayyy just", "much many"),
    ("to", "too", "talk talks talking", "much"),
    ("to", "too", "way im youre hes shes its theyre were am is are was were been feel feels looks look sounds seems a little bit got getting get", "busy tired expensive scared drunk weak lazy picky sleepy nervous tight heavy sweet spicy salty bad dark bright "
                  "stupid easy difficult risky crowded complicated boring cute funny hard big small early far loud hot cold old young short sick ugly dirty noisy"),
    ("to", "too", "not", "bad sure shabby far late long happy keen"),
    ("no", "know", "will wont cant can could couldnt should shouldnt would wouldnt might may must dont didnt doesnt never gonna gotta wanna ill youll theyll id lets already ever barely", "$ of about yet yall " + _WHAT + " " + _ME + " i he she we they the my your this until til"),
    ("no", "know", "to please", "of about yet yall " + _WHAT + " " + _ME + " i he she we they the my your this until til"),
    ("no", "know", "i you we they ya", _WHAT + " " + _ME + " i he she we they the my your this about"),
    ("no", "know", "me him them us lemme", _WHAT + " asap"),
    ("now", "know", "dont didnt doesnt wont wouldnt", "$ " + _WHAT + " anything anyone him her them me you yet the about"),
    ("know", "now", "right", "$ " + _TIME + " im i its"),
    ("by", "buy", _WILL, _THING),
    ("by", "buy", _WILL, "the my your his her"),
    ("hole", "whole", "the a my his her our their your", _LONG),
    ("who's", "whose", "", "turn fault idea phone house shoes keys birthday jacket coat car"),
    ("whos", "whose", "", "turn fault idea phone house shoes keys birthday jacket coat car"),
    ("then", "than", "more better older less younger taller faster rather smarter longer bigger stronger worse shorter larger smaller easier harder higher nicer cheaper cooler prettier hotter colder other earlier later",
             "me him us them mine yours usual ever expected anybody anyone everyone two three four five six ten fifteen twenty thirty forty fifty a an most last half"),
    ("then", "than", "rather older younger taller shorter bigger smaller stronger smarter richer prettier cheaper", "i he she we they you the that this my your"),
    ("its", "it's", "", "not been gonna gunna so an a the already probably raining snowing impossible ok okay just still your my our his her too"),
    ("its", "it's", "^", "going getting hard important like time cold hot late early fine funny weird sad crazy true nice good great", _ENDS + " that how out here af asf"),
    ("it's", "its", "", "own"),
    ("lets", "let's", "^ or so now and but ok okay yeah then", "go not get see hope talk take do find make eat wait play meet give be drink sit keep all leave stop buy stay put look discuss call forget walk start try hang grab order have watch just say move bring finish"),
    ("were", "we're", "^", "going gonna gunna having leaving coming at here almost getting moving so still running eating doing waiting headed ready thinking planning not very trying looking just "
                           "talking about expecting really taking hoping sorry working pretty now lucky glad making being already meeting always supposed never open done staying learning happy no giving "
                           "from playing too only proud quite good back living studying heading friends watching flying losing buying worried tired better afraid prepared off finally starting grateful an "
                           "concerned short counting selling sure wasting safe extremely probably up dying closing pleased stuck free closed interested spending definitely busy hungry fine ok okay late early "
                           "home excited bored engaged married pregnant broke full lost even also actually currently driving walking cooking ordering picking bringing putting using packing"),
    ("were", "where", "", "are is did does"),
    ("where", "were", "we they", "going not at in on so just all having supposed talking gonna trying"),
    ("here", "hear", "didnt couldnt cant barely", ""),
    ("here", "hear", "you", "about that"),
    ("here", "hear", "to", "about that from it"),
    ("hear", "here", "stay over right im youre is are was be been get got from come came out", "$ now yet all " + _TIME.replace(" about", "")),
    ("loose", "lose", _WILL, "weight my your his her our their the a everything anything money hope sleep control sight this that " + _ME),
    ("weather", "whether", "wonder wondering know knows sure care decide matter ask asked see tell", "or i he she we they you its hes shes theyre to"),
    ("past", "passed", "", "away out"),
    ("past", "passed", "i he she we they daughter son has have had", "my the his her their your"),
    ("peace", "piece", "a", "of"),
    ("brake", "break", "lunch coffee spring summer winter christmas short a", "$ from"),
    ("brake", "break", "", "up"),
    ("advise", "advice", "my your some any his her our the good bad best great legal for need", ""),
    ("advice", "advise", "i id would strongly", "you him her them against"),
    ("affect", "effect", "side", ""), ("affects", "effects", "side", ""),
    ("effect", "affect", "will wont doesnt does didnt can cant could would might", _ME.replace(" it", "") + " my your our the how"),
    ("new", "knew", "i he she we they you never already everyone everybody nobody", "that what how it she he you who him them everything something exactly this i we they"),
    ("knew", "new", "a the my your his her our their some brand", ""),
    ("meat", "meet", "to lets ill we can will gonna", "you him her me them up us at in tomorrow tonight"),
    ("where", "wear", "what to", "$"),
    ("sale", "sell", "to you they i we dont cant will", "it them my his her their your the me him everything"),
    ("sell", "sale", "for", "$"),
    ("quite", "quiet", "be keep stay very too so really pretty", "$ and please today tonight"),
    ("form", "from", "home far away back coming comes came come heard hear graduated text call message email letter apart down got get getting works working work is are was it me you them", "his her here there him me you us them my your their our this that home work school mom mum dad the a where all other another"),
    ("dose", "does", "^ how what when where why who it he she", "it he she that this the anyone anybody your my not"),
    ("dose", "does", "that this", "it the anyone anybody your my not"),  # not "took that dose this morning"
    ("of", "off", "turned get getting put went ran shoes pay pissed dozed switched switch broke kicked took fell", "$ the my your his her their our and at to in on"),
    ("off", "of", "one", "us them these those"),
    ("off", "of", "out lot kind all some front because end most couple tired rest piece cup side sense none full afraid", "us them time people money these it my your his her their our the this that"),
    ("though", "thought", "i he she we they never always just really", "that you it he she i we they about of the this was"),
    ("though", "through", "all", "the my"),
    ("though", "through", "going go went walked walking looked passed way halfway", "the my your his her this that"),
    ("threw", "through", "all", "the my"),
    ("threw", "through", "going go went walked walking looked passed way halfway been", "the my your his her this that it"),
    ("thing", "think", "i dont didnt doesnt really you we they cant would will", "i he she we they you its hes shes that the about so of it im theyre youre"),
    ("fell", "feel", "dont didnt doesnt can cant ill always you i", "like better that about free sorry good safe well bad"),
    ("fell", "feel", "dont didnt doesnt can cant ill", "sick"),  # "i fell sick"
    ("feel", "fell", "i he she we they", "asleep"),
    ("feel", "fell", "he she", "off down over"),
    ("feel", "fell", "i we they", "down", "the stairs"),
    ("feel", "fell", "i we they", "off over", "the my his her our their"),  # "when i feel down i"
    ("feel", "fell", "i we they", "over", "$ and on"),
    ("lead", "led", "has have had was", "to"),
    ("accept", "except", "everyone everybody anything everything nobody", "for me him her you the"),
    ("except", "accept", "cant didnt wont dont please wouldnt will to", "the my your his her it this that our"),
    ("sue", "use", "can to dont ill you i we", "it this that"),
    ("chance", "change", "to can cant wont never didnt lets dont", "his your my her it the anything everything into"),
    ("saw", "was", "it that there", "so very going just not good great fun"),
    ("went", "when", "^ remember me surprised home", "i he she we they you im its hes shes youre"),
    ("of", "if", "^ wonder", "i he she we they you id youre hes theres shes were theyre"),
    ("of", "if", "ask see know sure happy", "i he she we they id youre hes theres shes were theyre"),
    ("tried", "tired", "so too very im bit youre shes hes", "$ of after today and"),
    ("wit", "with", "", "you me him her us them my your the a"),
    ("one", "on", "going planning working sat based depends focus sitting", "the a his my her your monday tuesday wednesday thursday friday saturday sunday"),
    ("an", "and", "", "i you he she we they then the my his her its im"),
    ("breath", "breathe", "to cant couldnt", "$ in through"),
    ("breathe", "breath", "deep your my a", "$ of"),
    ("women", "woman", "a another every", "$ who is was in at with"),
]


def _table() -> dict[str, list[tuple]]:
    table: dict[str, list[tuple]] = {}
    for typed, meant, *around in _ROWS:
        before, after, later = (frozenset(words.split()) for words in (*around, "")[:3])
        table.setdefault(typed.replace("'", ""), []).append((typed, meant, before, after, later))
    return table


_TABLE = _table()
_SAME = {"u": "you", "ur": "your", "ya": "you", "r": "are", "n": "and", "nd": "and", "plz": "please", "pls": "please", "abt": "about"}
# Phrases a row would break: "by the way", "a peace of mind".
_NOT = re.compile(
    r"\b(?:no one|by the (?:way|time|end|looks|book|river|sea|window|door|pool|side)|by (?:my|your|his|her) (?:side|\w*self)|by any (?:chance|means)|by an?y? (?:lot|bit|mile|little|few|long)"
    r"|(?:looked|looking|spoken|talked|listened|lied|referred|used|belonged|responded|read|sung|written) (?:up |forward )?to by|overstay\w* your|peace of mind|your right to|[,;] your (?:home|back|sweet)|find out their|their (?:still|just|never|always|really) (?:is|was|are|were|has|seems|remains|might|can|(?:is|was)n['’]?t)|to slow (?:down|the)|never by|an i (?:at|in|and)|(?:the|a|some|my|your|his|her|our|their) (?:pay|switch|shoes) of(?= \w))\b", re.I)
# What's right about a word with these before and after it, and only about that word.
_RIGHT = {w: [(re.compile(rf"(?:{before})$", re.I), re.compile(after, re.I)) for before, after in rows] for w, rows in {
    "to": [(r"\b(?:the|my|your|his|her|our|their) way ", "")],  # "the way to hot springs"
    "your": [("", r"[ -]going(?:[ -]away (?:party|gift|present|card|drinks)|[ -]rate)\b")],
    "form": [(r"\b(?:lets?|helps?|makes?|made|can|could|will|would|does|did you|do you) (?:(?:it|me|you|them|us) )?", r" (?:an?|the|this|that|your|my|our|another)\b")],
    "new": [(r"\b(?:is|are|was|were|am) (?:i|he|she|we|they|you|u) ", "")],
    "feel": [("", r" over the moon\b| off (?:my|his|her|our|their|the) (?:game|best|charts)\b| down (?:the most|my (?:spine|back|neck|legs?|arms?))\b")],
    "off": [(r"\b(?:take|took|taking|cut|break|broke|chip|chipped|tear|tore|bite|bit|knock|knocked|snap|snapped|slice|sliced) (?:a|another|one) (?:piece|cup) ", "")],
    "sue": [("", r" (?:this|that) (?:\w+ )?(?:company|landlord|guy|man|woman|person|hospital|doctor|school|store|shop|place|dude|bank|airline|driver|lawyer|city|idiot|jerk)\b")],
}.items()}
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_ENDED, _OTHER = re.compile(r"\s*(?:$|[.,!?;:…)\n])"), re.compile(r"\s*[-–—,;:(\"“]+\s*$")


def settle(text: str) -> str:
    """text with the mix-ups corrected where the words around them leave no doubt."""
    if text.isupper():
        return text
    words = list(_WORD.finditer(text))
    plain = []
    for m in words:  # "IM" and "US" are no pronouns
        w = re.sub("['’]", "", m[0].lower())
        whole = not re.match(r"[-/\d@_]|\.\w", text[m.end() :]) and not re.search(r"[-/\d@_]$", text[: m.start()])  # not the "i" of "i386" or "I.D."
        plain.append(_SAME.get(w, w) if whole and not (m[0].isupper() and len(m[0]) > 1) else "")

    def before(i: int) -> str:
        gap = text[words[i - 1].end() if i else 0 : words[i].start()]
        if i and gap.isspace() and "\n" not in gap:
            return plain[i - 1]
        return "^" if not gap.strip() or re.search(r"[.!?…]\W*$|\n\s*$", gap) else "," if _OTHER.match(gap) else ""

    def after(i: int) -> str:
        gap = text[words[i].end() : words[i + 1].start() if i + 1 < len(words) else len(text)]
        if gap.isspace() and "\n" not in gap and i + 1 < len(words):
            return plain[i + 1]
        return "$" if _ENDED.match(gap) else ""

    fixed = []
    for i, m in enumerate(words):
        rows = _TABLE.get(re.sub("['’]", "", m[0].lower()))
        if not rows or not plain[i]:
            continue
        typed, last, then = m[0].lower().replace("’", "'"), before(i), after(i)
        if any(ahead.search(text[: m.start()]) and behind.match(text, m.end()) for ahead, behind in _RIGHT.get(typed, ())):
            continue
        for was, meant, ahead, behind, later in rows:
            if was != typed or not (last and then) or ahead and last not in ahead or behind and then not in behind:
                continue
            if later and then != "$" and after(i + 1) not in later:
                continue
            if _NOT.search(text[words[max(0, i - 3)].start() : words[min(len(words) - 1, i + 3)].end()]):
                break
            fixed.append((m, meant[0].upper() + meant[1:] if m[0][0].isupper() else meant))
            break
    for m, new in reversed(fixed):
        text = text[: m.start()] + new + text[m.end() :]
    return text
