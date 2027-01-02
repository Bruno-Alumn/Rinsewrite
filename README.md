<div align="center">

<img src="docs/logo.png" width="128" height="128" alt="Rinsewrite app icon">

# Rinsewrite

**Messy typing in, clean text out.**

A native menu bar app that fixes the text you're typing, in any app, with one shortcut and a language model that runs on your Mac.

<a href="https://github.com/Bruno-Alumn/Rinsewrite/releases/latest"><img src="https://img.shields.io/badge/Download_for_macOS-001BC4?style=for-the-badge&logo=apple&logoColor=white" alt="Download Rinsewrite for macOS" height="36"></a>

<a href="https://github.com/Bruno-Alumn/Rinsewrite/releases/latest"><img src="https://img.shields.io/github/v/release/Bruno-Alumn/Rinsewrite?style=flat-square&color=001BC4&label=release" alt="Latest release"></a>
<img src="https://img.shields.io/badge/macOS-13%2B-1f2937?style=flat-square&logo=apple&logoColor=white" alt="macOS 13 or later">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2774c8?style=flat-square" alt="MIT license"></a>
<a href="https://github.com/Bruno-Alumn/Rinsewrite/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/Bruno-Alumn/Rinsewrite/test.yml?style=flat-square&label=tests" alt="Tests"></a>

[Features](#features) · [Install](#install) · [Using Rinsewrite](#using-rinsewrite) · [Troubleshooting](#troubleshooting) · [Privacy](#privacy) · [Contribute](#contribute)

</div>

---

Rinsewrite sits in your menu bar. Type a message the way you actually type,
press <kbd>⌥</kbd><kbd>Space</kbd>, and the text in front of you is replaced
with a corrected version in about a quarter of a second. Two sliders decide
how far it goes, from leaving your casual style alone to fully formal
writing, and nothing you type ever leaves your Mac.

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/rinse-dark.png">
    <img src="docs/screenshots/rinse-light.png" width="520" alt="Rinsewrite's settings: the Grammar slider on Standard, the Humanize slider on Natural, the option to rinse the whole field when nothing is selected, and a field to try it">
  </picture>
</div>

## Features

**One shortcut, any app**

- <kbd>⌥</kbd><kbd>Space</kbd> rinses the selection, or the whole text field
  when nothing is selected. Change the keys in Settings.
- Works wherever you type: WhatsApp, Slack, Mail, Notes, browsers.
- Your clipboard is put back afterwards, and <kbd>⌘</kbd><kbd>Z</kbd> in
  the app undoes a rinse.

**As much or as little as you want**

- **Grammar** in five steps: Minimal leaves small, natural mistakes; Formal
  gives complete, correct sentences.
- **Humanize** in three steps removes AI-writing tells (em dashes,
  buzzwords, "Great question!") without changing what you said.
- English, Spanish and French, also mixed in one message. Rinsewrite keeps
  your language and never translates; text in any other language stays as you
  typed it.
- Links, email addresses, @names, code, lists and emoji stay as you typed
  them, and so do the names and terms you add in **Settings › Words**.
- Built for fast typing: "danm i reely wany know" becomes "Damn, I really
  want to know."

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/words-dark.png">
    <img src="docs/screenshots/words-light.png" width="520" alt="Rinsewrite's Words settings: a field to add a name or term, and a list of five words that are kept as written">
  </picture>
</div>

**On your Mac only**

- Runs LiquidAI's LFM3 1.7B with Apple's MLX. No account, no cloud, no API key.
- About 0.1 to 0.4 seconds for a typical message, about 1.4 GB of memory
  while loaded, and an option to free it when you're not using it.

## Install

1. Download `Rinsewrite-<version>.dmg` from the
   [latest release](https://github.com/Bruno-Alumn/Rinsewrite/releases/latest).
2. Open it and drag **Rinsewrite** into **Applications**.
3. Launch it, grant the [Accessibility permission](#permissions) it asks
   for, and choose **Install Engine…** in the menu. It sets up its own
   Python with MLX and downloads the model, about 1 GB, once, in a Terminal
   window. You don't need to install anything else first.

Rinsewrite runs on Apple silicon Macs with macOS 13 or later and updates
itself from new releases.

Releases are signed with a Developer ID and notarized by Apple, and your
permissions carry over from one version to the next.

## Using Rinsewrite

1. Click into any text field and type.
2. Press <kbd>⌥</kbd><kbd>Space</kbd>. The text is rinsed in place.
3. Open the menu bar menu to change how much it fixes.

| Action | What it does |
|:--|:--|
| <kbd>⌥</kbd><kbd>Space</kbd> | Rinse the selection, or the whole field (change it in Settings › Shortcut) |
| Click the menu bar icon | Status, the Grammar and Humanize sliders, rinse the whole field |
| <kbd>⌘</kbd><kbd>,</kbd> in the menu | Open Settings |
| <kbd>⌘</kbd><kbd>Z</kbd> in the app | Undo a rinse |

The first line of the menu always says what Rinsewrite is doing: ready,
loading the model, or what it needs from you. The menu bar icon turns into a
ring during a rinse, and shows a "!" for a few seconds if one didn't work.

<details>
<summary><strong>The sliders, step by step</strong></summary>
<br>

| Grammar | What it does |
|:--|:--|
| **Minimal** | Fixes only garbled words. Keeps lowercase, missing apostrophes and slang. |
| **Light** | Fixes spelling, apostrophes, accents and wrong words (their, they're). |
| **Standard** | Fixes grammar, punctuation and capitals. Keeps slang like u and lol. |
| **Polished** | Also writes out abbreviations and smooths awkward phrasing. |
| **Formal** | Complete, correct sentences without slang. |

| Humanize | What it does |
|:--|:--|
| **Off** | Keeps your wording and sentence structure. |
| **Natural** | Removes AI-writing tells in your own voice. |
| **Casual** | Plain, short and conversational, the way a person texts. |

Text that already sounds human stays as it is at every Humanize step.

</details>

## Troubleshooting

<details>
<summary><strong>Nothing happens when I press the shortcut</strong></summary>

Open the menu bar menu. Its first line says if Accessibility access is
missing or the model is still loading, which can take a minute after a
restart. If that takes longer than 15 seconds, or you type or click
meanwhile, press the shortcut again once it says Ready. If Rinsewrite is switched on in
System Settings › Privacy & Security › Accessibility but the menu still asks
for access, open Settings and click **Reset…**, then allow it again.

If Settings › Shortcut says another app uses the keys, choose different ones.
While Rinsewrite runs, some other apps with the same shortcut stop getting it.

Rinsing doesn't work in Terminal, iTerm2 and other terminals, or in the one
inside a code editor: they have no text field to replace, and pasting there
can run a command. In the Finder, in code editors and in Obsidian, select the
text first.

If the menu asks you to allow Rinsewrite under **Paste from Other Apps**,
that is in System Settings › Privacy & Security. Rinsewrite needs it to read
the text it copies.
</details>

<details>
<summary><strong>Bold, links or pictures are gone after a rinse</strong></summary>

Rinsewrite pastes plain text, so formatting inside the text you rinse is
lost; <kbd>⌘</kbd><kbd>Z</kbd> brings it back. Text with a picture in it
isn't rinsed. Select only the sentence you want corrected.
</details>

<details>
<summary><strong>"Engine not installed" or "Engine needs an update"</strong></summary>

Choose **Install Engine…** in the menu (or run `make engine` in a clone of
the repository). It sets up Python with MLX in
`~/Library/Application Support/Rinsewrite` and downloads the model, or
updates what's there. If it stops with an error, the Terminal window says
why; choose it again to continue where it stopped.
</details>

<details>
<summary><strong>"The engine stopped"</strong></summary>

Choose **Try Again** in the menu. If it keeps stopping, open Settings and
click **Reinstall Engine…**: it sets up the Python packages again and keeps
the model.
</details>

<details>
<summary><strong>The result changed what I meant</strong></summary>

Move **Grammar** or **Humanize** one step to the left, and undo with
<kbd>⌘</kbd><kbd>Z</kbd>. Rinsewrite checks every result for invented
words, a changed language and a swapped speaker, and retries or leaves your
text alone when it finds one, but a 1.7B model still gets some sentences
wrong.
</details>

<details>
<summary><strong>Something else</strong></summary>

**Settings › General › Report a Problem…** opens a new issue with your
Rinsewrite and macOS versions filled in. **Engine log** is on the same page.
</details>

## Privacy

Rinsewrite has no accounts, analytics or telemetry, and it never sends what
you type anywhere. The text you rinse goes from the app to the engine
process on your Mac and back; neither keeps it. The engine saves its own
instructions for the model, already processed, in `~/Library/Caches/Rinsewrite`
so it starts faster; nothing you type is in there. Your **Words** list is
stored with the app's settings.

Its only network requests are installing the engine (uv and Python from
GitHub, Python packages from PyPI and the model from Hugging Face) and
checking GitHub for a new release once a day, which you can turn off in
Settings › General.

### Permissions

| Permission | Why it's needed |
|:--|:--|
| **Accessibility** | Lets Rinsewrite see whether text is selected and press ⌘C and ⌘V for you, to copy your text and paste the rinsed version back. |

## Contribute

- **Found something broken?** Use **Settings › General › Report a Problem…**,
  or [open an issue](https://github.com/Bruno-Alumn/Rinsewrite/issues/new).
- **Want to help?** Fork the repository and open a pull request against
  `main`. Run `make test` first, and `make eval` if you changed the engine.

Much of Rinsewrite was built with AI coding agents, then compiled, tested and
exercised on real hardware before merging. AI-assisted contributions are
welcome on the same terms as any other: say what you changed and be honest
about what you tested.

<details>
<summary><strong>Build from source</strong></summary>
<br>

You need the Xcode command line tools.

```sh
git clone https://github.com/Bruno-Alumn/Rinsewrite.git
cd Rinsewrite
make engine    # once: Python with MLX, and the model
make install   # build, copy to /Applications and open
```

```sh
make test         # unit tests and a launch check
make eval         # typo, language, meaning, links-kept and everyday-message checks against the real model
make train        # fine-tune the LoRA adapter (about 75 minutes on an M1 Max)
make icon         # rebuild the app icon from packaging/icon-source.png
make screenshots  # render the settings window for this README
make dmg          # dist/Rinsewrite-<version>.dmg
```

How releases are signed and notarized: [docs/RELEASING.md](docs/RELEASING.md).

</details>

<details>
<summary><strong>Architecture</strong></summary>
<br>

- The app (`Sources/Rinsewrite`) is SwiftUI. `AppState` holds the settings
  and runs a rinse: `TextReplacer` asks the app in front whether something
  is selected and presses ⌘C (after ⌘A when nothing is), `EngineClient`
  sends the text to the engine, and the result is pasted back with your
  clipboard restored.
- The engine (`engine/`) is a Python process on MLX that keeps the model
  loaded and talks JSON lines over stdin and stdout.
- Each of the 15 slider combinations has its own prompt. The current and
  previous ones stay pre-filled, and the last four are kept on disk, so a
  rinse only processes your text.
- The engine guesses the corrected text (`engine/draft.py`) and has the model
  check up to 32 tokens per pass, in the same pass that reads your message
  where possible. LFM3's convolution and sliding-window caches are rewound by
  hand where a guess is wrong, so apart from rounding the output matches
  writing one token at a time.
- Links, email addresses, @names, code and your own words are swapped for short stand-ins
  the model copies reliably, and put back afterwards (`engine/keep.py`). A
  line that would lose one is left as you typed it.
- A message in two languages is cut where the language changes, and each part
  is corrected in its own. Text in a language Rinsewrite doesn't correct is
  recognized by its common words and returned untouched (`engine/others.py`).
- Before the model sees your text, Spanish and French accents go back in
  where only one word fits (`engine/accents.py`), English words typed for
  others that sound the same are corrected (`engine/mixups.py`), as are French
  verbs like "tu peut" (`engine/agree.py`), shorthand is written out
  (`engine/shorthand.py`), and rare words get spelling suggestions from a
  50,000-word list per language. Afterwards, words the model swapped for
  made-up or unrelated ones are put back (`engine/typed.py`), French verbs and
  small words that were right too (`engine/french.py`), and a check catches
  invented words and numbers, a swapped speaker and a changed language, and
  retries. At Minimal, only the garbled words are taken from the model's text;
  everything else stays as you typed it (`engine/minimal.py`). Light also takes
  misspelled and mixed-up words from it (`engine/light.py`).

</details>

<details>
<summary><strong>Performance</strong></summary>
<br>

Measured on an M1 Max:

| Metric | Value |
|---|---|
| Typical message | about 0.1 to 0.4 s |
| 600-character message | about 0.7 to 1 s |
| Memory, model loaded | about 1.4 GB |
| Memory, model freed | about 0.3 GB |
| App, without the engine | about 80 MB, 5.9 MB on disk |

</details>

<details>
<summary><strong>Fine-tuning</strong></summary>
<br>

`finetune/` holds about 520 hand-written chat messages in English, Spanish
and French, each with its correction at every Grammar step, plus 40
AI-sounding texts with natural and casual rewrites. `build_dataset.py` adds
fast-typing typos and renders them in the app's prompt; `train.py` trains a
LoRA adapter; `eval_valid.py` scores held-out messages. An adapter goes in
`engine/adapter/` and ships only when it beats the prompt-only model on
every check in `make eval`.

</details>

<details>
<summary><strong>Project documentation</strong></summary>
<br>

| Document | What's inside |
|:--|:--|
| [Changelog](CHANGELOG.md) | What changed in each version |
| [Releasing](docs/RELEASING.md) | Signing, notarization and publishing |

</details>

---

Rinsewrite runs [LFM3 1.7B](https://huggingface.co/LiquidAI/LFM3-1.7B-MLX-4bit)
by Liquid AI, under its own license, through [MLX-VLM](https://github.com/Blaizzy/mlx-vlm).
The Humanize rules are a short version of
[blader/humanizer](https://github.com/blader/humanizer) (MIT).

**MIT License:** © 2026 Bruno-Alumn. See [LICENSE](LICENSE).

<sub>More Mac apps by Bruno-Alumn: [SolStream](https://github.com/Bruno-Alumn/SolStream) · [Tuckaway](https://github.com/Bruno-Alumn/Tuckaway) · [ThockBox](https://github.com/Bruno-Alumn/ThockBox)</sub>
