# Signed release manifests

SkyCtl Imager checks an Ed25519 signature on the manifest of every system image it writes. The manifest
lists the SHA-256 of the image, so signing it covers the image. Without a signature, anyone who could
change a GitHub release could also change the checksum the Imager compares with.

## The scheme

* What is signed: the exact bytes of `manifest.json` as it sits in the release `.tar`.
* The signature: Ed25519 (pure, no pre-hash), written as 128 hexadecimal characters in
  `manifest.json.sig`. It sits in the `.tar` next to `manifest.json`, and also as a release asset,
  `manifest-<box>.json.sig`, next to `manifest-<box>.json`.
* The private key is a PKCS#8 PEM Ed25519 key, the repository secret `SKYCTL_MANIFEST_SIGNING_KEY`.
  The owner makes it (`openssl genpkey -algorithm ed25519`) and stores it himself; no agent sees it.
  The public key is built into SkyCtl Imager (`crates/imager-core/src/signing_keys.rs` in
  skyctl-space/skyctl-imager), which refuses a release without a valid signature.
* The same key signs Nightbase and SkyCtl OS releases.

## In the release workflow

`build/sign-manifest.sh` runs after the final manifest is written (`release.py shipped-manifest`) and
before the `.tar` is made (`release.py bundle --signed-dir`, which refuses a signature over other bytes).
The key goes from the secret into a private temporary file (mode 600) that is deleted on exit; it is
never printed.

**A tag (release) run without the secret fails.** A manual run (a dry run) sets
`SKYCTL_ALLOW_UNSIGNED=1` and may go unsigned, with a warning. For a local development build, run the
build scripts without the secret and with `SKYCTL_ALLOW_UNSIGNED=1`; the bundle is then unsigned and
SkyCtl Imager accepts it only with `--allow-unsigned-local`.

## Check by hand

```sh
openssl pkey -in key.pem -pubout -out pub.pem
python3 -c 'import sys;open("sig.bin","wb").write(bytes.fromhex(open(sys.argv[1]).read().strip()))' manifest.json.sig
openssl pkeyutl -verify -pubin -inkey pub.pem -rawin -in manifest.json -sigfile sig.bin
```

CI (`build/check-signing.sh`) does this with a throwaway key made on the runner.

## Releases before signing

Releases published before signing existed are unsigned and SkyCtl Imager refuses them by default;
choose a newer release.
