# SPDX-License-Identifier: MIT
"""Compress the finished disk and write the SkyCtl layer's manifest next to it.

usage: layer-manifest.py BASE_MANIFEST DISK_IMG OUTDIR
The manifest is Nightbase's bundle manifest (design 15.4) with the layer changed: the same box,
partitions and seed, the new image's size and checksums, the base release named under `base_layer`,
and no rootfs tarball (it would be the base's, not ours).
"""
import hashlib
import json
import os
import subprocess
import sys


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def layer_manifest(base, img_name, size, sha, unc_size, unc_sha, skyctl_version, commit):
    m = json.loads(json.dumps(base))
    b = m["bundle"]
    base_release = b["release_name"]
    box = b["box"]
    version = b["version"]
    m["base_layer"] = {"name": b["name"], "layer": b["layer"], "release_name": base_release,
                       "version": version, "commit": b.get("commit")}
    b["name"] = "skyctl-os"
    b["layer"] = "skyctl"
    b["release_name"] = f"skyctl-os-{b['flavour']}-{box}-{version}"
    b["commit"] = commit
    b["verified_on_hardware"] = False
    m["layer"] = {"skyctl_version": skyctl_version,
                  "hotspot": "handed to SkyCtl: /etc/nightbase/network.d/hotspot.enabled is false",
                  "apt": "https://apt.skyctl.app stable main"}
    w = m["write"]
    w["file"] = img_name
    w["size"] = size
    w["sha256"] = sha
    w["uncompressed_size"] = unc_size
    w["uncompressed_sha256"] = unc_sha
    m.pop("files", None)
    m["signature"] = None
    return m


def main():
    base_manifest, disk, out = sys.argv[1:4]
    base = json.load(open(base_manifest))
    b = base["bundle"]
    name = f"skyctl-os-{b['flavour']}-{b['box']}-{b['version']}.img.zst"
    unc_size = os.path.getsize(disk)
    unc_sha = sha256_file(disk)
    dest = os.path.join(out, name)
    subprocess.run(["zstd", "-q", "-T0", "-19", "--long=27", "-f", disk, "-o", dest], check=True)
    sha = sha256_file(dest)
    m = layer_manifest(base, name, os.path.getsize(dest), sha, unc_size, unc_sha,
                       os.environ.get("SKYCTL_VERSION", ""), os.environ.get("SKYCTL_OS_COMMIT", "unknown"))
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(m, f, indent=2)
        f.write("\n")
    with open(os.path.join(out, "SHA256SUMS"), "w") as f:
        f.write(f"{sha}  {name}\n{unc_sha}  {name[:-4]}\n")


if __name__ == "__main__":
    main()
