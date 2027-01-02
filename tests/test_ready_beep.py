# SPDX-License-Identifier: MIT
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..", "build")
OVERLAY = os.path.join(ROOT, "rootfs")
SCRIPT = os.path.join(OVERLAY, "usr", "lib", "skyctl-os", "ready-beep")
UNIT = os.path.join(OVERLAY, "usr", "lib", "systemd", "system", "skyctl-ready-beep.service")


class ReadyBeep(unittest.TestCase):
    def test_nightbases_generic_beep_is_masked_so_the_box_beeps_once(self):
        self.assertEqual(os.readlink(os.path.join(OVERLAY, "etc", "systemd", "system", "nightbase-beep-ready.service")), "/dev/null")

    def test_the_unit_waits_for_skyctl_and_needs_the_beep_command(self):
        text = open(UNIT).read()
        self.assertRegex(text, r"(?m)^After=skyctl\.service")
        self.assertRegex(text, r"(?m)^ConditionFileIsExecutable=/usr/bin/nightbase-beep")
        self.assertRegex(text, r"(?m)^WantedBy=multi-user\.target")

    def test_the_script_is_executable_and_waits_120_s_for_the_status(self):
        self.assertTrue(os.stat(SCRIPT).st_mode & stat.S_IXUSR)
        text = open(SCRIPT).read()
        self.assertIn("-lt 120", text)
        self.assertIn("/api/status", text)
        self.assertIn("is-active --quiet skyctl.service", text)

    def test_the_unit_does_not_hold_up_the_boot(self):
        self.assertRegex(open(UNIT).read(), r"(?m)^Type=exec")

    def test_the_image_build_enables_the_unit_and_checks_the_mask(self):
        text = open(os.path.join(ROOT, "in-container.sh")).read()
        self.assertIn("systemctl enable skyctl-ready-beep.service", text)
        self.assertIn("nightbase-beep-ready.service", text)

    def test_the_script_beeps_once_when_everything_answers_and_never_fails(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        log = os.path.join(d, "log")

        def stub(name, body):
            p = os.path.join(d, name)
            with open(p, "w") as f:
                f.write("#!/bin/sh\n" + body)
            os.chmod(p, 0o755)

        stub("systemctl", "exit 0\n")
        stub("curl", "echo 200\n")
        stub("sleep", "exit 0\n")
        stub("nightbase-beep", 'echo "$@" >> %s\n' % log)
        # the script's BEEP path is fixed, so run a copy that points at the stub
        copy = os.path.join(d, "ready-beep")
        with open(copy, "w") as f:
            f.write(open(SCRIPT).read().replace("/usr/bin/nightbase-beep", os.path.join(d, "nightbase-beep")))
        env = dict(os.environ, PATH=d + ":" + os.environ["PATH"])
        r = subprocess.run(["sh", copy], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(open(log).read().split(), ["ready"])
        # SkyCtl never answers: no beep, still success
        # a password is set: /api/status answers 401, and that still means SkyCtl is up
        stub("curl", "echo 401\n")
        os.remove(log)
        r = subprocess.run(["sh", copy], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(open(log).read().split(), ["ready"])
        # curl cannot connect (it prints 000 and fails): no beep, still success
        stub("curl", "echo 000\nexit 7\n")
        os.remove(log)
        r = subprocess.run(["sh", copy], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(log))
        # a base without the command: success, no beep
        os.remove(os.path.join(d, "nightbase-beep"))
        r = subprocess.run(["sh", copy], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
