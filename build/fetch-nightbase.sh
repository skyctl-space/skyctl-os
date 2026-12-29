#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
#
# Fetch Nightbase's bundle for one box and unpack it where build/layer.sh reads it.
#
#   build/fetch-nightbase.sh BOX DEST
#
# Release mode (the default): the tag and SHA-256 come from build/nightbase.pin; the .tar is
# downloaded from that Nightbase release by tag and refused unless its SHA-256 is the pinned one
# (and the release's own .sha256 agrees).
# Dry-run mode (NIGHTBASE_DRYRUN_RUN=<run id>): takes the `release-assets` artifact of a Nightbase
# dry run instead, because no Nightbase release exists yet. It checks the tar against the .sha256
# in that artifact only. A dry run is never published; the release workflow refuses this mode on a tag.
# Needs GH_TOKEN (the workflow's GITHUB_TOKEN) and the gh CLI.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 BOX DEST" >&2; exit 2; }
BOX=$1
DEST=$2
HERE=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=/dev/null
. "$HERE/nightbase.pin"
REPO=skyctl-space/nightbase
RAW=$(mktemp -d)
mkdir -p "$DEST"

if [ -n "${NIGHTBASE_DRYRUN_RUN:-}" ]; then
    [ "${GITHUB_REF_TYPE:-}" != tag ] || { echo "a tag build must not use a dry-run Nightbase" >&2; exit 1; }
    echo "== DRY RUN: Nightbase run $NIGHTBASE_DRYRUN_RUN (not a release)"
    gh run download "$NIGHTBASE_DRYRUN_RUN" -R "$REPO" -n release-assets -D "$RAW"
    TAR=$(cd "$RAW" && ls ./*"$BOX"*.tar | head -1 | sed 's|^\./||')
    WANT=$(cut -d' ' -f1 "$RAW/$TAR.sha256")
else
    [ -n "${NIGHTBASE_TAG:-}" ] || { echo "build/nightbase.pin names no Nightbase tag yet" >&2; exit 1; }
    VAR="NIGHTBASE_SHA256_${BOX//-/_}"
    WANT=${!VAR:-}
    [ -n "$WANT" ] || { echo "build/nightbase.pin has no SHA-256 for $BOX" >&2; exit 1; }
    echo "== Nightbase $NIGHTBASE_TAG, $BOX"
    TAR=$(gh release view "$NIGHTBASE_TAG" -R "$REPO" --json assets --jq '.assets[].name' | grep -F -- "$BOX" | grep '\.tar$' | head -1)
    [ -n "$TAR" ] || { echo "release $NIGHTBASE_TAG has no .tar for $BOX" >&2; exit 1; }
    gh release download "$NIGHTBASE_TAG" -R "$REPO" -p "$TAR" -p "$TAR.sha256" -D "$RAW"
    PUB=$(cut -d' ' -f1 "$RAW/$TAR.sha256")
    [ "$PUB" = "$WANT" ] || { echo "the release publishes $PUB for $TAR, the pin says $WANT" >&2; exit 1; }
fi
echo "$WANT  $RAW/$TAR" | sha256sum -c - || { echo "$TAR does not match its SHA-256" >&2; exit 1; }
tar -C "$DEST" -xf "$RAW/$TAR"
rm -rf "$RAW"
[ -f "$DEST/manifest.json" ] || { echo "the bundle has no manifest.json" >&2; exit 1; }
echo "== unpacked $TAR into $DEST"
