# Releasing

A release is a pushed tag `vX.Y.Z` or `vX.Y.Z-beta.N` (a `-` makes a pre-release). **Tags are pushed only by the
owner, and Nightbase's release comes first.**

1. Nightbase is released and its tag exists. Put its tag and each box's bundle SHA-256 in `build/nightbase.pin`
   (the `SHA256SUMS` of that Nightbase release lists them) and merge that.
2. The SkyCtl version is `SKYCTL_VERSION_DEFAULT` in `build/pins.env`.
3. `git tag v0.1.0-beta.2 && git push origin v0.1.0-beta.2` runs `.github/workflows/release.yml`: it downloads
   Nightbase's `.tar` from the pinned release BY TAG, refuses it unless its SHA-256 is the pinned one, layers
   SkyCtl on it (arm64, privileged Docker), bundles, verifies and creates the release.

**Dry run:** Actions, Release, "Run workflow" with the run id of a Nightbase dry run (its `release-assets` artifact
is layered on, checked against the `.sha256` in it). The assets are kept as the artifact `release-assets` for 7 days;
no tag, no release. A tag build never uses a dry-run Nightbase.

## What a release holds

Same as Nightbase's (`skyctl-os-rpi-<box>-<version>.tar` with `manifest.json` and the zstd disk image at the top
level, its `.sha256`, `manifest-<box>.json`, `packages-<box>.tsv`, `SHA256SUMS`). SkyCtl Imager lists the `.tar` of its
box. The bundle's version in the file name is the Nightbase version it was layered on; the release tag is SkyCtl OS's own.
GitHub's limit is 2 GiB per asset; `build/release.py` fails the build over it (the bundles are about 0.8 GB).

Boxes: `asiair-plus-cm4` and `raspberry-pi`. `asiair-plus-rk3568` is not released (Nightbase has no bundle for it).
