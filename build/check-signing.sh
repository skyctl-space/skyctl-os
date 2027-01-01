#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# CI check of the manifest signing (build/sign-manifest.sh and release.py --signed-dir), with a
# THROWAWAY Ed25519 key made here on the runner. The key lives in a temporary folder, is never
# printed, stored or committed, and is deleted on exit. Needs OpenSSL 3 (the runners have it).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT
cd "$W"
box=check-box
openssl genpkey -algorithm ed25519 -out key.pem 2>/dev/null
openssl pkey -in key.pem -pubout -out pub.pem

# A sample build output: a manifest and a small "image" it describes.
mkdir out
printf 'sample image bytes\n' > "out/check-$box-0.0.0.img.zst"
python3 -I - "$box" <<'PY'
import hashlib, json, sys
box = sys.argv[1]
name = f"check-{box}-0.0.0"
data = open(f"out/{name}.img.zst", "rb").read()
m = {"bundle": {"name": "check", "box": box, "release_name": name, "version": "0.0.0"},
     "write": {"file": f"{name}.img.zst", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()},
     "files": [], "signature": None}
json.dump(m, open("out/manifest.json", "w"))
PY

# 1. No secret: FAILS (no unsigned release by mistake); with SKYCTL_ALLOW_UNSIGNED=1 (a dry run, a local
#    build) it warns, succeeds and writes no signature; the bundle is then made unsigned.
python3 -I "$HERE/release.py" shipped-manifest out nosecret
if env -u SKYCTL_MANIFEST_SIGNING_KEY -u SKYCTL_ALLOW_UNSIGNED bash "$HERE/sign-manifest.sh" nosecret 2>/dev/null; then
  echo "signing without a key did not fail" >&2; exit 1
fi
env -u SKYCTL_MANIFEST_SIGNING_KEY SKYCTL_ALLOW_UNSIGNED=1 bash "$HERE/sign-manifest.sh" nosecret | tee nosecret.log
[ ! -e nosecret/manifest.json.sig ]
grep -q 'NOT signed' nosecret.log
python3 -I "$HERE/release.py" bundle out unsigned --signed-dir nosecret
[ -z "$(tar -tf unsigned/*.tar | grep -x manifest.json.sig || true)" ]

# 2. With a key: the signature verifies with openssl over the exact bytes, and sits in the tar.
python3 -I "$HERE/release.py" shipped-manifest out signing
SKYCTL_MANIFEST_SIGNING_KEY="$(cat key.pem)" bash "$HERE/sign-manifest.sh" signing
python3 -I "$HERE/release.py" bundle out bundle --signed-dir signing
python3 -I "$HERE/release.py" verify bundle
mkdir x
tar -C x -xf bundle/*.tar
[ -f x/manifest.json ] && [ -f x/manifest.json.sig ]
cmp x/manifest.json signing/manifest.json
cmp x/manifest.json.sig signing/manifest.json.sig
[ -f bundle/manifest-check-box.json.sig ] && cmp bundle/manifest-check-box.json.sig signing/manifest.json.sig
[ "$(tr -d '\n' < x/manifest.json.sig | wc -c | tr -d ' ')" = 128 ]
python3 -I -c 'import sys; open("sig.bin","wb").write(bytes.fromhex(open(sys.argv[1]).read().strip()))' x/manifest.json.sig
openssl pkeyutl -verify -pubin -inkey pub.pem -rawin -in x/manifest.json -sigfile sig.bin

# 3. A changed manifest no longer verifies, and a signature over other bytes is refused at bundling.
cp x/manifest.json tampered.json
printf ' ' >> tampered.json
if openssl pkeyutl -verify -pubin -inkey pub.pem -rawin -in tampered.json -sigfile sig.bin >/dev/null 2>&1; then
  echo "a tampered manifest verified" >&2; exit 1
fi
cp tampered.json signing/manifest.json
if python3 -I "$HERE/release.py" bundle out refused --signed-dir signing 2>/dev/null; then
  echo "bundling accepted a manifest that differs from the signed one" >&2; exit 1
fi
echo "signing check passed"
