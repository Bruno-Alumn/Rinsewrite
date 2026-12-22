#!/bin/sh
# Refuses a release that would go out wrong, before the slow build and
# notarization, and writes its notes (the version's CHANGELOG.md section).
# Prints the commit to tag.
#
#   scripts/check_release.sh <notes file>
#
# Run via: make release. `gh release create` tags a commit on GitHub, not
# the one built here, so the two have to be the same commit, with nothing
# uncommitted on top.
set -eu

NOTES=$1
cd "$(dirname "$0")/.."
refuse() { echo "refusing to release: $*" >&2; exit 1; }
plist() { /usr/libexec/PlistBuddy -c "Print :$1" "$2"; }
# Whether dotted version $1 is newer than $2, as AppVersion.isNewer in
# Updater.swift has it: "1.10" is newer than "1.9", and "1.0" equals "1.0.0".
newer() {
    awk -v a="$1" -v b="$2" 'BEGIN {
        n = split(a, x, "."); m = split(b, y, ".")
        for (i = 1; i <= (n > m ? n : m); i++) if (x[i] + 0 != y[i] + 0) exit !(x[i] + 0 > y[i] + 0)
        exit 1
    }'
}

version=$(plist CFBundleShortVersionString Resources/Info.plist)
build=$(plist CFBundleVersion Resources/Info.plist)
# The updater reads the version as numbers and dots; anything else it would
# compare wrong.
echo "$version" | grep -Eq '^[0-9]+(\.[0-9]+){1,3}$' || refuse "the version \"$version\" isn't numbers and dots."

[ -z "$(git status --porcelain)" ] ||
    refuse "there are uncommitted changes. Commit them, or put them aside."
head=$(git rev-parse HEAD)
main=$(git ls-remote origin refs/heads/main | cut -f1)
[ -n "$main" ] || refuse "couldn't ask GitHub where main is."
[ "$head" = "$main" ] ||
    refuse "this commit ($(git rev-parse --short HEAD)) isn't GitHub's main ($(echo "$main" | cut -c1-7)). Push or merge it, and release from main."

[ -z "$(git ls-remote --tags origin "v$version")" ] ||
    refuse "the tag v$version is already on GitHub. Raise the version in Resources/Info.plist."
# gh finds a draft by its tag name too, and a draft has no tag yet.
if found=$(gh release view "v$version" --json url --jq .url 2>&1); then
    refuse "$version already has a release: $found"
elif [ "$found" != "release not found" ]; then
    refuse "couldn't ask GitHub about v$version: $found"
fi

# The release people have now: the new one has to be newer in both numbers,
# or the updater won't offer it.
latest=$(gh release view --json tagName --jq .tagName 2>&1) || {
    [ "$latest" = "release not found" ] || refuse "couldn't ask GitHub for the latest release: $latest"
    latest=""
}
if [ -n "$latest" ]; then
    old=$(mktemp)
    trap 'rm -f "$old"' EXIT
    gh api "repos/{owner}/{repo}/contents/Resources/Info.plist?ref=$latest" \
        -H "Accept: application/vnd.github.raw" > "$old" || refuse "couldn't read Info.plist at $latest."
    newer "$version" "${latest#v}" ||
        refuse "the version ($version) isn't newer than $latest."
    newer "$build" "$(plist CFBundleVersion "$old")" ||
        refuse "CFBundleVersion ($build) wasn't raised: $latest has $(plist CFBundleVersion "$old")."
fi

# The notes are the version's section of CHANGELOG.md, which the app shows
# in Settings when it offers the update. Never a file left from last time.
section() { awk -v want="## $1" '$0 == want { on = 1; next } /^## / { on = 0 } on' CHANGELOG.md; }
[ -z "$(section Unreleased | grep -v '^[[:space:]]*$')" ] ||
    refuse "CHANGELOG.md still has entries under \"## Unreleased\". Move them to \"## $version\"."
# sed drops the blank lines before the section, and $( ) those after it.
notes=$(section "$version" | sed '/./,$!d')
[ -n "$notes" ] || refuse "CHANGELOG.md has no \"## $version\" section, or it's empty."
mkdir -p "$(dirname "$NOTES")"
printf '%s\n' "$notes" > "$NOTES"

# Main's tests have to have passed on this very commit.
runs=$(gh run list --workflow Test --commit "$head" --json conclusion --jq '.[].conclusion' 2>&1) ||
    refuse "couldn't ask GitHub for this commit's test run: $runs"
[ "$(echo "$runs" | head -1)" = success ] ||
    refuse "the Test workflow hasn't passed on $(git rev-parse --short HEAD) (${runs:-no run yet}). See 'gh run list --commit $head'."

echo "$head"
