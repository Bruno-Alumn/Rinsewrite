# Rinsewrite

A macOS menu bar app: press ⌥Space in any app and the text being typed is
replaced with a corrected version from LiquidAI's LFM3 1.7B, running locally
with MLX. Two sliders (Grammar, 5 steps; Humanize, 3 steps), English, Spanish
and French, never translates. Public repo: github.com/Bruno-Alumn/Rinsewrite.

## Layout

- `Sources/Rinsewrite`: the SwiftUI app (SwiftPM, macOS 13+). `AppState` runs a
  rinse, `TextReplacer` does ⌘C/⌘A/⌘V with the clipboard restored,
  `EngineClient` talks JSON lines to the engine, `Updater` checks GitHub
  releases. UI in `UI/`.
- `engine/`: the Python engine on mlx-vlm. `engine.py` (decoding, prefix caches,
  speculative decoding with cache rewind, the meaning-drift guard and retries),
  `prompts.py` (prompts, language detection, typo hints, drift checks),
  `main.py` (stdin/stdout loop). `tests/` are evals against the real model.
- `finetune/`: LoRA training data and scripts. `packaging/`, `scripts/`:
  signing, notarization, DMG, engine setup, icon.

## Commands

- `make install`: build, sign, replace /Applications/Rinsewrite.app, open it.
- `make test`: Swift unit tests and a launch check.
- `make eval`: typo, language and drift evals (needs the engine installed).
  Baselines: typo word accuracy 0.912, Spanish drift 5/75, English 0/20,
  French 0/10, language problems 0/330.
- `make engine`: Python venv with MLX in
  `~/Library/Application Support/Rinsewrite/venv`, plus the model.
- Engine experiments: run with
  `"$HOME/Library/Application Support/Rinsewrite/venv/bin/python"`, with
  `engine/` on `sys.path`, and `Engine().correct(text, grammar, humanize)`.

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
`Resources/Info.plist`, add a `CHANGELOG.md` section, write it to
`dist/notes.md`, then `make dmg` (signs and notarizes the app and the DMG with
the `tuckaway-notary` profile) and
`gh release create v<version> dist/Rinsewrite-<version>.dmg --title "Rinsewrite <version>" --notes-file dist/notes.md --target main`.
The in-app updater needs the `v<version>` tag and the `Rinsewrite-<version>.dmg`
name. Details: `docs/RELEASING.md`.

## Paused work

- LoRA fine-tune, paused by the user: `make train` (about 75 minutes, no
  resume), then `finetune/eval_valid.py` (prompt-only baseline F1 0.824) and
  `make eval`. Copy the adapter to `engine/adapter/` only if it beats the
  baseline on every check. `finetune/adapter` (gitignored) holds the
  step-100 checkpoint from the first run, with its log in
  `finetune/train-step100.log`; `make train` overwrites it.
- Known model limits: real-word errors ("form" for "from", "peor"/"pero"),
  Spanish tense ("ayer yo voy"), and occasional extra small words the drift
  check ignores ("that is this good").
