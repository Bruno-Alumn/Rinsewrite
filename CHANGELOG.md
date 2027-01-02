# Changelog

What changed for people using Rinsewrite. The full list of pull requests is
on each [release](https://github.com/Bruno-Alumn/Rinsewrite/releases).

## 1.3.8

### Your clipboard, the engine and the windows

- In apps that don't say what's selected, something you copy right after
  pressing the shortcut stays on your clipboard. It was replaced with what was
  there before, and the app was then taken for a slow one.
- An engine that is stuck and doesn't stop when asked is stopped after two
  seconds, so the next rinse works. Before, every rinse failed until you quit
  Rinsewrite.
- An app that reports an impossible text selection can no longer make
  Rinsewrite crash.
- An update waits for a rinse that's under way before it restarts Rinsewrite.
  If the new version doesn't open by itself, Settings offers to quit instead of
  checking for updates again.
- The sidebar in Settings can't be dragged shut any more; there was no button
  to bring it back.
- Settings opens from the menu bar when its window is minimized, and clicking
  the Dock icon during setup goes back to the welcome window without opening
  Settings over it. Return presses the blue button there.
- Return no longer confirms resetting Accessibility access.
- VoiceOver reads out the result in Try It and the shortcut you recorded, and
  says the shortcut in words in the sidebar.

### Text that was already right

- With Humanize on, opening hours and dates keep their dash: "monday - friday",
  "9am - noon" and "lun - ven 9h - 18h" got a comma.
- English: "when i feel down", "i fell sick last week", "the way to long
  beach", "i know something came up", "your starting salary", "fix your wrong
  answers", "let it form a crust", "its so nice here", "i took that dose" and
  "can i sue that company" stay as they are.
- French: "les gens qui habitent ici" is no longer put back to "habite", and
  "plus d'expérience", "lancer les dés", "un meme drôle" and "quelle est
  vraiment la différence" stay. Light no longer writes "je ai parlé".
- Spanish: "haver si vienes" is corrected; it was taken for Catalan.
- Shorthand that means something else is left alone: an RN at a hospital,
  Nashville TN, "un ds de maths", "du pq" and "2 tb".
- Web addresses ending in .fr, .eu, .uk, .ai, .app, .xyz and .tv are kept as
  typed without a path after them too, and .es ones at the end of a sentence.

## 1.3.7

### Smart apostrophes, casing, and multilingual accuracy

- macOS smart apostrophes in English contractions (like couldn’t, wasn’t, and
  didn’t) and French names (like N’Golo Kanté and M’Bappé) are recognized
  without splitting them or suggesting opposite words.
- English corrections no longer alter everyday phrases such as "please no!",
  "from yes to no.", "just past my bedtime", "an I.D. card", "the pay of the
  workers", "went though it was raining", "the teacher sat.", or "Because
  something came up."
- Spanish and French corrections leave "el as perdido", "esta casa es grande"
  at Light, "la SA a décidé", "je heurte le mur", "on utilise Jest", "ca.fr",
  "ca-central-1", and "il est genre trop sympa" intact, fix "a beces" / "muchas
  beces" without inserting an extra "a", and fix "me amis" / "te chaussures"
  without garbling them.
- All-caps words in mixed-case messages (like PORFAVOR, DONT, CANT, ALOT,
  NOONE, and ENSERIO) keep their casing instead of turning into mixed or title
  case; Light and Minimal with Humanize handle unpunctuated formal text and
  casual sentences with double exclamation marks ("It is so good!!") more
  reliably.
- Mixed-language lines starting with a URL or email address keep their
  corrections, blockquotes containing tabs stay untouched across the whole
  line, and French messages whose model output has no words no longer trigger
  an error.

## 1.3.6

### Rinsing and HTML emails

- Rich emails and documents with commented-out HTML image tags (such as Outlook
  conditional comments) or hidden 1×1 tracking pixels using !important or
  uppercase units are no longer mistaken for pictures.
- Pressing the shortcut in a terminal or losing access while an earlier rinse
  is still waiting for the model cancels the pending wait cleanly instead of
  leaving the rinsing ring active.

### Welcome, Settings and Accessibility

- The Welcome window highlights only one primary action at a time, shows
  **Update Engine…** when Python packages need an update, and explains what
  that update does instead of mentioning a 1 GB download.
- Shortcut recording stops automatically if the window closes, minimizes, loses
  focus, or a menu opens, ignores held key repeats, and announces invalid keys
  to VoiceOver.
- Improved VoiceOver navigation across Settings, Welcome, and the menu bar:
  shortcuts and ⌘Z are read aloud in words, sliders expose a single control
  stop, the sidebar header isn't selectable, and **Engine log › Open** stays
  disabled until a log exists.

## 1.3.5

### Menu bar and Settings

- The menu bar menu stays open while sliders finish preparing the model, when
  idle memory unloading is due, or when a daily update check finishes in the
  background. Clicking a slider without moving it no longer wakes an unloaded
  model.
- After an engine crash, Rinsewrite immediately shows it is starting again, so
  pressing the shortcut queues your rinse instead of failing right away.
- **Settings › Memory** stops polling memory usage once the Settings window is
  closed or minimized, and Accessibility changes in System Settings show up as
  soon as you return to Rinsewrite.
- **Try It** works as soon as the model is installed, even before Accessibility
  access is granted, and rejects inputs over 6,000 characters right away.
- Recording a shortcut explains why plain or Shift-only keys aren't allowed,
  and registers the new shortcut cleanly once.

### Updates

- Installing an update now releases the shortcut and stops the old engine
  before launching the new copy, avoiding a brief "Another app uses ⌥Space"
  warning and doubled memory use.
- Update downloads report offline, timeout, and dropped-connection errors
  clearly, ignore duplicate clicks while installing, and fall back cleanly when
  unmounting a disk image.

## 1.3.4

### Light

- Light leaves the words you typed right as they are. Before, it also took
  names and everyday words for mistakes, or left small words out: "benedito
  watered the lawn every morinng" became "benefits watered the lawn every
  morning", and "precisamente lo twngo aqui" lost its "lo". Slang like "comin
  home" stays too.
- A capital at the start of a sentence stays. Before, "Me encanta este sitio"
  could become "me encanta este sitio".
- With Humanize on Natural or Casual, Minimal and Light only correct what a
  person typed. "This is so good!!" keeps its exclamation marks. Text that
  reads like a chatbot's or a formal letter is still reworded.

### Every step

- Numbers keep their dots and commas. Before, "10.000 pesos" could become
  "10,000 pesos".
- British spelling stays British: "organise", "travelled" and "mum" no longer
  become "organize", "traveled" and "mom".
- "no sabés" and "comprá pan", as people say it in Argentina, stay. Only Formal
  changes them.

### Spelling

- "what's the whether like" becomes "what's the weather like" from Light on.
- In Spanish, "aveces", "alomejor", "esque", "deacuerdo", "sinembargo",
  "almenos" and "talves" are corrected from Light on. Before, Standard could
  turn "aveces no me acuerdo" into "Aves no me acuerdo".
- "donde as dejado las llaves" becomes "donde has dejado las llaves". Before,
  the "as" was left out.

## 1.3.3

### Spanish

- "asique", "derepente", "savemos", "bamos", "vateria" and "hechar" ("me
  hechan", "hechado", "hechale") are corrected from Light on. Before, "se me
  acabo la vateria" could become "materia", and "me han hechado del trabajo" "me
  han hecho".
- "voy a jijon" becomes "Gijón" and the surname "Jijón". 1.3.2 could make it
  "jirón".
- "dile que te page ayer no pudo" stays as typed, as it can mean two things.

## 1.3.2

### Spanish

- "te page ayer" becomes "te pagué ayer", and "ya te page" "ya te pagué".
- "ya no me kree nada" is "ya no me cree nada" again. 1.3.1 made it "creé".
- Names like "gimena", "genny" and "jerardo" keep their spelling and get a
  capital. Before, they became "Jimena", "Jenny" and "Gerardo".

### Settings

- Update notes with numbered lists or dividing lines are shown one change per
  line.

## 1.3.1

### Spanish

- Words spelled by ear are corrected from Light on: "cuando llege a casa", "espero
  que me pagen", "vezes", "recojer", "jente". Before, many stayed as typed,
  and some became another word: "yo saqe la basura" ended as "yo sé la basura".

### Settings

- The notes of an update show whole changes, and a button shows the rest.
  Before, they stopped after eight lines, in the middle of a sentence.

## 1.3.0

### Press the shortcut while the model loads

- Press the shortcut while the model is still loading, and the rinse starts by
  itself if it's ready within 15 seconds. If you've typed, clicked or changed
  apps by then, nothing is rinsed. Before, it only beeped.
- The model is ready about 0.3 seconds sooner after Rinsewrite starts.

### Your clipboard

- Something you copy in the first second after pressing the shortcut stays on
  your clipboard when you rinse selected text. Before, the old clipboard
  replaced it. That can still happen when the whole field is rinsed in an app
  that doesn't tell Rinsewrite what's selected.
- A clipboard tool that trims what you copy no longer keeps a whole field from
  being rinsed, with "This app didn't copy in time".

### Clearer problems

- If the engine stops during a rinse, the menu says so for a few seconds, also
  while the engine starts again.
- If the engine stopped, the welcome window says why and has a Try Again button.
- If another app has taken your shortcut, the menu, Settings and the welcome
  window say so. Before, only the Shortcut page did.
- If macOS wants your approval before it opens Rinsewrite at login, or refuses
  the change, Settings says so and has a button for System Settings. Before,
  the switch only flipped back.

### Menu and Settings

- In the menu, the sliders line up with everything else and are longer, and
  the shortcut is at the right, where Mac menus show it.
- Settings says what each Humanize step does, not only the Grammar steps, and
  the two sliders line up.
- Try It shows that it's working, and no longer shows a problem as if it were
  the corrected text. A result goes away when you change the text or a slider.
- Try It says so while the language model is still loading. Before, its button
  was off without a reason.
- The Memory page has the button that frees memory beside the amount in use.
- Shortcuts with ⇧ show the key itself, ⌃⇧1 and not ⌃⇧!. Keys like Home, Page
  Up and F13 no longer show as an empty box.
- The daily update check no longer hides an update you were offered while it
  runs, which could also close the menu.

## 1.2.0

Messages in two languages, and other languages left alone

- "que tal el weekend? we went to la playa" keeps both its languages. Each
  part is corrected in its own, and borrowed words like "weekend", "teacher"
  or "deploy" stay.
- Typos in the odd word of another language are fixed too: "tomorow" in
  Spanish, "luanch" in French.
- Catalan, Portuguese, Italian, German and other languages come back exactly
  as you typed them, and the menu says why. Before, they were often turned
  into bad English or Spanish. Two or three words are still sometimes too few
  to tell, above all in Catalan, though accents now help.
- Words in another alphabet stay where you typed them, also next to a number:
  "他 said hi" could lose its first word, and "10月5日" its date.

More typos fixed, less of the rest touched

- Minimal repairs more garbled words, "resheduel" and "telfono" among them,
  and still leaves your lowercase, commas, accents and apostrophes alone.
- A space typed a letter early or late is put right, or put in: "ante sdel"
  is "antes del", "porquenos" is "porque nos".
- Light and Standard keep u, ur, tmrw, finde, pal and other shorthand as you
  typed it, as they were meant to.
- No more made-up openings: "on mange quoi ce soir" could gain an
  "Aujourd'hui, je", and "en la ofi" turn into "en la de la".
- "ya plus de lait", "comme dab", "ya estas listo", "a que ora", "estoy
  harta", "dinner sat" and "who's coat" are read as what they mean.
- Short messages keep their words: "nos apasiona" could turn into "no me
  apasiona", "mas tarde" into "máscara tarde", "a que hora cenas" into "a qué
  hora cen".
- Names in small letters stay names: "temu" could turn into "time", "eoin" into
  "even".
- "oat milk" no longer turns into "out milk", nor "me tiene harta" into "me lo
  tiene harta".
- "he comido mucho" and "has llegado tarde" keep their "he" and "has".
- A number you typed no longer goes missing, and at Casual neither does a word
  that matters.
- Emoji stay the ones you typed, and nearly all smileys do too: "ok <3" could
  come back as "OK, thank you!", "we lost :( monday" without the :(, and 🆗 as
  👋.
- A long key or code in the text no longer takes up to a minute, and comes back
  as it was.
- An amount keeps its currency: at Formal, ฿100 could turn into "100 rubles".
- Messages in capitals are corrected as well as others, and "USA" stays "USA".
  A line in capitals above others keeps its capitals.

Copying and pasting

- In an app that is slow or busy, your old clipboard could land in the text
  instead of the rinsed version. Rinsewrite now waits until the app has taken
  the text, up to five seconds, and doesn't start another rinse there before
  that.
- An app that always answers late, or a remote desktop, could get the word you
  had selected pasted over the whole message. And what it copies after
  Rinsewrite has given up no longer replaces your clipboard, or leaves the
  whole message selected for the next key you type.
- Nothing is pasted if you clicked somewhere else or sent the message during
  the rinse, in apps that say where the cursor is. If the next key you typed
  replaced the whole message, it comes back.
- Text with a picture in it isn't rinsed, since the picture would be lost. That
  goes for web pages and mail too, where emoji and checkboxes that are pictures
  don't count.
- If you switch apps while Rinsewrite is copying, it no longer selects
  everything in the other one.
- An empty line above or below your text no longer makes Rinsewrite give up.
- The terminal inside a code editor is left alone, and in the Finder and code
  editors Rinsewrite no longer selects everything when nothing is selected.
- VS Code and its relatives copy the whole line when nothing is selected.
  Rinsewrite now asks you to select the text instead of pasting over it. In
  other code editors, where a selected line looks the same, select a part of
  it or several.
- If another app owns the shortcut, Settings says so, and Rinsewrite takes it
  as soon as it's free.

Long texts sooner

- A long paragraph is corrected a few sentences at a time. One with a mistake
  that Rinsewrite had to look at twice could take half a minute.

Less memory

- Rinsewrite takes about 0.2 GB less while the model is loaded.

Clearer problems

- The menu now also says what went wrong while the model is unloaded, and
  Try Again keeps the log.
- If the model is missing, the menu offers Install Engine… instead of
  downloading 1 GB without saying so.

## 1.1.6

Minimal keeps your message as you wrote it

- At the Minimal step only garbled words change now. Your lowercase, commas,
  grammar, missing accents and apostrophes stay exactly as typed: "dont forget
  teh keys" becomes "dont forget the keys".
- Before, Minimal also corrected grammar and sometimes changed what you meant:
  "cuando lo metio" could become "cuando lo metí", and "vous avez manger ?"
  "Ouvez-vous manger ?".
- Messages with a lot of typing slips get fixed instead of left alone:
  "sotp tpying so fsat" becomes "stop typing so fast".
- With Humanize on, text that sounds like AI is still rewritten.
- If you liked Minimal adding accents and apostrophes, use Light.

## 1.1.5

French that was right stays right

- Small words no longer go missing: "je lui dirai demain" could come back as
  "Je dirai demain", and "je vais te le répéter" as "Je vais te répéter".
- Verbs keep the person and tense you typed: "tu avais faim" could become
  "Tu as faim", and at Polished "penses-tu" could become "pensez-vous".
- "son mari" no longer turns into "ton mari", nor "je suis prête" into "je
  suis prêt".
- Of 250 everyday French sentences typed without accents, 13 now come back
  with other words. In 1.1.4 it was 39.

French mistakes that sound right are fixed

- "tu peut", "on vas", "il fais", "je voulait" and "tu pense" are corrected at
  every Grammar step but Minimal.
- "on c'est trompé", "il ce lève", "j'ai fais", "elle a prit", "il mon dit"
  and "j'aurai du t'écouter" are read as what they mean: "on s'est trompé",
  "il se lève", "j'ai fait", "elle a pris", "ils m'ont dit" and "j'aurais dû
  t'écouter".

Your language is recognized more often

- Short French messages without accents or apostrophes were sometimes taken
  for English and translated: "jadmire ta perseverance" came back as "I admire
  your perseverance". Of 15,000 short French sentences typed without accents,
  28 are now misread or left undecided; it was 127. Spanish went from 54 to 35.

## 1.1.4

Wrong words that sound right

- English words typed for others that sound the same are corrected before
  anything else: "your the best" could come back as "Your is the best", and
  "the hole folder", "to much work", "need to by" and "wants to no" stayed as
  they were. Your and you're, their and there, to and too, know and no, buy and by,
  whole and hole, were and we're, and 40 more.
- Contractions without an apostrophe keep their meaning. "were very
  concerned" could come back as "They were very concerned", and "id like
  three tickets" as "I like three tickets".

Shorthand is understood

- About 130 abbreviations in English, Spanish and French are read as what they
  mean. Before, "dw about it" became "I talked about it", "nbd" became "Nba"
  and "mtn" (maintenant) became "Téléphone".
- Light and Standard keep them as you typed them; Polished and Formal write
  them out: "mñn te aviso" becomes "Mañana te aviso".

Better French and Spanish

- What you ask someone to do in French stays that: "envoie ton adresse"
  turned into "Envie-toi ton adresse", "dis moi quand tu pars" into "À moi
  quand tu pars", and "regarde ca" into "regardez ça".
- "on ira à la mer" no longer becomes "je vais aller à la mer", and "tes
  parti", "tu ma manque", "jten prie" and "jvais" are understood.
- "mis papas", "mi mama" and "mi bebe" get their accents, and "mi papa
  arreglo la lavadora" becomes "mi papá arregló la lavadora".
- "no le gusto a Tom" no longer becomes "gustó", and "te extrañe" stays in
  the past ("te extrañé").
- Times stay as typed: "pushed to 3" could gain a "PM".

## 1.1.3

Better French and Spanish

- Accents you leave out go back in before anything else is corrected, from a
  list of 36,000 words. Before, a word without its accent could turn into a
  different one: "un colis abime" (abîmé) became "un colis aime".
- French past tenses are understood without accents or apostrophes: "le chien
  a mange mes chaussons" stays in the past, and "mon patron ma refuse mes
  conges" becomes "mon patron m'a refusé mes congés".
- Spanish past tenses too: "me quede dormido" becomes "me quedé dormido", and
  "la reunion se alargo" no longer turns into "se alarga".
- "me", "te", "nos", "os" and "le" stay who you typed: "me prestas el tuyo"
  could come back as "te prestas el tuyo".
- French keeps who did it, and when: "on a trouve un appart" no longer turns
  into "on trouve".
- "no se donde", "ya no se" and "de mas" get the accents they need.

Your words stay

- A word Rinsewrite doesn't know no longer becomes a made-up or unrelated
  one: "perceuse" came back as "percerce", "suegros" as "tíos de tu familia".
- Shorthand like "dsl", "pk", "xq", "omw" and "lmk" is read as what it means,
  and written out at Polished and Formal.

## 1.1.2

Less common words stay

- Rinsewrite took many correct but less common words for typos: "unblock"
  could come back as "unlock", "untrusted" as "entrusted", "dévaluer" as
  "évaluer". It now knows 230,000 more words in English, Spanish and French.

Better Spanish

- Verbs keep the person and tense you typed. "el video que te mande" no
  longer becomes "que te manda", and "tu crees" stays "tú crees". This was
  the most common way Rinsewrite changed what a Spanish message said.
- Verbs that don't fit are fixed more often: "ellos no quiere" becomes
  "ellos no quieren", "mi hermana y yo va" becomes "mi hermana y yo vamos".
- "me a pasado", "se me olvido", "no hiba", "ojala valla" and "enserio" are
  understood.
- A dropped "me" or "le" goes back in ("me dejas en la esquina").

## 1.1.1

Better corrections

- A "not" no longer gets lost: "jai pas compris" could come back as "J'ai
  compris". When a result says the opposite of what you typed, Rinsewrite
  tries again, and leaves your text alone if that doesn't help.
- "could of told me" no longer turns into "could have told you".
- French typed without apostrophes is understood: "tu mas pas repondu",
  "tu peu macheter du pain", "je tapelle".
- Short French messages no longer come back half in Spanish.
- Spanish the way people text it ("te keremos mucho"), and words that sound
  alike ("haber si nos vemos", "se me callo el celular").
- Abbreviations like "tysm", "hbu" and "nvm" aren't taken for typos.
- More short typos are fixed ("wor" becomes "work").

Also

- When the engine doesn't finish loading, the menu says so and offers
  Try Again, instead of showing "Loading…" for good.
- Rinsing is off in Warp, Tabby, Rio and Otty, as in other terminals.

## 1.1.0

New

- **Words** in Settings: names and terms Rinsewrite leaves as you write them,
  apart from giving them the capitals you chose.
- Installing the engine no longer needs Python or anything else on your Mac
  first; Install Engine… gets what it needs.
- **Try Again** in the menu when the engine has stopped, and **Reinstall
  Engine…** in Settings.

Faster

- Rinses are 1.3 to 1.7 times faster: Rinsewrite guesses the corrected text
  first, so the model checks many words at once.
- Going back to a recent slider setting is instant, and the first rinse after
  freeing the model's memory takes about 0.2 seconds instead of 2.
- You can rinse again right away, without waiting for your clipboard.

Better corrections

- Typos with a letter or an accent missing find the right word more often
  ("invoce" becomes "invoice", not "invite").
- Links, email addresses, @names, #tags, file names and code stay exactly as
  you typed them. So do list bullets, indents, tables, code blocks, "> "
  quotes, emoji and text in brackets at the end of a line.
- Rinsewrite keeps who a message is for: "me avisas" no longer turns into
  "te aviso".
- Humanize leaves your own sentences ("Let me know if you want to come"),
  names ("Jodie Foster") and ranges ("$5–$10", "9am - 5pm") alone.

Safer

- Works on AZERTY, Dvorak and other keyboard layouts. On AZERTY, rinsing a
  whole field could quit the app you were typing in.
- When there's nothing to change, the field no longer stays selected, so the
  next key you type can't replace your text. The cursor goes back to where it
  was in apps that allow it.
- In apps that are slow to copy, a rinse no longer replaces the whole field
  with your selection, and nothing is pasted if you switch apps meanwhile.
- Your clipboard comes back complete, also when you quit during a rinse, and
  something you copy during a long rinse stays.
- Password fields are left alone, and so are terminals, where pasting can run
  a command.

Also

- The menu bar icon shows when a rinse is running and when one failed, and
  the menu says why.
- A stuck engine restarts on its own, and an interrupted install can be
  continued.
- An update that was found stays on offer when a later check fails.
- VoiceOver reads the menu sliders by step name.

## 1.0.1

- Fixes long misspellings: a long word one letter off ("indistiguishable"),
  a word with the vowels wrong ("compatance" becomes "competence"), and a
  space typed a letter early ("tha tis" becomes "that is").
- Text that came back unchanged because the model left a word out is now
  rinsed: Rinsewrite asks again and puts the missing word back.
- A number never gains a unit you didn't type ("100h" stays "100h").

## 1.0.0

- First version. Press ⌥Space in any app to rinse the text you're typing:
  the selection, or the whole field when nothing is selected.
- Two sliders: Grammar, from leaving small natural mistakes to fully formal
  writing, and Humanize, which removes AI-writing tells.
- English, Spanish and French. Rinsewrite keeps the language you write in
  and never translates.
- Catches fast-typing slips ("danm i reely wany know" becomes "Damn, I
  really want to know.") with spelling suggestions checked against the
  sentence.
- Runs LiquidAI's LFM3 1.7B on your Mac with MLX. A typical message takes
  about 0.1 to 0.5 seconds, and nothing you type leaves your Mac.
- Free Memory When Idle unloads the model after a while you choose.
- Install Engine… in the menu sets up the language engine (Python with MLX
  and the model, about 1 GB) the first time, in a Terminal window.
- Checks GitHub for new releases once a day and installs them in place,
  keeping your Accessibility permission. Turn it off in Settings › General.
