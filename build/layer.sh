#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
#
# Put SkyCtl on top of a Nightbase whole-disk image bundle (flavour rpi: the Raspberry Pi
# CM4 ASIAIR Plus and the plain Raspberry Pi 4 / 5).
#
#   build/layer.sh NIGHTBASE_BUNDLE_DIR OUTDIR
#
# NIGHTBASE_BUNDLE_DIR holds Nightbase's manifest.json and nightbase-rpi-BOX-VERSION.img.zst.
# OUTDIR gets the same kind of bundle (manifest.json + skyctl-os-rpi-BOX-VERSION.img.zst) that
# SkyCtl Imager writes. Needs Docker on arm64 (no emulation), run privileged (it loop-mounts the
# root partition of a file; no real disk is touched). Nothing is published.
#
# Environment: SKYCTL_VERSION (apt version to install, default in pins.env), SKYCTL_OS_VERSION (the release tag, written to /etc/skyctl-os/release).
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 NIGHTBASE_BUNDLE_DIR OUTDIR" >&2; exit 2; }
BUNDLE=$(cd "$1" && pwd)
OUTDIR=$2
HERE=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=/dev/null
. "$HERE/pins.env"
[ -f "$BUNDLE/manifest.json" ] || { echo "$BUNDLE/manifest.json missing" >&2; exit 2; }
case "$(docker info --format '{{.Architecture}}' 2>/dev/null)" in
    aarch64|arm64) ;;
    *) echo "this build needs an arm64 Docker engine (no emulation)" >&2; exit 2 ;;
esac
IMG=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["write"]["file"])' "$BUNDLE/manifest.json")
[ -f "$BUNDLE/$IMG" ] || { echo "$BUNDLE/$IMG missing" >&2; exit 2; }
COMMIT=${SKYCTL_OS_COMMIT:-$(git -C "$HERE/.." rev-parse HEAD 2>/dev/null || echo unknown)}

TAG=skyctl-os-builder:1
docker build -q -t "$TAG" -f "$HERE/Dockerfile" "$HERE" >/dev/null

CID=$(docker create --privileged \
    -e SKYCTL_VERSION="${SKYCTL_VERSION:-$SKYCTL_VERSION_DEFAULT}" \
    -e SKYCTL_APT_KEY_SHA256="${SKYCTL_APT_KEY_SHA256:-$SKYCTL_APT_KEY_SHA256_DEFAULT}" \
    -e SKYCTL_APT_URL="$SKYCTL_APT_URL" -e SKYCTL_OS_COMMIT="$COMMIT" \
    -e SKYCTL_OS_VERSION="${SKYCTL_OS_VERSION:-unknown}" \
    "$TAG" /work/in-container.sh)
trap 'docker rm -f "$CID" >/dev/null 2>&1 || true' EXIT
# Nothing is bind-mounted (Colima may not share the folder): files go in and out with docker cp.
docker cp "$HERE/in-container.sh" "$CID:/work/in-container.sh"
docker cp "$HERE/layer-manifest.py" "$CID:/work/layer-manifest.py"
docker cp "$HERE/check_data.py" "$CID:/work/check_data.py"
docker cp "$HERE/check_owners.py" "$CID:/work/check_owners.py"
docker cp "$HERE/rootfs" "$CID:/work/rootfs"
docker cp "$BUNDLE/manifest.json" "$CID:/in/manifest.json"
docker cp "$BUNDLE/$IMG" "$CID:/in/$IMG"
docker start -a "$CID"
mkdir -p "$OUTDIR"
docker cp "$CID:/out/." "$OUTDIR/"
echo "== done: $OUTDIR"
cat "$OUTDIR/SHA256SUMS"
