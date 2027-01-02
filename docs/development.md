# Development

Moved from the README.

## The layer step

```sh
build/layer.sh NIGHTBASE_BUNDLE_DIR OUTDIR      # arm64 Docker, privileged; nothing touches a real disk
```

It takes a Nightbase whole-disk bundle (`manifest.json` + `nightbase-rpi-<box>-<version>.img.zst`),
checks the image against the manifest, loop-mounts the root partition of the file, and in a chroot:
adds SkyCtl's apt source (`https://apt.skyctl.app`, key checked against the SHA-256 in
`build/pins.env`), installs the pinned `skyctl` version with its drivers, and **hands the hotspot
to SkyCtl** by writing `false` to `/etc/nightbase/network.d/hotspot.enabled` (Nightbase's
documented switch, `docs/layer-contract.md`). It then cleans (no host keys, empty machine id, no
apt lists), writes the partition back and writes a bundle of the same format with
`bundle.layer` = `skyctl`, new checksums and the base release named under `base_layer`. SkyCtl
Imager writes it like the base. Services are enabled, never started. Test:
`python3 -m unittest discover -s tests`.

## Where captures go

SkyCtl's default capture folder on SkyCtl OS is **`/srv/data/skyctl`** on Nightbase's data partition (the large
one), not `/var/lib/skyctl/captures` on the small root. `build/rootfs/` is copied over the root: the drop-in
`/etc/systemd/system/skyctl.service.d/10-data.conf` lists `/etc/skyctl-os/skyctl.env` as a second `EnvironmentFile=`
(an `EnvironmentFile=` beats `Environment=`, and a later one beats an earlier one, so it wins over the package's
`/etc/default/skyctl`, which is not edited and survives upgrades), mounts after `nightbase-data.service` and makes the
folder (owner `skyctl`, group `astro`, setgid, group-writable, for file sharing). A capture drive chosen in the SkyCtl
page still takes precedence. `build/check_data.py` fails the build when the effective value is anything else; the
unit tests run the same check on a fake root.
