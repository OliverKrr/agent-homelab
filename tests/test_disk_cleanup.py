"""disk-cleanup: what it asks Docker to delete, and that it never touches a volume. Run with `just test`."""

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "roles/disk_cleanup/files/disk-cleanup"


@unittest.skipUnless(sys.platform == "linux", "needs GNU df and flock")
class DiskCleanup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.script = self.tmp / "disk-cleanup"
        self.script.write_text(SCRIPT.read_text().replace("/run/disk-cleanup.lock", str(self.tmp / "lock")))
        # Only these stand-ins are found before the real tools; no user has an npm cache.
        for name, body in {"id": "echo 0", "getent": ":", "apt-get": f'echo "apt-get $*" >> {self.tmp}/calls',
                           "docker": f'echo "docker $*" >> {self.tmp}/calls; [ "$1" != "$FAIL" ]',
                           "host-notify": f'echo "notify $1" >> {self.tmp}/calls; [ "$1" = ok ] || cat > {self.tmp}/mail'}.items():
            path = self.tmp / name
            path.write_text(f"#!/bin/bash\n{body}\n")
            path.chmod(0o755)

    def run_it(self, *args, fail="-"):
        env = {**os.environ, "PATH": f"{self.tmp}:{os.environ['PATH']}", "FAIL": fail}
        done = subprocess.run(["bash", self.script, *args], env=env, capture_output=True, text=True, check=False)
        calls = self.tmp / "calls"
        return done, calls.read_text().splitlines() if calls.exists() else []

    def test_it_deletes_images_and_cache_but_no_volume(self):
        done, calls = self.run_it()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(calls, ["docker image prune --force", "docker image prune --all --force --filter until=4320h",
                                 "docker builder prune --all --force --keep-storage 10GB", "apt-get clean", "notify ok"])

    def test_a_dry_run_changes_nothing(self):
        done, calls = self.run_it("--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(calls)
        self.assertFalse([c for c in calls if "prune" in c or "clean" in c or "notify" in c], calls)

    def test_a_failed_step_is_reported_and_the_rest_still_runs(self):
        done, calls = self.run_it(fail="builder")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(calls[-2:], ["apt-get clean", "notify send"])
        self.assertIn("Build cache", (self.tmp / "mail").read_text())


if __name__ == "__main__":
    unittest.main()
