# SPDX-License-Identifier: MIT
import importlib.util
import os
import unittest

spec = importlib.util.spec_from_file_location(
    "layer_manifest", os.path.join(os.path.dirname(__file__), "..", "build", "layer-manifest.py"))
lm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lm)

BASE = {
    "manifest_version": 1,
    "bundle": {"name": "nightbase", "layer": "base", "flavour": "rpi", "box": "raspberry-pi",
               "release_name": "nightbase-rpi-raspberry-pi-0.1.0", "version": "0.1.0", "commit": "abc",
               "verified_on_hardware": False, "own_kernel": False},
    "box": {"id": "raspberry-pi"},
    "write": {"kind": "disk-image", "file": "old.img.zst", "size": 1, "sha256": "a", "uncompressed_size": 2,
              "uncompressed_sha256": "b", "partitions": [{"role": "seed", "offset_bytes": 5}]},
    "seed": {"partition": "seed", "offset_bytes": 5},
    "files": [{"role": "rootfs-tarball", "file": "rootfs.tar.zst"}],
    "signature": None,
}


class LayerManifest(unittest.TestCase):
    def make(self):
        return lm.layer_manifest(BASE, "skyctl-os-rpi-raspberry-pi-0.1.0.img.zst", 10, "c", 20, "d", "1.0.0~beta3-1", "def")

    def test_the_layer_is_skyctl_on_the_same_box_with_the_new_checksums(self):
        m = self.make()
        self.assertEqual((m["bundle"]["name"], m["bundle"]["layer"], m["bundle"]["box"]), ("skyctl-os", "skyctl", "raspberry-pi"))
        self.assertEqual(m["bundle"]["release_name"], "skyctl-os-rpi-raspberry-pi-0.1.0")
        self.assertEqual((m["write"]["size"], m["write"]["sha256"], m["write"]["uncompressed_size"], m["write"]["uncompressed_sha256"]),
                         (10, "c", 20, "d"))
        self.assertEqual(m["write"]["partitions"], BASE["write"]["partitions"])
        self.assertEqual(m["seed"], BASE["seed"])

    def test_the_base_is_named_and_its_tarball_is_dropped(self):
        m = self.make()
        self.assertEqual(m["base_layer"]["release_name"], "nightbase-rpi-raspberry-pi-0.1.0")
        self.assertNotIn("files", m)
        self.assertEqual(m["layer"]["skyctl_version"], "1.0.0~beta3-1")

    def test_the_input_is_not_changed(self):
        self.make()
        self.assertEqual(BASE["bundle"]["name"], "nightbase")
        self.assertIn("files", BASE)


if __name__ == "__main__":
    unittest.main()
