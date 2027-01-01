#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Release assets for SkyCtl OS image bundles (the same tool as Nightbase's). Writes files; publishes nothing.

  release.py bundle  BUILD_OUT DEST [--max-bytes N] [--signed-dir DIR]   one box: DEST/<release_name>.tar, its .sha256,
                                                      manifest-<box>.json, packages-<box>.tsv; with
                                                      --signed-dir, DIR/manifest.json.sig goes into the
                                                      tar next to manifest.json
  release.py shipped-manifest BUILD_OUT FOLDER        FOLDER/manifest.json: the exact bytes the tar will hold
                                                      (sign them there: build/sign-manifest.sh FOLDER)
  release.py verify  DEST                             read every .tar in DEST back against its manifest
  release.py assemble DEST --tag TAG --commit SHA --repo OWNER/REPO [--notes-extra FILE]
                                                      DEST/SHA256SUMS and DEST/RELEASE_NOTES.md

The asset SkyCtl Imager lists and downloads is one `.tar` per box whose name holds the box id; the
tar holds `manifest.json` and the zstd disk image the manifest names, at the top level. The Imager
checks the tar against the asset's SHA-256 (GitHub's `digest`, or the sibling `<name>.sha256`), then
the manifest's checksums of the image. GitHub's limit is 2 GiB per asset: a bundle over it fails the
build here (no part-splitting exists yet, and none is needed at about 0.6 to 0.8 GB).
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tarfile

GITHUB_ASSET_LIMIT = 2 * 1024 ** 3  # bytes; an asset must be smaller
HARDWARE_LINE = ("Beta, untested: SkyCtl OS has not yet booted on real hardware; the CM4 Nightbase image booted once "
                 "(before two fixes); Pi 5 and RK3568 untested.")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fail(msg):
    print(f"release.py: {msg}", file=sys.stderr)
    sys.exit(1)


def shipped_manifest(m):
    """The manifest as published: the rootfs tarball is not part of the release, so it is not listed."""
    m = json.loads(json.dumps(m))
    m.pop("files", None)
    return m


def shipped_bytes(build_out):
    with open(os.path.join(build_out, "manifest.json")) as f:
        return (json.dumps(shipped_manifest(json.load(f)), indent=2) + "\n").encode()


def write_shipped_manifest(build_out, folder):
    """The final manifest.json, byte for byte what bundle() puts into the tar. Sign THIS file."""
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "manifest.json"), "wb") as f:
        f.write(shipped_bytes(build_out))


def bundle(build_out, dest, max_bytes=GITHUB_ASSET_LIMIT, signed_dir=None):
    with open(os.path.join(build_out, "manifest.json")) as f:
        m = json.load(f)
    box = m["bundle"]["box"]
    name = m["bundle"]["release_name"]
    w = m["write"]
    img_path = os.path.join(build_out, w["file"])
    if os.path.getsize(img_path) != w["size"] or sha256_file(img_path) != w["sha256"]:
        fail(f"{w['file']} does not match the manifest it was built with")
    if "/" in w["file"] or "/" in name or box not in name:
        fail("the release name must hold the box id and no slash")
    os.makedirs(dest, exist_ok=True)
    raw = shipped_bytes(build_out)
    sig = None
    if signed_dir is not None:
        # The signature covers the exact bytes of manifest.json: refuse one made over anything else.
        with open(os.path.join(signed_dir, "manifest.json"), "rb") as f:
            if f.read() != raw:
                fail("the signed manifest.json is not the manifest this bundle ships; sign it again")
        sig_path = os.path.join(signed_dir, "manifest.json.sig")
        if os.path.exists(sig_path):
            with open(sig_path, "rb") as f:
                sig = f.read()
            if not re.fullmatch(rb"[0-9a-f]{128}\n?", sig):
                fail("manifest.json.sig is not 128 hexadecimal characters")
    tar_path = os.path.join(dest, name + ".tar")
    with tarfile.open(tar_path, "w", format=tarfile.USTAR_FORMAT) as t:
        ti = tarfile.TarInfo("manifest.json")
        ti.size, ti.mode, ti.mtime = len(raw), 0o644, 0
        t.addfile(ti, io.BytesIO(raw))
        if sig is not None:
            ti = tarfile.TarInfo("manifest.json.sig")
            ti.size, ti.mode, ti.mtime = len(sig), 0o644, 0
            t.addfile(ti, io.BytesIO(sig))
        ti = t.gettarinfo(img_path, arcname=w["file"])
        ti.uid = ti.gid = 0
        ti.uname = ti.gname = ""
        ti.mode, ti.mtime = 0o644, 0
        with open(img_path, "rb") as f:
            t.addfile(ti, f)
    size = os.path.getsize(tar_path)
    if size >= max_bytes:
        os.remove(tar_path)
        fail(f"{name}.tar is {size} bytes: GitHub takes assets under {max_bytes}; the bundle needs splitting")
    with open(tar_path + ".sha256", "w") as f:
        f.write(f"{sha256_file(tar_path)}  {name}.tar\n")
    with open(os.path.join(dest, f"manifest-{box}.json"), "wb") as f:
        f.write(raw)
    if sig is not None:
        with open(os.path.join(dest, f"manifest-{box}.json.sig"), "wb") as f:
            f.write(sig)
    pk = os.path.join(build_out, "packages.tsv")
    if os.path.exists(pk):
        shutil.copyfile(pk, os.path.join(dest, f"packages-{box}.tsv"))
    print(f"{name}.tar: {size} bytes" + (" (manifest signed)" if sig is not None else " (manifest NOT signed)"))
    return tar_path


def verify_tar(tar_path):
    """What the Imager reads: the manifest, then the image's size and SHA-256 inside the tar."""
    with tarfile.open(tar_path) as t:
        members = {mem.name: mem for mem in t.getmembers()}
        if "manifest.json" not in members:
            fail(f"{tar_path}: no manifest.json")
        m = json.load(t.extractfile(members["manifest.json"]))
        if "manifest.json.sig" in members:
            sig = t.extractfile(members["manifest.json.sig"]).read()
            if not re.fullmatch(rb"[0-9a-f]{128}\n?", sig):
                fail(f"{tar_path}: manifest.json.sig is not 128 hexadecimal characters")
        w = m["write"]
        mem = members.get(w["file"])
        if mem is None:
            fail(f"{tar_path}: {w['file']} is missing")
        if mem.size != w["size"]:
            fail(f"{tar_path}: {w['file']} has {mem.size} bytes, the manifest says {w['size']}")
        h = hashlib.sha256()
        f = t.extractfile(mem)
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
        if h.hexdigest() != w["sha256"]:
            fail(f"{tar_path}: {w['file']} does not match its SHA-256")
        if m["bundle"]["box"] not in os.path.basename(tar_path):
            fail(f"{tar_path}: the file name does not hold the box id")
    side = tar_path + ".sha256"
    want = open(side).read().split()[0]
    if sha256_file(tar_path) != want:
        fail(f"{side} does not match the tar")
    print(f"ok: {os.path.basename(tar_path)}")


def verify(dest):
    tars = sorted(f for f in os.listdir(dest) if f.endswith(".tar"))
    if not tars:
        fail(f"no .tar in {dest}")
    for n in tars:
        verify_tar(os.path.join(dest, n))


def check_tag(tag, version):
    """version "-" means any X.Y.Z (SkyCtl OS has no VERSION file: its tag is its version)."""
    num = r"[0-9]+\.[0-9]+\.[0-9]+" if version == "-" else re.escape(version)
    if not re.fullmatch(r"v" + num + r"(-[0-9A-Za-z.-]+)?", tag):
        fail(f"tag {tag} is not vX.Y.Z or vX.Y.Z-<suffix>" + ("" if version == "-" else f" for version {version}"))
    return "-" in tag


def assemble(dest, tag, commit, repo, notes_extra=None, hardware_line=HARDWARE_LINE):
    files = sorted(f for f in os.listdir(dest) if f not in ("SHA256SUMS", "RELEASE_NOTES.md"))
    with open(os.path.join(dest, "SHA256SUMS"), "w") as f:
        for n in files:
            f.write(f"{sha256_file(os.path.join(dest, n))}  {n}\n")
    pre = "-" in tag
    lines = [f"# {tag}" + (" (pre-release)" if pre else ""), ""]
    if notes_extra and os.path.exists(notes_extra):
        lines += [open(notes_extra).read().strip(), ""]
    lines += [hardware_line, "",
              f"Source: https://github.com/{repo}/commit/{commit} (`{commit}`).", "",
              "Assets (SkyCtl Imager lists and downloads the `.tar` of its box and checks it against the "
              "SHA-256 published here):", ""]
    for n in files:
        lines.append(f"- `{n}` ({os.path.getsize(os.path.join(dest, n))} bytes)")
    lines += ["- `SHA256SUMS` (every asset above, `sha256sum -c SHA256SUMS`)", "",
              "The `.tar` holds `manifest.json.sig` (Ed25519, hex) next to `manifest.json` when the release was "
              "signed; SkyCtl Imager checks it. `manifest-<box>.json.sig` is the same signature for `manifest-<box>.json`. A `.tar` without it is unsigned (see docs/signing.md).", ""]
    with open(os.path.join(dest, "RELEASE_NOTES.md"), "w") as f:
        f.write("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bundle")
    b.add_argument("build_out")
    b.add_argument("dest")
    b.add_argument("--max-bytes", type=int, default=GITHUB_ASSET_LIMIT)
    b.add_argument("--signed-dir")
    sm = sub.add_parser("shipped-manifest")
    sm.add_argument("build_out")
    sm.add_argument("folder")
    v = sub.add_parser("verify")
    v.add_argument("dest")
    a = sub.add_parser("assemble")
    a.add_argument("dest")
    a.add_argument("--tag", required=True)
    a.add_argument("--commit", required=True)
    a.add_argument("--repo", required=True)
    a.add_argument("--notes-extra")
    c = sub.add_parser("check-tag")
    c.add_argument("tag")
    c.add_argument("version")
    args = ap.parse_args()
    if args.cmd == "bundle":
        bundle(args.build_out, args.dest, args.max_bytes, args.signed_dir)
    elif args.cmd == "shipped-manifest":
        write_shipped_manifest(args.build_out, args.folder)
    elif args.cmd == "verify":
        verify(args.dest)
    elif args.cmd == "assemble":
        assemble(args.dest, args.tag, args.commit, args.repo, args.notes_extra)
    else:
        print("prerelease" if check_tag(args.tag, args.version) else "release")


if __name__ == "__main__":
    main()
