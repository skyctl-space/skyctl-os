# skyctl-os

SkyCtl on top of [Nightbase](https://github.com/skyctl-space/nightbase): the ready-to-use system image.

> **Beta (v0.1.0-beta.7).** The layer step for Nightbase's `rpi` flavour (the ASIAIR Plus CM4 and
> a plain Raspberry Pi 4 / 5) publishes a bundle per box with each
> [release](https://github.com/skyctl-space/skyctl-os/releases). Write it with
> [SkyCtl Imager](https://github.com/skyctl-space/skyctl-imager). It has booted on a real
> ASIAIR Plus (CM4) (see the field test below) and answers on the network; a plain
> Raspberry Pi 4 or 5 has **not** been booted yet. What is still open is in the
> `hardware-verification` [issues](https://github.com/skyctl-space/skyctl-os/issues).

## How big a card or drive

**At least 32 GB** for a Raspberry Pi (SkyCtl Imager refuses a smaller one). The system partition is **12 GiB**:
the image keeps a 6 GiB root so that the download and the write stay short, and the first boot grows it to
12 GiB (Nightbase's `nightbase-data`, see [its data-partition notes](https://github.com/skyctl-space/nightbase/blob/main/docs/data-partition.md));
your recordings and the rest of the card go on the data partition, `/srv/data`. On a fresh
v0.1.0-beta.7 install the 6 GiB root was 3.7 GB used (66%) before any update
([#28](https://github.com/skyctl-space/skyctl-os/issues/28)). A release built on the Nightbase that has this change has it; the layer itself needs no
change (it takes the root partition by its place in the manifest).

## Where to open it

A SkyCtl OS box answers at **`http://<name>.local`** (port 80) and also on `http://<name>.local:8080` (old links).
This needs nothing from the image: SkyCtl listens on both ports by default (when `SKYCTL_BIND` is not set) and its
service unit gives the unprivileged `skyctl` account `CAP_NET_BIND_SERVICE`. Seen on a real CM4 running beta.1:
`ss -ltn` shows `0.0.0.0:80` and `0.0.0.0:8080`. The hotspot address is `http://10.42.0.1`.

## Field tests

- [2026-12-29, ASIAIR Plus (CM4), v0.1.0-beta.1](docs/field-tests/2026-12-29-cm4-beta1.md): the first run on a real box.

## The ready beep

On a box with a buzzer (the ASIAIR Plus CM4) the layer beeps once per boot, when SkyCtl
answers: `skyctl-ready-beep.service` waits up to 120 s for `skyctl.service` and
`http://localhost:8080/api/status`, then runs Nightbase's `nightbase-beep ready`. Nightbase's own
boot beep (`nightbase-beep-ready.service`, which beeps at `multi-user.target`) is masked in this
layer so there is one beep. With a Nightbase that has no `nightbase-beep` yet, or on a box without a
buzzer, nothing happens. Turn it off: `echo false | sudo tee /etc/nightbase/buzzer.enabled`.
Not run on hardware; the buzzer pin and type are unverified (Nightbase `docs/buzzer.md`).

## Where captures go

SkyCtl's default capture folder on SkyCtl OS is **`/srv/data/skyctl`**, on Nightbase's data partition (the large one), not on the small root. A capture drive chosen in the SkyCtl page still takes precedence. How that is set up: [docs/development.md](docs/development.md#where-captures-go).

## Cards and sticks

From the Nightbase release after the one pinned in `build/nightbase.pin` when this was written (the one with `docs/removable-drives.md`),
the base mounts a card or a stick when it is plugged in: **`/media/astro/<label>`**, FAT, exFAT, NTFS and ext4, never the root disk
(the eMMC with the data partition), never formatted or checked, a drive that is not clean read-only. SkyCtl lists it in *Settings,
Storage* within a few seconds; *Eject* unmounts it with `systemd-umount` (a polkit rule from the base lets the `skyctl` account, which
is in `plugdev`, stop those mounts and nothing else). The CM4's SD reader (a USB 2 reader that shows as `/dev/sda`) is such a drive.
Before that release nothing is mounted automatically and only the data partition is listed. **Not run on hardware.**
SkyCtl keeps the folder a drive already has (`skyctl`, or the old name's) and puts a captures folder on a fresh drive when it is chosen
(SkyCtl `docs/guide/settings.md`, Storage).

## Build from source

`build/layer.sh` layers SkyCtl on a Nightbase bundle and `python3 -m unittest discover -s tests` runs the tests: see [docs/development.md](docs/development.md). Releases: [docs/releasing.md](docs/releasing.md).

## Contributing

Issues and pull requests are welcome. Say what you tested: "not run on hardware" is a normal statement. More at [skyctl.app](https://skyctl.app).

## Licence

MIT: see [LICENSE](LICENSE).

## Credits

The ASIAIR Plus work in the SkyCtl projects builds on what **Joey Troy**
([@joeytroy](https://github.com/joeytroy)) and **OpenAstro**
([github.com/open-astro](https://github.com/open-astro),
[openastro.net](https://www.openastro.net/)) published in
[open-astro/araos-zwo-asiair-plus-rk3568](https://github.com/open-astro/araos-zwo-asiair-plus-rk3568):
the hardware inventory, the recovered device tree, the mainline kernel
bring-up, the backup and recovery procedures. He did a great job. His YouTube
channel, [JT Astro](https://www.youtube.com/@JTAstro), is well worth watching.
This project is independent: OpenAstro and Joey Troy do not endorse it and
are not responsible for it.
