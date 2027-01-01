# SPDX-License-Identifier: MIT
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import tarfile
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "release", os.path.join(os.path.dirname(__file__), "..", "build", "release.py"))
rel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rel)


def build_out(d, box="asiair-plus-cm4", payload=b"zstd-bytes" * 100):
    name = f"skyctl-os-rpi-{box}-0.1.0"
    img = f"{name}.img.zst"
    with open(os.path.join(d, img), "wb") as f:
        f.write(payload)
    m = {"manifest_version": 1,
         "bundle": {"name": "skyctl-os", "box": box, "release_name": name, "version": "0.1.0"},
         "write": {"file": img, "size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()},
         "files": [{"role": "rootfs-tarball", "file": "rootfs.tar.zst"}], "signature": None}
    json.dump(m, open(os.path.join(d, "manifest.json"), "w"))
    open(os.path.join(d, "packages.tsv"), "w").write("a\t1\n")
    return name


class Release(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = self._t.name
        self.out = os.path.join(self.tmp, "out")
        self.dest = os.path.join(self.tmp, "dest")
        os.mkdir(self.out)
        self.name = build_out(self.out)

    def tearDown(self):
        self._t.cleanup()

    def test_the_tar_holds_manifest_and_image_at_the_top_and_verifies(self):
        rel.bundle(self.out, self.dest)
        t = tarfile.open(os.path.join(self.dest, self.name + ".tar"))
        self.assertEqual(sorted(t.getnames()), sorted(["manifest.json", self.name + ".img.zst"]))
        m = json.load(t.extractfile("manifest.json"))
        self.assertNotIn("files", m)
        rel.verify(self.dest)
        self.assertTrue(os.path.exists(os.path.join(self.dest, "manifest-asiair-plus-cm4.json")))

    def _signed_dir(self, sig=b"ab" * 64 + b"\n"):
        d = os.path.join(self.tmp, "signing")
        rel.write_shipped_manifest(self.out, d)
        if sig is not None:
            with open(os.path.join(d, "manifest.json.sig"), "wb") as f:
                f.write(sig)
        return d

    def test_a_signature_goes_into_the_tar_next_to_the_manifest(self):
        d = self._signed_dir()
        rel.bundle(self.out, self.dest, signed_dir=d)
        t = tarfile.open(os.path.join(self.dest, self.name + ".tar"))
        self.assertEqual(sorted(t.getnames()), sorted(["manifest.json", "manifest.json.sig", self.name + ".img.zst"]))
        self.assertEqual(t.extractfile("manifest.json").read(), open(os.path.join(d, "manifest.json"), "rb").read())
        self.assertEqual(t.extractfile("manifest.json.sig").read(), b"ab" * 64 + b"\n")
        rel.verify(self.dest)
        side = os.path.join(self.dest, "manifest-asiair-plus-cm4.json.sig")
        self.assertEqual(open(side, "rb").read(), b"ab" * 64 + b"\n")

    def test_no_signature_file_means_an_unsigned_bundle(self):
        rel.bundle(self.out, self.dest, signed_dir=self._signed_dir(sig=None))
        t = tarfile.open(os.path.join(self.dest, self.name + ".tar"))
        self.assertNotIn("manifest.json.sig", t.getnames())

    def test_a_signature_over_other_bytes_or_not_hex_is_refused(self):
        d = self._signed_dir()
        with open(os.path.join(d, "manifest.json"), "ab") as f:
            f.write(b" ")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            rel.bundle(self.out, self.dest, signed_dir=d)
        d = self._signed_dir(sig=b"not hex\n")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            rel.bundle(self.out, self.dest, signed_dir=d)

    def test_a_tar_over_the_limit_fails_the_build(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            rel.bundle(self.out, self.dest, max_bytes=1000)
        self.assertFalse(os.path.exists(os.path.join(self.dest, self.name + ".tar")))

    def test_an_image_that_differs_from_its_manifest_is_refused(self):
        with open(os.path.join(self.out, self.name + ".img.zst"), "ab") as f:
            f.write(b"x")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            rel.bundle(self.out, self.dest)

    def test_a_changed_tar_does_not_verify(self):
        rel.bundle(self.out, self.dest)
        with open(os.path.join(self.dest, self.name + ".tar"), "r+b") as f:
            f.seek(2000)
            f.write(b"\xff")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            rel.verify(self.dest)

    def test_tags(self):
        self.assertFalse(rel.check_tag("v0.1.0", "0.1.0"))
        self.assertTrue(rel.check_tag("v0.1.0-beta.1", "0.1.0"))
        self.assertTrue(rel.check_tag("v1.2.3-beta.2", "-"))
        for bad in ("v0.1.1", "0.1.0", "v0.1.0beta", "v0.1.0-"):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                rel.check_tag(bad, "0.1.0")

    def test_the_notes_and_sums_cover_every_asset(self):
        rel.bundle(self.out, self.dest)
        rel.assemble(self.dest, "v0.1.0-beta.1", "abc123", "skyctl-space/skyctl-os")
        sums = open(os.path.join(self.dest, "SHA256SUMS")).read()
        self.assertIn(self.name + ".tar", sums)
        self.assertNotIn("SHA256SUMS", sums)
        notes = open(os.path.join(self.dest, "RELEASE_NOTES.md")).read()
        self.assertIn("Beta, untested: SkyCtl OS has not yet booted on real hardware", notes)
        self.assertIn("abc123", notes)
        self.assertIn("pre-release", notes)


if __name__ == "__main__":
    unittest.main()
