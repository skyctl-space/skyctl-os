# SPDX-License-Identifier: MIT
"""The layer must not hand "/" or "/etc" to a login user (beta.2 did: the overlay was copied with cp -a, which
keeps the owner of the files it came from). Against fakes; not run on hardware."""
import importlib.util
import io
import os
import tarfile
import tempfile
import unittest

HERE = os.path.dirname(__file__)
BUILD = os.path.join(HERE, "..", "build")
spec = importlib.util.spec_from_file_location("check_owners", os.path.join(BUILD, "check_owners.py"))
co = importlib.util.module_from_spec(spec)
spec.loader.exec_module(co)


def tar_of(entries):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for name, uid, gid, mode, isdir in entries:
            i = tarfile.TarInfo(name)
            i.uid, i.gid, i.mode = uid, gid, mode
            i.type = tarfile.DIRTYPE if isdir else tarfile.REGTYPE
            t.addfile(i, None if isdir else io.BytesIO(b""))
    path = os.path.join(tempfile.mkdtemp(), "r.tar")
    with open(path, "wb") as f:
        f.write(buf.getvalue())
    return path


LAYER = [
    ("./", 0, 0, 0o755, True),
    ("./etc/", 0, 0, 0o755, True),
    ("./etc/skyctl-os/", 0, 0, 0o755, True),
    ("./etc/skyctl-os/skyctl.env", 0, 0, 0o644, False),
    ("./etc/systemd/", 0, 0, 0o755, True),
    ("./etc/systemd/system/skyctl.service.d/10-data.conf", 0, 0, 0o644, False),
    ("./usr/lib/skyctl-os/ready-beep", 0, 0, 0o755, False),
    ("./home/astro/", 1000, 1000, 0o755, True),
]


class Owners(unittest.TestCase):
    def test_a_layer_owned_by_root_passes(self):
        self.assertEqual(co.check_tar(tar_of(LAYER)), [])

    def test_the_beta_2_layer_is_refused(self):
        bad = [(n, 1000, 1000, m, d) if n in ("./", "./etc/", "./etc/systemd/", "./etc/skyctl-os/") else (n, u, g, m, d)
               for n, u, g, m, d in LAYER]
        found = co.check_tar(tar_of(bad))
        self.assertEqual(len(found), 4, found)

    def test_the_overlay_is_not_copied_with_its_owners(self):
        with open(os.path.join(BUILD, "in-container.sh")) as f:
            script = f.read()
        self.assertNotIn("cp -a /work/rootfs", script)
        self.assertIn("--owner=0 --group=0", script)
        self.assertGreaterEqual(script.count("check_owners.py --dir"), 2)
        with open(os.path.join(BUILD, "layer.sh")) as f:
            self.assertIn("check_owners.py", f.read())


if __name__ == "__main__":
    unittest.main()
