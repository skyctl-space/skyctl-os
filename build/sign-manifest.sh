#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Signs a release's manifest.json for SkyCtl Imager (docs/signing.md).
#
#   SKYCTL_MANIFEST_SIGNING_KEY="$(cat key.pem)" build/sign-manifest.sh <folder-with-manifest.json>
#
# Writes <folder>/manifest.json.sig: the Ed25519 signature over the exact bytes of manifest.json, as
# hexadecimal text (128 characters). It must run AFTER the manifest is final and BEFORE the folder is
# put into the .tar that the release publishes. The key is the PKCS#8 PEM private key held as the
# repository secret SKYCTL_MANIFEST_SIGNING_KEY.
# With NO key the script FAILS, so an unsigned image can not be published by mistake. Only for a
# dry run or a local build, SKYCTL_ALLOW_UNSIGNED=1 makes it warn and succeed without a signature.
# Needs OpenSSL 3 (the runners have it). The key is only ever written to a private temporary file
# that is removed on exit, and is never printed.
set -euo pipefail

dir="${1:?usage: sign-manifest.sh <folder-with-manifest.json>}"
manifest="$dir/manifest.json"
[ -f "$manifest" ] || { echo "no $manifest" >&2; exit 1; }

if [ -z "${SKYCTL_MANIFEST_SIGNING_KEY:-}" ]; then
  if [ "${SKYCTL_ALLOW_UNSIGNED:-}" = 1 ]; then
    echo "::warning::SKYCTL_MANIFEST_SIGNING_KEY is not set and SKYCTL_ALLOW_UNSIGNED=1: $manifest is NOT signed."
    rm -f "$manifest.sig"
    exit 0
  fi
  echo "::error::SKYCTL_MANIFEST_SIGNING_KEY is not set: refusing to make an unsigned release (docs/signing.md)." >&2
  exit 1
fi

umask 077
keyfile="$(mktemp)"
sigbin="$(mktemp)"
trap 'rm -f "$keyfile" "$sigbin"' EXIT
printf '%s\n' "$SKYCTL_MANIFEST_SIGNING_KEY" > "$keyfile"
openssl pkeyutl -sign -inkey "$keyfile" -rawin -in "$manifest" -out "$sigbin"
[ "$(wc -c < "$sigbin" | tr -d ' ')" = 64 ] || { echo "the signature is not 64 bytes: is the key an Ed25519 key?" >&2; exit 1; }
od -An -v -tx1 "$sigbin" | tr -d ' \n' > "$manifest.sig"
echo >> "$manifest.sig"
echo "signed $manifest"
