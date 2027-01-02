# Rinsewrite

A macOS menu bar app: press ⌥Space in any app and the text being typed is
replaced with a corrected version from LiquidAI's LFM3 1.7B, running locally
with MLX. Two sliders (Grammar, 5 steps; Humanize, 3 steps), English, Spanish
and French, never translates. Public repo: github.com/Bruno-Alumn/Rinsewrite.

## Layout

- `Sources/Rinsewrite`: the SwiftUI app (SwiftPM, macOS 13+). `AppState` runs a
  rinse, `TextReplacer` does ⌘C/⌘A/⌘V with the clipboard restored,
  `WebPicture` finds pictures in copied HTML,
  `EngineClient` talks JSON lines to the engine, `Updater` checks GitHub
  releases. UI in `UI/`. `CopyTests` runs `TextReplacer` on a clipboard of its
  own, with made-up keys and fields, so tests never touch the real ones; `RinseTests`
  does whole rinses that way, with a made-up engine.
- `engine/`: the Python engine on mlx-vlm. `engine.py` (decoding with cache
  rewind, prefix caches in memory and in `~/Library/Caches/Rinsewrite`, the
  meaning-drift guard and retries), `draft.py` (guesses the output so one pass
  checks many tokens), `prompts.py` (prompts, language detection, typo hints,
  drift checks), `others.py` (cuts a message in two languages where the language
  changes, and leaves Catalan, Portuguese and other languages alone; its word
  lists `others.tsv` and `rare_ca.txt`, `pt`, `it`, `de`, `nl` come from `build_others.py`), `keep.py` (links, emails, code, list markers, emoji, smileys,
  words in other alphabets and the user's own word list kept as typed; cuts long paragraphs), `accents.py` (puts Spanish and French
  accents in before the model reads the text), `mixups.py` (English words typed
  for others that sound the same), `shorthand.py` (writes "nbd" out for the
  model and puts it back after), `typed.py` (puts words back that
  the model turned into made-up or unrelated ones), `verbs.py` (Spanish verbs
  and pronouns keep the person and tense they were typed in), `french.py` (the
  same for French, and its small words, "son" or "ton", and feminine endings),
  `agree.py` (French verb mistakes that need no judgement: "tu peut", "on c'est
  trompé", "j'ai fais"), `minimal.py` (at Minimal, takes only the garbled words from the
  model's text and leaves the rest as typed; `unslip` moves misplaced spaces at every step;
  `by_hand` tells text a person typed from a chatbot's or a letter), `light.py` (at Light, puts
  back what the model changed that was neither misspelled, mixed up nor a wrong form), `main.py`
  (stdin/stdout loop). `tests/` are evals against the real model, except
  `test_rules.py`, which needs no model and runs in CI. A new engine
  file must be added to `ENGINE_FILES` in the Makefile; `make bundle` fails
  if one is missing.
- `finetune/`: LoRA training data and scripts. `packaging/`, `scripts/`:
  signing, notarization, DMG, engine setup, icon.

## Commands

- `make install`: build, sign, replace /Applications/Rinsewrite.app, open it.
- `make test`: Swift unit tests, the engine's rule tests and a launch check.
- To look over the windows: `dist/Rinsewrite.app/Contents/MacOS/Rinsewrite --snapshot <dir> --all`
  renders every page, the welcome window, the menu and their error states, light and
  dark, without capturing the screen (`make screenshots` does the README's four). The
  windows and the menu are on screen for a moment each. Clicks in it do nothing that lasts
  (`UserDefaults.app`), but may show in the pictures, so leave the mouse alone.
- `make eval`: typo, language, drift, keep, meaning, rare word, accent, mistake
  and message evals (needs the engine installed). Baselines: typo word accuracy 0.952, Spanish drift 1/75,
  English 0/20, French 0/10, language problems 0/330, keep 0/285 lost.
  Look at the keep eval's unchanged results too (`-v`, 19, 18 of them at Minimal): a broken
  check makes the engine leave text alone, which counts as nothing lost.
  Meaning: 225/228, 204/204 and, for Spanish verbs, 236/240 right. Rare
  words: 0 of 171 changed. Accents: 410 of 420 sentences right (1.1.2 had
  286); some of them were used to write the rules, so try new messages too.
  Messages (`messages.txt`, all 15 slider positions), Minimal to the letter:
  English 269/276, Spanish 262/270, French 252/261, two languages 198/210, odd
  inputs 141/144. Standard: 172/184, 165/180, 155/174, 121/140, 90/96. Nothing
  lost: 1329/1335, 1313/1320, 1229/1260, 996/1050, 629/630, and 825/825 in other
  languages. The rules were written with these, so they say little about new
  messages. `messages_unseen.txt` does (1.1.6 in brackets): Minimal 92/105 (92),
  99/105 (98), 97/105 (94), 72/90 (39), 45/45 (42). Standard: 52/70 (50), 49/70
  (46), 48/70 (47), 27/60 (8), 28/30 (26). Nothing lost: 525/525 (525), 522/525
  (523), 525/525 (525), 389/450 (248), 210/210 (196), other languages 225/225
  (40). Look only at its totals, never at `-v`; once it has been read, write
  new messages to replace it.
- `make engine`: Python venv with MLX in
  `~/Library/Application Support/Rinsewrite/venv`, plus the model. Only
  `mlx-vlm` is pinned, so a new install can get a newer MLX than this Mac has;
  before a release, run the evals on a fresh venv too (`make eval VENV=...`).
  With MLX 0.33.0 (2026-12-26) they came out the same but for near-ties: French
  Minimal 249/261, Spanish drift 0/75.
  Changing a pin in `engine/requirements.txt` makes the app ask everyone to
  run Install Engine… again.
- Engine experiments: run with
  `"$HOME/Library/Application Support/Rinsewrite/venv/bin/python"`, with
  `engine/` on `sys.path`, and `Engine().correct(text, grammar, humanize)`.
- Speed: MLX multiplies in blocks of 32 rows, so a pass over 7 tokens costs
  what one over 32 does (`COST` in `draft.py`). `RINSEWRITE_SPEC=0` writes one
  token at a time. Tokens that share a pass round differently, which flips
  near-ties: about 6% of outputs differ from one-at-a-time decoding, and
  Spanish drift moves by 1 or 2 with it. `mx.fast.rope` instead of mlx-vlm's
  rotary code was 4% faster but drifted 6/75, so it was left out.
- A retry (`_correct_one` with `last`) first tries its nudges on the rows of the
  attempt before it (`_again`), and doesn't run the model if no token changes.
  `bench_spec.py` checks that this gives the same text, but for near-ties (7 of
  169 retries). Besides the model a
  rinse takes 3 ms (slowest tenth: 8), as in 1.1.6; look at that too after
  adding rules, `others._elsewhere` had made it 8 (17).
- Memory: MLX may keep 64 MB of freed buffers. 256 MB took about 200 MB more and
  was no faster; 0 was slower.

## Rules

- Commit as `Bruno-Alumn <171815746+Bruno-Alumn@users.noreply.github.com>`.
  No AI co-author or attribution lines in commits, PRs or release notes:
  `scripts/check_no_ai_credit.sh <base> <head>` must pass.
- Engine changes that can alter output (prompts, few-shot examples, guard
  thresholds, biases, hints) need `make eval` before and after; ship only
  without regressions.
- LFM3 needs mlx-vlm (pinned in `engine/requirements.txt`); mlx-lm couldn't
  load it as of 2026-11. Recheck before switching.
- Builds are signed with "Developer ID Application: Bruno Cassina (22R95V8NA5)"
  and the designated requirement in `packaging/`, so the Accessibility grant
  survives rebuilds and updates. Keep that requirement unchanged.
- READMEs follow github.com/Bruno-Alumn/readme-guide (private).

## Releasing

Bump `CFBundleShortVersionString` and `CFBundleVersion` in
`Resources/Info.plist`, rename `## Unreleased` in `CHANGELOG.md` to
`## <version>` (it becomes the release notes), get that commit onto GitHub's
`main`, wait for its Test run to pass, then `make release` from a clean
checkout. It refuses anything else (`scripts/check_release.sh`), signs and
notarizes the app and the DMG with the `tuckaway-notary` profile, checks the
DMG the way the updater does and publishes it. The in-app updater needs the
`v<version>` tag and the `Rinsewrite-<version>.dmg` name. Details:
`docs/RELEASING.md`.

## Paused work

- LoRA fine-tune, paused by the user: `make train` (about 75 minutes, no
  resume), then `finetune/eval_valid.py` (prompt-only baseline F1 0.879, Minimal alone 0.939;
  Formal alone moves between 0.72 and 0.75 on near-ties) and `make eval`.
  Copy the adapter to `engine/adapter/` only if it beats the baseline on
  every check. `finetune/adapter` (gitignored) holds the step-100 checkpoint
  from the first run, with its log in `finetune/train-step100.log`;
  `make train` overwrites it.
- Known model limits: real-word errors that `mixups.py` has no certain context
  for ("form" for "from", "peor"/"pero"), French words swapped for others
  that fit ("figues" -> "figures", "grand-mère" -> "grand-père"),
  Spanish tense ("ayer yo voy"), and occasional extra small words the drift check ignores ("that
  is this good"). It misses dropped 3-letter words ("cal mom" -> "mom");
  counting those was tried and undid more fixes ("buy" -> "bought") than it
  saved.
- Shorthand the model already knows ("tbh", "brb") is better left out of
  `shorthand.py`: written out, "i dont think so tbh" gained "Honestly, I'm not
  sure". Compare both ways before adding one.
- `Engine._closer` asks again when a text of up to 9 words without a typo comes
  back with other words (`typed.reworded`), not only other forms of them. The
  evals hardly notice it, short everyday sentences do: of 960 with 2 to 4 words,
  77 change (1.1.6: 124). At Standard 6 of 100 messages ask the model once
  more than in 1.1.6, 4 of them here. Retries that first try the rows they have
  make up for it: counted in `COST`, which other work on the Mac can't change,
  the slowest tenth takes 234 (1.1.6: 245, without them 264). Asking again for every change undid grammar fixes
  ("they was late"), and with no limit on length it took 7% more model work.
  Grammar's small words count less, or "he no like coffee" and "i enjoy to swim"
  stay as typed: English may lose them and gain those people leave out, Spanish
  and French may only swap them ("tengo el dentista" is asked again). Irregular
  forms ("bring", "brought") are one word: `prompts.IRREGULAR_EN`.
- After changing `reworded`, `_related` or `as_typed`, run `test_mistakes.py`
  (learners' mistakes: Light 73/119, Standard 109/119; 1.1.6: 69 and 105) and
  compare new mistakes with the last release too. A rule that put "your dog are
  cute" back passed every other eval and three reviews, and at 401eb7c only 69
  of the 119 came out right at Standard while the eval's first 63 looked fine.
  `typed._linked` and `_linked_fr` say which small words a language needs ("voy
  playa" -> "Voy a la playa"), `typed.mistaken` which English nobody writes ("a
  so nice day"): neither counts as reworded. Before widening them, look at what
  the model changes in correct sentences: it adds "un", "de" and "la" there too.
- In a paragraph the model may pass over a whole sentence, about one in 60 of
  350 letters, and one of 1,600 letters in Spanish lost two thirds.
  `prompts.skipped` notices four words in a row gone (never a false alarm in
  4,965 eval outputs), and the paragraph is corrected in smaller parts.
- `french.as_typed` puts back what was typed right, so each rule in it can also
  undo a good correction. Its first version put back "vous avez finit" and "on a
  manger", and at Formal wrote "nous nous voit". After changing it, try typed
  mistakes and Polished and Formal too, not only correct sentences.
- Words in other alphabets are stand-ins (`` `a1` ``) in what the model reads. One must
  cover a whole word ("10月5日", "home网络"): inside a word the model loses it.
- Smileys at either end are left out of what the model reads (`keep.around_faces`). It
  reads those in between as typed, loses some (of 133 messages 40 at Standard, 80 at
  Formal), and `keep.restore_smileys` puts them back where that's clear (all but 5 and
  22, mostly "<3" it took for "less than"). That may only add or remove smileys:
  the marks beside them ("**", "$", "¿") are the correction's, or "it cost 20$ :(" ends
  as "It cost $20$ :(". Anything else in their place misleads the model: an emoji ("I'm
  so sad."), a stand-in ("we lost :( monday will be better" -> "We lost :( on Monday.
  It will be better."), and cutting the text there broke quotes and sentences that go
  on ("happy birthday :) to you"). None of the evals notice, two reviews did. It still
  writes about a few typed emoji ("😢🥲💔 my life rn"; 1.1.6 too).
- Paragraphs are cut at 1,000 letters (`LONG`): 60 with 1,050 to 1,900 letters came back
  with 154 wrong words, uncut with 181 (English alone: 41 and 29).
- `minimal.as_written` decides what counts as garbled. After changing it, give it
  correct sentences as both the typed text and the model's: of 80,000 from
  Tatoeba per language, plain and typed without accents, it changes 0 in
  English, about 5 in French and 7 in Spanish.
- At Light the model changes words that were right ("dieta" -> "día"), and `light.words` puts them back. Each
  limit in it has two sides, and `make eval` shows neither. Too strict, and typos stay: the first version lost
  one in twenty. `test_slips.py` (needs the model and Tatoeba's sentences) counts them on 250 sentences per
  language with one planted slip each. Too loose, and names and slang become other words: give it real
  messages and read every word that changes.
- Minimal and Light read what a person typed without Humanize (`minimal.by_hand`): with Casual's prompt the
  model reworded a third of it. From Standard on they can't: Natural also corrects more grammar (learners'
  mistakes 109 of 119, with Humanize Off 89), though it changes about twice as many right words. Undoing only
  its rewording there is the next thing to try.
- `accents.settle` (with `prompts.settle`, `agree.settle` and `verbs.settle`) corrects text
  without the model, so it may only hold what is certain. After changing it, run
  `engine/tests/test_clean.py` (no model) over macOS's own text, Lexique and
  Tatoeba's sentences: "sélecteur" and "nautisme" looked like missing
  apostrophes too, and rules for past tenses turned "ta soupe" into "t'a
  soupé". Everyday sentences find what macOS's text doesn't. A word typed with
  an accent is never given another. The lists come from `build_accents.py`. The
  French words that look like that are in `whole_fr.txt`, made by `build_whole_fr.py`.
- `prompts._misspelled_sound` corrects Spanish spelled by ear ("llege", "vezes", "recojer") only
  when one swap of letters gives a common word and no other: of 1,537,233 lower-case words in Tatoeba
  it changes 28, all typos. "ya apage" becomes "apagué" by the words right before it
  (`_I_DID`), where they start a clause ("espero q ya llege" is a wish) and if it's a verb in -ar
  ("ya hacé" was wrong). An accent that was typed stays ("apagé"). No eval has such words.
  Names and words without their accent look like that too ("Jiro", "Gimenez", "jiron"): so do foreign words
  ("Lazio", "zine", "gest"): try /usr/share/dict/propernames, `rare_it.txt` and the like after changing it.
  It only settles text and gives no typo hints: "llege" is in one of the prompt's examples, and its
  hint losing one word cost 1 to 3 points in several evals, English too. After changing
  `typo_hints`, compare `prompts.prefix` for all 15 modes with the last release's.
- "te page" becomes "pagué" only after "ya" or "yo" or before "ayer". A typo with two readings doesn't show
  in correct sentences: put it in place of the right words and count. "que te page" -> "pague" was wrong in
  264 of 1,117 ("lo que te page"), so it stays. Names in `_PEOPLE` get a capital before the
  model reads them and no typo hints, or "genny" ends as "gente" and "vi a gimena" as "Voy a gimena".
- More Spanish misspellings in `_MIXED_UP["es"]` ("tengo ambre", "aser") were tried for 1.3.2 and left out: three
  of five reviews found everyday text they broke that no eval or corpus has ("ay muchas gracias" -> "hay",
  "iva a parte" -> "iba a partir", "la game boy" -> "voy"). `_NOT_WORDS` has only those that are no word at all
  ("asique", "vateria", "hechar" in every form but "hecho" and "hecha"), whatever stands around them. Try such
  a word in capitals, at the start, as a name ("Anne Heche") and in "?q=" or "x.es" too; "gean" is "gran" mistyped. The rest is on `spanish-misspellings`.
- `test_plain.py` (needs the model and Tatoeba's sentences) types correct
  everyday sentences the way people do and lists what comes back different. It
  finds more than the evals do. Of 250 sentences (seed 2), it changes 7 in
  English, 10 in French and 10 in Spanish; of 300 no rule was written with (seed 11),
  21, 8 and 12 (1.1.6: 25, 21 and 20). After changing `others.py`, run
  `test_others.py` (no model, needs Tatoeba's sentences): of 2 or 3 words it knows
  77% in Catalan, 87 in Portuguese, 90 in Italian and 97 in German, and takes at most
  71 of 6,000 of ours for another language, those with an accent too many. After changing `mixups.py`, run
  `test_mixups.py` (no model): 600,000 correct sentences, 31 changed, nearly
  all typos in Tatoeba; 462,909 planted mistakes, 105,642 fixed, 50 wrong.
- None of the evals have "when i feel down", "monday - friday", "the way to long beach" or "she is an rn", which rules
  broke up to 1.3.7: 1.3.8 changed about 40 such sentences and not one eval result, and 3 of 670,000 Tatoeba sentences.
  Before adding a rule, write ten correct sentences with the same words in another sense (`test_right_as_typed` has these).
  Before narrowing one, list mistakes the old one corrected and compare both: the first 1.3.8 left "he doesnt fell sick" and
  "je pense quelle est vraiment gentille" as typed, and neither Tatoeba nor an eval noticed. `typed.as_typed` writes
  shorthand out with `shorthand.SURE`, so a guard on a short form must hold there too ("she is an right now" at Polished).
- Settings' sidebar: `columnVisibility` doesn't keep it from being dragged shut, `canCollapse` on the split view item does.
- `rare_*.txt` (made by `build_rare_words.py`) holds real words that aren't in
  `words_*.tsv`; they get no typo hints. Without them, 26 of 153 rare words in
  correct sentences from macOS were swapped for others, with them 3.
