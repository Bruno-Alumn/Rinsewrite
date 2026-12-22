#!/bin/sh
# Checks a release disk image the way the updater in every installed copy
# will before it installs it (Updater.swift): one app, with Rinsewrite's
# bundle ID, the release's version and a valid signature that meets
# packaging/designated_requirement.txt. Also that Gatekeeper accepts the app
# inside, so it's the notarized one.
#
#   scripts/check_dmg.sh <dmg> <version>
set -eu

DMG=$1
VERSION=$2
ROOT=$(cd "$(dirname "$0")/.." && pwd)
fail() { echo "error: $DMG: $*" >&2; exit 1; }
plist() { /usr/libexec/PlistBuddy -c "Print :$1" "$2"; }

mount=$(mktemp -d)
trap 'hdiutil detach "$mount" -force -quiet 2>/dev/null || true; rmdir "$mount"' EXIT
hdiutil attach -nobrowse -readonly -noautoopen -quiet -mountpoint "$mount" "$DMG"

[ "$(find "$mount" -maxdepth 1 -name '*.app' | wc -l)" -eq 1 ] || fail "it doesn't hold exactly one app."
app="$mount/Rinsewrite.app"
[ "$(plist CFBundleIdentifier "$app/Contents/Info.plist")" = "$(plist CFBundleIdentifier "$ROOT/Resources/Info.plist")" ] ||
    fail "the app has another bundle ID."
[ "$(plist CFBundleShortVersionString "$app/Contents/Info.plist")" = "$VERSION" ] ||
    fail "the app inside isn't version $VERSION."
codesign --verify --deep --strict "$app" || fail "the app's signature is invalid."
codesign --verify -R="$(cat "$ROOT/packaging/designated_requirement.txt")" "$app" ||
    fail "the app doesn't meet packaging/designated_requirement.txt."
spctl --assess --type execute "$app" || fail "Gatekeeper rejects the app, so it isn't notarized."
echo "$DMG: the updater will accept it"
