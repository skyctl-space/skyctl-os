#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fails when an image's root file system has files or folders owned by a login user.

    check-owners.py --dir ROOT        a mounted or extracted root
    check-owners.py --tar ROOTFS.TAR  a root tarball (read with its stored numeric owners)

Rules, on the paths as the image has them:

* "/" and every entry directly in "/", "/etc", "/usr", "/var", "/opt" and "/boot" is owned by
  uid 0 and a system group (gid below 1000). A login user who owns "/" or "/etc" can rename
  "/etc/shadow" or "/etc/sudoers.d" aside and put its own: that is root without a password.
  (systemd-tmpfiles also refuses every path through such a folder, so its folders are never made.)
* Nothing else outside the exceptions below is owned by a uid of 1000 or more, and no folder
  is writable by a group of 1000 or more.
* Exceptions, owned by the login user on purpose: "/home" below its top (the user's home) and
  "/srv/data" (the data partition's mount point is root's in the image; the file system mounted
  on it belongs to the user).

A build that assembled the image as a normal user (a copy that keeps the owner of the files it
came from, a tarball packed without --owner=0) is what this exists to catch.
"""
import os
import stat
import sys
import tarfile

LOGIN_UID = 1000
LOGIN_END = 60000  # 65534 (nobody, nogroup) is not a login user


def login(n):
    return LOGIN_UID <= n < LOGIN_END
STRICT_CHILDREN = ("", "etc", "usr", "var", "opt", "boot")  # "" is "/" itself
EXEMPT = ("home", "srv/data")


def _norm(path):
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return "" if p in (".", "/") else p.strip("/")


def exempt(rel):
    """True for a path the user owns on purpose: below /home's top, and /srv/data (with what is in it)."""
    parts = rel.split("/")
    if parts[0] == "home" and len(parts) > 1:
        return True
    return any(rel == e or rel.startswith(e + "/") for e in EXEMPT[1:])


def judge(rel, uid, gid, mode):
    """The complaint for one entry, or None. rel is the path without the leading slash ('' is /)."""
    rel = _norm(rel)
    shown = "/" + rel
    if exempt(rel):
        return None
    parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
    strict = rel == "" or parent in STRICT_CHILDREN
    if strict and (uid != 0 or login(gid)):
        return "%s is owned by %d:%d, not root and a system group" % (shown, uid, gid)
    if login(uid):
        return "%s is owned by uid %d (a login user)" % (shown, uid)
    if login(gid) and stat.S_ISDIR(mode) and mode & 0o020:
        return "%s is writable by gid %d (a login group)" % (shown, gid)
    return None


def check_dir(root):
    bad = []
    root = os.path.abspath(root)
    for base, dirs, files in os.walk(root):
        rel_base = _norm(os.path.relpath(base, root)) if base != root else ""
        for name in ["."] + dirs + files:
            rel = rel_base if name == "." else (rel_base + "/" + name if rel_base else name)
            if name == "." and rel_base != "":
                continue  # the folder itself was judged as an entry of its parent
            try:
                st = os.lstat(os.path.join(base, name) if name != "." else base)
            except OSError:
                continue
            msg = judge(rel, st.st_uid, st.st_gid, st.st_mode)
            if msg:
                bad.append(msg)
        # Do not walk into a user's data.
        dirs[:] = [d for d in dirs if not exempt((rel_base + "/" + d) if rel_base else d)]
    return bad


def check_tar(path):
    bad = []
    seen_root = False
    with tarfile.open(path) as t:
        for m in t:
            rel = _norm(m.name)
            if rel == "":
                seen_root = True
            msg = judge(rel, m.uid, m.gid, m.mode | (stat.S_IFDIR if m.isdir() else 0))
            if msg:
                bad.append(msg)
    if not seen_root:
        bad.append("the tarball has no entry for / itself")
    return bad


def main(argv):
    if len(argv) != 2 or argv[0] not in ("--dir", "--tar"):
        print(__doc__, file=sys.stderr)
        return 2
    bad = check_dir(argv[1]) if argv[0] == "--dir" else check_tar(argv[1])
    for b in bad[:50]:
        print("owner check: " + b, file=sys.stderr)
    if len(bad) > 50:
        print("owner check: and %d more" % (len(bad) - 50), file=sys.stderr)
    if bad:
        print("owner check FAILED: %d wrong entries" % len(bad), file=sys.stderr)
        return 1
    print("owner check: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
