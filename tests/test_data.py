# SPDX-License-Identifier: MIT
import importlib.util
import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(__file__)
spec = importlib.util.spec_from_file_location("check_data", os.path.join(HERE, "..", "build", "check_data.py"))
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)
OVERLAY = os.path.join(HERE, "..", "build", "rootfs")

PKG_UNIT = "[Service]\nEnvironmentFile=-/etc/default/skyctl\nUser=skyctl\n"
PKG_DEFAULT = "SKYCTL_DATA_DIR=/var/lib/skyctl/captures\n"


def put(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


class Data(unittest.TestCase):
    def root(self, overlay=True):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        put(d, "usr/lib/systemd/system/skyctl.service", PKG_UNIT)
        put(d, "etc/default/skyctl", PKG_DEFAULT)
        if overlay:
            shutil.copytree(OVERLAY, d, dirs_exist_ok=True)
        return d

    def test_the_package_alone_keeps_captures_on_the_root(self):
        self.assertEqual(cd.effective(self.root(overlay=False)), "/var/lib/skyctl/captures")
        self.assertEqual(len(cd.check(self.root(overlay=False))), 1)

    def test_with_the_overlay_the_data_partition_wins(self):
        d = self.root()
        self.assertEqual(cd.check(d), [])

    def test_a_package_upgrade_rewriting_its_default_changes_nothing(self):
        d = self.root()
        put(d, "etc/default/skyctl", "SKYCTL_DATA_DIR=/somewhere/else\n")
        self.assertEqual(cd.check(d), [])

    def test_a_missing_overlay_file_is_caught(self):
        d = self.root()
        os.remove(os.path.join(d, "etc/skyctl-os/skyctl.env"))
        self.assertEqual(len(cd.check(d)), 1)

    def test_the_folder_is_made_for_skyctl_and_astro(self):
        t = open(os.path.join(OVERLAY, "etc/systemd/system/skyctl.service.d/10-data.conf")).read()
        self.assertIn("install -d -o skyctl -g astro -m 2775 /srv/data/skyctl", t)
        self.assertIn("RequiresMountsFor=/srv/data", t)


if __name__ == "__main__":
    unittest.main()
