#!/usr/bin/env bash
# Builds the synthetic "Lumen" repository used in the ScrapLogGit2Net manual and
# writes four git logs from it. Everything is fictional; .example domains are reserved.
# Usage: make_synth_repo.sh <empty-output-dir>
set -euo pipefail

OUT="$1"
REPO="$OUT/lumen"
LOGS="$OUT/logs"
mkdir -p "$REPO" "$LOGS"
cd "$REPO"
git -c init.defaultBranch=main init -q
git config commit.gpgsign false
git config core.autocrlf false

N=0

# commit_as NAME EMAIL ISO-DATE MESSAGE  (commits whatever is staged)
commit_as() {
  GIT_AUTHOR_NAME="$1" GIT_AUTHOR_EMAIL="$2" GIT_AUTHOR_DATE="$3" \
  GIT_COMMITTER_NAME="$1" GIT_COMMITTER_EMAIL="$2" GIT_COMMITTER_DATE="$3" \
    git commit -q -m "$4"
}

# edit NAME EMAIL ISO-DATE MESSAGE path:lines_added[:lines_deleted] ...
edit() {
  local name="$1" email="$2" date="$3" msg="$4"; shift 4
  local spec path add del i
  for spec in "$@"; do
    IFS=: read -r path add del <<<"$spec"
    mkdir -p "$(dirname "$path")"
    if [ "${del:-0}" -gt 0 ] && [ -f "$path" ]; then sed -i "1,${del}d" "$path"; fi
    for i in $(seq 1 "$add"); do N=$((N+1)); echo "line $N of $path" >> "$path"; done
    git add "$path"
  done
  commit_as "$name" "$email" "$date" "$msg"
}

A_N="Alice Archer";   A_E="alice@acme.example";  A2_E="alice.archer@gmail.com"
B_N="Ben Brandt";     B_E="ben@acme.example"
C_N="Carla Costa";    C_E="carla@borealis.example"
D_N="Dmitri Dvorak";  D_E="dmitri@borealis.example"
E_N="Elena Estrada";  E_E="elena@cobalt.example"
F_N="Femi Fashola";   F_E="femi@gmail.com"
G_N="Gus Hollis";     G_E="gus@cobalt.example"
H_N="Hana Ivers";     H_E="hana@acme.example"
BOT_N="dependabot[bot]"; BOT_E="49699333+dependabot[bot]@users.noreply.github.com"

edit "$A_N" "$A_E"  "2026-01-05T09:00:00+0200" "Start the library"          src/core.py:20 README.md:10
edit "$B_N" "$B_E"  "2026-01-07T10:30:00+0200" "Add tests"                  src/core.py:6 tests/test_core.py:15
edit "$C_N" "$C_E"  "2026-01-12T14:00:00-0500" "Add file storage"           src/core.py:4 src/io.py:30
edit "$D_N" "$D_E"  "2026-01-14T11:00:00+0100" "Document storage"           src/io.py:5 docs/guide.md:12
edit "$E_N" "$E_E"  "2026-01-20T16:20:00+0000" "Command-line front end"     src/cli.py:25 README.md:4
edit "$A_N" "$A_E"  "2026-01-26T10:00:00+0200" "Wire the CLI to core"       src/cli.py:3:1
edit "$BOT_N" "$BOT_E" "2026-02-02T09:00:00+0200" "Bump dependencies"       requirements.txt:5 README.md:1
edit "$F_N" "$F_E"  "2026-02-04T13:00:00+0000" "Fix CLI help and guide"     src/cli.py:2 docs/guide.md:3
edit "$G_N" "$G_E"  "2026-02-10T09:30:00+0200" "Speed up core"              src/core.py:12:2 README.md:2
edit "$H_N" "$H_E"  "2026-02-12T15:00:00+0100" "Add private helper"         tools/solo_helper.py:18
edit "$B_N" "$B_E"  "2026-02-18T10:00:00+0200" "Share error handling"       src/io.py:4:1 src/cli.py:3
edit "$A_N" "$A2_E" "2026-02-24T09:00:00+0200" "Core cleanup (home laptop)" src/core.py:5:3

# A pure rename (R100): content unchanged
git mv src/io.py src/storage.py
commit_as "$C_N" "$C_E" "2026-03-02T10:00:00-0500" "Rename io to storage"

edit "$D_N" "$D_E"  "2026-03-05T11:00:00+0100" "Storage retries"            src/storage.py:6

MSG=$'Guide: explain retries\n\nCo-authored-by: Claude Opus 4.7 <noreply@anthropic.com>\nCo-authored-by: Femi Fashola <femi@gmail.com>'
edit "$E_N" "$E_E"  "2026-03-10T16:00:00+0000" "$MSG"                      docs/guide.md:5

edit "$H_N" "$H_E"  "2026-03-16T15:00:00+0100" "Tweak private helper"       tools/solo_helper.py:4:2
edit "$B_N" "$B_E"  "2026-03-20T10:00:00+0200" "Release notes"              README.md:3 CHANGELOG.md:8
edit "$F_N" "$F_E"  "2026-03-25T13:00:00+0000" "Core edge cases"            src/core.py:3 tests/test_core.py:4

edit "Nightly Build" "nightly@acme.example" "2026-03-27T03:00:00+0200" "Nightly docs refresh" README.md:1 CHANGELOG.md:1

echo "commits: $(git rev-list --count HEAD)"

# The four logs (README, "Second, get the Git logs for scraping")
HDR='==%an;%ae;%ad=='
git log --pretty=format:"$HDR" --name-only                  > "$LOGS/lumen.IN"
git log --pretty=format:"$HDR" --name-status -M             > "$LOGS/lumen-renames.IN"
git log --pretty=format:"$HDR" --numstat --summary -M       > "$LOGS/lumen-numstat.IN"
git log --pretty=format:"$HDR%n%(trailers:key=Co-authored-by,unfold)" --name-only > "$LOGS/lumen-trailers.IN"
# One log per month, for the comparison tools
for m in 01 02 03; do
  next=$(printf '%02d' $((10#$m + 1)))
  if [ "$m" = "03" ]; then until_date="2026-04-01"; else until_date="2026-$next-01"; fi
  git log --since="2026-$m-01" --until="$until_date" --pretty=format:"$HDR" --name-only > "$LOGS/lumen-2026-$m.IN"
done
ls -l "$LOGS"
