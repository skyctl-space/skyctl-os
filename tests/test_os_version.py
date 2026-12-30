# SPDX-License-Identifier: MIT
"""The SkyCtl OS version file (/etc/skyctl-os/release) is written by the layer and passed the release tag. Static checks; the layer itself is built in CI."""
import os
import re
import subprocess
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")


def read(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


class OsVersion(unittest.TestCase):
    def test_the_layer_writes_the_file_from_the_tag(self):
        s = read("build", "in-container.sh")
        self.assertIn("cat > $R/etc/skyctl-os/release", s)
        self.assertIn("SKYCTL_OS_VERSION=${SKYCTL_OS_VERSION#v}", s)
        self.assertIn("chmod 644 $R/etc/skyctl-os/release", s)

    def test_the_heredoc_renders_a_key_value_file(self):
        s = read("build", "in-container.sh")
        m = re.search(r"cat > \$R/etc/skyctl-os/release <<REL\n(.*?)\nREL\n", s, re.S)
        with tempfile.TemporaryDirectory() as d:
            out = subprocess.run(
                ["bash", "-c", "SKYCTL_OS_VERSION=v0.1.0-beta.4; SKYCTL_VERSION='1.0.0~beta5-1'; SKYCTL_OS_COMMIT=abc\ncat <<REL\n%s\nREL" % m.group(1)],
                capture_output=True, text=True, check=True, cwd=d).stdout
        self.assertEqual(out.splitlines(), ["SKYCTL_OS_VERSION=0.1.0-beta.4", "SKYCTL_VERSION=1.0.0~beta5-1", "SKYCTL_OS_COMMIT=abc"])

    def test_the_tag_reaches_the_container(self):
        self.assertIn('SKYCTL_OS_VERSION="${SKYCTL_OS_VERSION:-unknown}"', read("build", "layer.sh"))
        self.assertIn("SKYCTL_OS_VERSION: ${{ needs.version.outputs.tag }}", read(".github", "workflows", "release.yml"))


if __name__ == "__main__":
    unittest.main()
