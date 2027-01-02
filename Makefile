APP := Rinsewrite
NAME := Rinsewrite
BUILD := .build/release
BUNDLE := dist/$(NAME).app
VERSION := $(shell /usr/libexec/PlistBuddy -c "Print :CFBundleShortVersionString" Resources/Info.plist)
ZIP := dist/$(NAME)-$(VERSION).zip
DMG := dist/$(NAME)-$(VERSION).dmg
ENGINE_FILES := engine/main.py engine/engine.py engine/prompts.py engine/draft.py engine/others.py engine/keep.py engine/verbs.py engine/french.py engine/minimal.py engine/light.py engine/agree.py engine/accents.py engine/typed.py engine/mixups.py engine/shorthand.py engine/requirements.txt engine/others.tsv engine/words_en.tsv engine/words_es.tsv engine/words_fr.tsv engine/whole_fr.txt engine/nouns_fr.txt engine/accents_es.txt engine/accents_fr.txt engine/rare_en.txt engine/rare_es.txt engine/rare_fr.txt engine/rare_ca.txt engine/rare_pt.txt engine/rare_it.txt engine/rare_de.txt engine/rare_nl.txt
SDK_VERSION := $(shell xcrun --sdk macosx --show-sdk-version)
VENV := $(HOME)/Library/Application Support/Rinsewrite/venv/bin/python
# How builds are signed (see docs/RELEASING.md): the maintainer's Developer
# ID when this Mac has it, so the Accessibility grant survives rebuilds;
# ad-hoc otherwise (CI, contributors' Macs), where each rebuild needs a new
# grant. Override with CODESIGN_ID="<identity>".
DEVELOPER_ID := Developer ID Application: Bruno Cassina (22R95V8NA5)
ifeq ($(origin CODESIGN_ID),undefined)
CODESIGN_ID := $(if $(shell security find-identity -v -p codesigning 2>/dev/null | grep -F '"$(DEVELOPER_ID)"'),$(DEVELOPER_ID),-)
endif

.PHONY: all build bundle engine install run test eval train icon screenshots zip dmg release clean

all: bundle

build:
	swift build -c release

bundle: build
	rm -rf $(BUNDLE)
	mkdir -p $(BUNDLE)/Contents/MacOS $(BUNDLE)/Contents/Resources/engine
	cp $(BUILD)/$(APP) $(BUNDLE)/Contents/MacOS/
	# Local symbols are only for debugging; dropping them halves the binary.
	strip -x $(BUNDLE)/Contents/MacOS/$(APP)
	# SwiftPM records the deployment target (13.0) as the SDK version, and
	# macOS gives an app the current design (Liquid Glass window controls
	# and title bars) only when it was built against the macOS 26 SDK or
	# later. Record the SDK it was really built with.
	xcrun vtool -set-build-version macos 13.0 $(SDK_VERSION) -replace \
		-output $(BUNDLE)/Contents/MacOS/$(APP) $(BUNDLE)/Contents/MacOS/$(APP)
	cp Resources/Info.plist $(BUNDLE)/Contents/
	cp Resources/AppIcon.icns $(BUNDLE)/Contents/Resources/
	cp $(ENGINE_FILES) $(BUNDLE)/Contents/Resources/engine/
	cp scripts/setup_engine.sh $(BUNDLE)/Contents/Resources/engine/
	@if [ -f engine/adapter/adapters.safetensors ]; then cp -R engine/adapter $(BUNDLE)/Contents/Resources/engine/; fi
	cp CHANGELOG.md $(BUNDLE)/Contents/Resources/
	scripts/check_engine_files.py $(BUNDLE)/Contents/Resources/engine
	scripts/sign_app.sh $(BUNDLE) "$(CODESIGN_ID)"
	@du -sh $(BUNDLE)
	@if [ "$(CODESIGN_ID)" = "-" ]; then \
		echo "note: ad-hoc signed; every rebuild needs the Accessibility grant again."; \
	fi

# One-time setup: Python with MLX, and the model (about 1 GB).
engine:
	scripts/setup_engine.sh

# Build, then replace the copy in /Applications and open it.
install: bundle
	-pkill -x $(APP)
	rm -rf /Applications/$(NAME).app
	ditto $(BUNDLE) /Applications/$(NAME).app
	# macOS refuses to open it (error -600) while the old copy is still quitting.
	for i in 1 2 3 4; do sleep 1; open /Applications/$(NAME).app 2>/dev/null && exit 0; done; sleep 1; open /Applications/$(NAME).app

run: bundle
	open $(BUNDLE)

# Unit tests, then a check that the launched app settles down.
test: bundle
	swift test
	python3 engine/tests/test_rules.py
	scripts/launch_check.sh $(BUNDLE)

# Quality checks against the real model (needs `make engine`): typos,
# language, meaning drift, links or lists kept as typed, messages that are easy to turn
# around and everyday ones at all 15 slider positions (finetune/eval_valid.py scores the
# held-out set).
eval: export RINSEWRITE_CACHE =
eval:
	"$(VENV)" engine/tests/test_typos.py 0.5
	"$(VENV)" engine/tests/test_language.py
	"$(VENV)" engine/tests/test_drift.py
	"$(VENV)" engine/tests/test_keep.py
	"$(VENV)" engine/tests/test_meaning.py
	"$(VENV)" engine/tests/test_rare.py
	"$(VENV)" engine/tests/test_accents.py
	"$(VENV)" engine/tests/test_mistakes.py
	"$(VENV)" engine/tests/test_messages.py
	"$(VENV)" engine/tests/test_messages.py engine/tests/messages_unseen.txt

# Fine-tune the LoRA adapter (about 75 minutes on an M1 Max); see finetune/.
train:
	"$(VENV)" finetune/build_dataset.py
	"$(VENV)" finetune/train.py --epochs 2

# Rebuild Resources/AppIcon.icns and docs/logo.png from packaging/icon-source.png.
icon:
	swift scripts/make_icon.swift packaging/icon-source.png Resources/AppIcon.icns docs/logo.png

# Render the settings window for the README, light and dark.
screenshots: bundle
	$(BUNDLE)/Contents/MacOS/$(APP) --snapshot docs/screenshots

# A zip of the app that's ready to send or attach (keeps the signature).
zip: bundle
	rm -f $(ZIP)
	ditto -c -k --keepParent --sequesterRsrc $(BUNDLE) $(ZIP)
	@echo "$(ZIP)"

# The disk image people download: the app next to an Applications link.
dmg: bundle
	@if [ "$(CODESIGN_ID)" = "$(DEVELOPER_ID)" ]; then scripts/notarize.sh $(BUNDLE); fi
	scripts/make_dmg.sh $(BUNDLE) $(DMG) "$(CODESIGN_ID)"
	@if [ "$(CODESIGN_ID)" = "$(DEVELOPER_ID)" ]; then scripts/notarize.sh $(DMG); fi

# Publish the disk image as GitHub release v<version>. The checks come
# before the build, which takes minutes to notarize, and the tag goes on the
# commit they checked, even if main has moved on by then.
release:
	@if [ "$(CODESIGN_ID)" != "$(DEVELOPER_ID)" ]; then echo "refusing to release a build that isn't signed with the Developer ID, so isn't notarized (docs/RELEASING.md)"; exit 1; fi
	@mkdir -p dist
	scripts/check_release.sh dist/notes.md > dist/release-commit
	# On a line of its own: make runs a line with $(MAKE) in it even for `make -n`.
	$(MAKE) dmg
	scripts/check_dmg.sh $(DMG) $(VERSION)
	gh release create v$(VERSION) $(DMG) --title "Rinsewrite $(VERSION)" --notes-file dist/notes.md --target "$$(cat dist/release-commit)"

clean:
	rm -rf .build dist/$(NAME).app dist/$(NAME)-*.zip dist/$(NAME)-*.dmg
