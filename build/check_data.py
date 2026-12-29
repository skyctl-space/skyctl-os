#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Checks, on a mounted SkyCtl OS root, that the effective SKYCTL_DATA_DIR is /srv/data/skyctl.

    build/check_data.py ROOT

systemd reads the EnvironmentFile= lines in order and the last file that sets a name wins; any
Environment= is beaten by every EnvironmentFile=. So: take the unit's EnvironmentFile= lines (the
packaged unit, then drop-ins in name order) and read SKYCTL_DATA_DIR from them in that order.
"""
import glob
import os
import re
import sys

WANT = "/srv/data/skyctl"


def unit_files(root):
    first = [p for p in ("usr/lib/systemd/system/skyctl.service", "lib/systemd/system/skyctl.service",
                         "etc/systemd/system/skyctl.service") if os.path.exists(os.path.join(root, p))]
    drops = sorted(glob.glob(os.path.join(root, "etc/systemd/system/skyctl.service.d/*.conf")),
                   key=os.path.basename)
    return [os.path.join(root, p) for p in first[:1]] + drops


def effective(root):
    value = None
    for path in unit_files(root):
        for line in open(path, encoding="utf-8"):
            m = re.match(r"\s*EnvironmentFile=(-?)(\S+)", line)
            if not m:
                continue
            f = os.path.join(root, m.group(2).lstrip("/"))
            if not os.path.exists(f):
                continue
            for l in open(f, encoding="utf-8", errors="replace"):
                v = re.match(r"\s*SKYCTL_DATA_DIR\s*=\s*[\"']?([^\"'\s]+)", l)
                if v:
                    value = v.group(1)
    return value


def check(root):
    got = effective(root)
    return [] if got == WANT else ["effective SKYCTL_DATA_DIR is %r, not %r" % (got, WANT)]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: check_data.py ROOT")
    bad = check(sys.argv[1])
    for p in bad:
        print("data check: " + p, file=sys.stderr)
    sys.exit(1 if bad else 0)
