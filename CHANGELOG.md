# Changelog

What changed for people using Rinsewrite. The full list of pull requests is
on each [release](https://github.com/Bruno-Alumn/Rinsewrite/releases).

## Unreleased

- New in Settings: **Words**, a list of names and terms Rinsewrite never
  changes, apart from giving them the capitals you chose.
- Rinses are 1.3 to 1.7 times faster. Rinsewrite guesses the corrected text
  first, so the model checks many words at once instead of writing them one
  by one.
- Rinsing a whole field starts up to 0.15 seconds sooner in apps that say
  whether something is selected, and in those apps a slow copy no longer
  makes it rinse the whole field instead of your selection.
- You can rinse again right away, without waiting for your clipboard to be
  put back. Something you copy in that moment is no longer overwritten.
- Going back to a recent slider setting is instant, and the first rinse after
  freeing the model's memory takes about 0.2 seconds instead of 2.
- Links, email addresses, @names, #tags, file names and code stay exactly as
  you typed them. Before, the model could "fix" an address into one that
  doesn't exist. Messages with links are also rinsed faster.
- Humanize no longer removes sentences you wrote yourself, like "Let me know
  if you want to come" or "Want me to pick you up?". It removes them only
  from text that shows other signs of AI writing.
- Humanize keeps ranges ("9–5", "Mon–Fri") and words like "foster dog", and
  writes "an important step" instead of "a important step".
- Lists keep their bullets, numbers and indents, tables keep their tabs, and
  code blocks and "> " quotes are left alone.
- Emoji the model drops are put back where they were, and a result with a
  number you didn't type is tried again.
- If you switch apps while a rinse is running, nothing is pasted, instead of
  the text landing in the wrong app.
- The menu bar icon shows when a rinse is running and when one failed.
- If the engine gets stuck, Rinsewrite restarts it on its own.
- The engine no longer writes files into the app, which could break its code
  signature.
- Spelling suggestions are found faster, so messages with typos take less time.
- Works on AZERTY, Dvorak and other keyboard layouts. On AZERTY, rinsing a
  whole field could quit the app you were typing in.
- After a rinse with nothing to change, or one that failed, the field no
  longer stays selected, so the next key you type can't replace your text.
- Password fields are left alone, and quitting right after a rinse puts your
  clipboard back.
- Text in brackets at the end of a line ("at 6 (or 7)") is no longer dropped,
  and lines after a one-line code snippet are rinsed too.
- Humanize leaves names ("Jodie Foster") and price or time ranges ("$5–$10",
  "9am - 5pm") as they are.
- If installing the engine is interrupted, Rinsewrite offers Install Engine…
  again instead of getting stuck.
- An update that was found stays on offer when a later check fails.
- VoiceOver reads the menu sliders by step name, and says when Rinsewrite
  isn't ready.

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
