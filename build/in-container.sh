#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Runs inside the builder container (layer.sh starts it). /in holds Nightbase's bundle,
# /out receives SkyCtl's.
set -euo pipefail
: "${SKYCTL_VERSION:?}" "${SKYCTL_APT_URL:?}" "${SKYCTL_APT_KEY_SHA256:?}"
# The SkyCtl OS release this image is built for (the tag without its "v"), read by SkyCtl (Settings > Computer); "unknown" in a local build.
SKYCTL_OS_VERSION=${SKYCTL_OS_VERSION:-unknown}
cd /in
read -r IMGFILE ROOT_OFF ROOT_SIZE UNC_SHA UNC_SIZE < <(python3 - <<'PY'
import json
m = json.load(open("/in/manifest.json"))
w = m["write"]
r = next(p for p in w["partitions"] if p["role"] == "root")
print(w["file"], r["offset_bytes"], r["size_bytes"], w["uncompressed_sha256"], w["uncompressed_size"])
PY
)
echo "== base: $IMGFILE"
zstd -d -q -f "$IMGFILE" -o /work/disk.img
[ "$(stat -c %s /work/disk.img)" = "$UNC_SIZE" ] || { echo "base image size differs from the manifest" >&2; exit 1; }
echo "$UNC_SHA  /work/disk.img" | sha256sum -c - >/dev/null || { echo "base image SHA-256 differs from the manifest" >&2; exit 1; }
rm -f "$IMGFILE"

echo "== taking the root partition out ($ROOT_SIZE bytes at $ROOT_OFF)"
dd if=/work/disk.img of=/work/root.img bs=1M iflag=skip_bytes,count_bytes skip="$ROOT_OFF" count="$ROOT_SIZE" status=none
e2fsck -fn /work/root.img >/dev/null
R=/mnt/root
mkdir -p $R
mount -o loop /work/root.img $R
cleanup() { for m in dev/pts dev proc sys; do umount "$R/$m" 2>/dev/null || true; done; umount $R 2>/dev/null || true; }
trap cleanup EXIT
free_kb=$(df --output=avail -k $R | tail -1)
[ "$free_kb" -gt 600000 ] || { echo "only $free_kb KiB free in the root; the layer needs about 600 MB" >&2; exit 1; }
grep -q '^ID=debian' $R/etc/os-release && [ -f $R/etc/nightbase/release ] || { echo "not a Nightbase root" >&2; exit 1; }

mount -t proc proc $R/proc; mount -t sysfs sys $R/sys; mount --bind /dev $R/dev; mount -t devpts devpts $R/dev/pts
cp /etc/resolv.conf $R/etc/resolv.conf.layer
mv -f $R/etc/resolv.conf $R/etc/resolv.conf.orig 2>/dev/null || true
cp /etc/resolv.conf $R/etc/resolv.conf
# Installing must not start anything in the chroot.
printf '#!/bin/sh\nexit 101\n' > $R/usr/sbin/policy-rc.d; chmod 755 $R/usr/sbin/policy-rc.d
in_root() { chroot $R /usr/bin/env DEBIAN_FRONTEND=noninteractive LC_ALL=C "$@"; }

echo "== SkyCtl's apt source (key checked against the pin)"
curl -fsSL --retry 5 "$SKYCTL_APT_URL/skyctl.gpg" -o /work/skyctl.gpg
echo "$SKYCTL_APT_KEY_SHA256  /work/skyctl.gpg" | sha256sum -c - || { echo "the apt key is not the pinned one" >&2; exit 1; }
install -d $R/usr/share/keyrings
cp /work/skyctl.gpg $R/usr/share/keyrings/skyctl-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/skyctl-archive-keyring.gpg arch=arm64] $SKYCTL_APT_URL stable main" > $R/etc/apt/sources.list.d/skyctl.list

echo "== apt install skyctl=$SKYCTL_VERSION"
in_root apt-get -o Acquire::Retries=5 update
in_root apt-get -o Acquire::Retries=5 install -y --no-install-recommends "skyctl=$SKYCTL_VERSION" pciutils

echo "== the layer: captures on the data partition (drop-in + env file; the package's files are not edited)"
# Not "cp -a": it copies the owner of the files it came from (the user who built the image, uid 1000 on a CI runner), also onto
# the folders that exist already, and "/", "/etc" and "/etc/systemd" ended up owned by the first login user (beta.2).
# The overlay goes in as root's, with explicit modes, and a folder that exists keeps what it has.
tar -C /work/rootfs --owner=0 --group=0 --numeric-owner --mode='u+rwX,go+rX,go-w' -cf - . | tar -C $R --no-same-owner -xpf - --no-overwrite-dir
python3 /work/check_data.py $R
python3 /work/check_owners.py --dir $R

echo "== the layer: one ready beep, when SkyCtl answers (Nightbase's own boot beep is masked by the overlay)"
in_root systemctl enable skyctl-ready-beep.service
test "$(readlink $R/etc/systemd/system/nightbase-beep-ready.service)" = /dev/null || { echo "Nightbase's generic ready beep is not masked" >&2; exit 1; }

echo "== the layer: the base hotspot is handed to SkyCtl"
install -d -m 755 $R/etc/nightbase/network.d
echo false > $R/etc/nightbase/network.d/hotspot.enabled
cat > $R/etc/skyctl-os-release <<REL
layer=skyctl
skyctl_version=$SKYCTL_VERSION
skyctl_os_commit=${SKYCTL_OS_COMMIT:-unknown}
REL
# /etc/skyctl-os/release: KEY=value lines, world-readable, the file SkyCtl reads for the SkyCtl OS version (same shape as /etc/nightbase/release).
install -d -m 755 $R/etc/skyctl-os
cat > $R/etc/skyctl-os/release <<REL
SKYCTL_OS_VERSION=${SKYCTL_OS_VERSION#v}
SKYCTL_VERSION=$SKYCTL_VERSION
SKYCTL_OS_COMMIT=${SKYCTL_OS_COMMIT:-unknown}
REL
chmod 644 $R/etc/skyctl-os/release

# systemd-rfkill restores the saved radio state at every boot. A saved "wlan blocked" state in the image kept Wi-Fi off on a box whose
# Nightbase hotspot is handed to SkyCtl (nothing else unblocks it). Ship none: Nightbase's radio service unblocks Wi-Fi once the seed gives a country.
rm -f "$R"/var/lib/systemd/rfkill/*wlan*
# NetworkManager's own Wi-Fi switch drives rfkill when it starts; a saved WirelessEnabled=false would undo Nightbase's unblock.
rm -f "$R"/var/lib/NetworkManager/NetworkManager.state

echo "== checks inside the root"
# no blocked wlan rfkill state may ship in the image (a state file whose content is 1 is a block)
for f in "$R"/var/lib/systemd/rfkill/*wlan*; do
    [ -e "$f" ] || continue
    if [ "$(tr -d '[:space:]' < "$f")" != 0 ]; then echo "the image ships a blocked Wi-Fi rfkill state: $f" >&2; exit 1; fi
done
! grep -rqsi '^[[:space:]]*WirelessEnabled[[:space:]]*=[[:space:]]*false' "$R/var/lib/NetworkManager" "$R/etc/NetworkManager" || { echo "the image has WirelessEnabled=false baked in" >&2; exit 1; }
in_root dpkg -s skyctl | grep -E '^(Status|Version):'
for u in skyctl.service skyctl-stack.service ssh.service NetworkManager.service avahi-daemon.service bluetooth.service; do
    in_root systemctl is-enabled "$u" >/dev/null || { echo "$u is not enabled" >&2; exit 1; }
done
test -x $R/opt/skyctl/skyctl-server
test -x $R/usr/lib/skyctl-os/ready-beep
grep -q '^SKYCTL_OS_VERSION=.' $R/etc/skyctl-os/release || { echo "no SkyCtl OS version file" >&2; exit 1; }
in_root systemctl is-enabled skyctl-ready-beep.service >/dev/null || { echo "skyctl-ready-beep.service is not enabled" >&2; exit 1; }
test "$(cat $R/etc/nightbase/network.d/hotspot.enabled)" = false
in_root getent passwd astro >/dev/null
in_root getent group astro >/dev/null || { echo "no group astro (the capture folder is skyctl:astro)" >&2; exit 1; }
test "$(in_root getent shadow astro | cut -d: -f2 | cut -c1)" = "!" || { echo "astro is not locked" >&2; exit 1; }
in_root /opt/skyctl/skyctl-server --version
in_root dpkg-query -W -f '${Package}\t${Version}\t${Architecture}\n' | sort > /out/packages.tsv

echo "== cleaning"
rm -f $R/usr/sbin/policy-rc.d
mv -f $R/etc/resolv.conf.orig $R/etc/resolv.conf 2>/dev/null || rm -f $R/etc/resolv.conf
rm -f $R/etc/resolv.conf.layer
rm -f "${R:?}"/etc/ssh/ssh_host_*
: > $R/etc/machine-id
rm -f "${R:?}/var/lib/dbus/machine-id"
rm -rf "${R:?}"/var/lib/apt/lists/* "${R:?}"/var/cache/apt/archives/*.deb "${R:?}"/var/cache/apt/*.bin "${R:?}"/var/log/apt/* "${R:?}"/var/tmp/* "${R:?}"/tmp/*
find $R/var/log -type f -delete
find $R/usr/lib/nightbase -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
rm -f "${R:?}/var/cache/ldconfig/aux-cache"
# the server must not have started: no state, no account other than the package's
test ! -d $R/var/lib/skyctl/captures/.. || true
python3 /work/check_owners.py --dir $R
cleanup; trap - EXIT
e2fsck -fn /work/root.img >/dev/null

echo "== putting the root partition back"
dd if=/work/root.img of=/work/disk.img bs=1M oflag=seek_bytes conv=notrunc seek="$ROOT_OFF" status=none
rm -f /work/root.img
python3 /work/layer-manifest.py /in/manifest.json /work/disk.img /out
