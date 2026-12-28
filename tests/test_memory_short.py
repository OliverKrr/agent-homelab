"""Tests for roles/base/files/memory-short. Run with `just test`."""

import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "roles/base/files/memory-short"


class MemoryShort(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.proc = pathlib.Path(tmp.name)
        (self.proc / "pressure").mkdir()
        self.cgroup = self.proc / "cgroup"
        for name in ("system", "user"):
            (self.cgroup / f"{name}.slice").mkdir(parents=True)
        self.env = {
            **os.environ,
            "MEMORY_SHORT_PROC": str(self.proc),
            "MEMORY_SHORT_CGROUP": str(self.cgroup),
            "MEMORY_SHORT_INTERVAL": "1",
            "MEMORY_SHORT_CONF": str(self.proc / "memory-short.conf"),
        }

    def state(self, avail_pct, swap_pct, stall, user="0.00", host="7.00", swap_total=2097148):
        """stall: system.slice, user: user.slice, host: the whole host; None: a kernel without psi"""
        total = 3885000
        (self.proc / "meminfo").write_text(
            f"MemTotal: {total} kB\nMemFree: 33000 kB\nMemAvailable: {total * avail_pct // 100} kB\n"
            f"SwapCached: 9 kB\nSwapTotal: {swap_total} kB\nSwapFree: {swap_total * (100 - swap_pct) // 100} kB\n"
        )
        for psi, value in (
            (self.proc / "pressure" / "memory", host),
            (self.cgroup / "system.slice" / "memory.pressure", stall),
            (self.cgroup / "user.slice" / "memory.pressure", user),
        ):
            if stall is None:
                psi.unlink(missing_ok=True)
            else:
                psi.write_text(
                    f"some avg10=99.00 avg60=99.00 avg300={value} total=2415171209\n"
                    "full avg10=88.00 avg60=88.00 avg300=88.00 total=1811067475\n"
                )

    def run_script(self, *args):
        return subprocess.run(["bash", str(SCRIPT), *args], env=self.env, capture_output=True, text=True, timeout=30)

    def assertShort(self, expected):
        r = self.run_script()
        self.assertEqual(r.stderr, "")
        self.assertEqual(r.returncode, 0 if expected else 1, r.stdout)
        self.assertEqual(bool(r.stdout), expected)

    def test_full_swap_and_stalled_programs(self):
        self.state(43, 100, "7.23")
        self.assertShort(True)
        self.state(43, 100, "0.00", user="7.23")
        self.assertShort(True)

    def test_the_kernels_own_reclaim_does_not_count(self):
        self.state(43, 100, "0.70", user="0.30", host="40.00")
        self.assertShort(False)

    def test_the_reason_names_both_values(self):
        self.state(43, 100, "6.10", user="8.90", host="12.00")
        self.assertIn("programs stalled on memory 8% of the last 5 min (whole host 12%)", self.run_script().stdout)

    def test_low_available_ram_still_counts(self):
        self.state(10, 70, "0.00")
        self.assertShort(True)

    def test_full_swap_without_stalls_is_fine(self):
        self.state(43, 100, "4.99")
        self.assertShort(False)

    def test_stalls_with_free_swap_are_not_a_shortage(self):
        self.state(10, 30, "40.00")
        self.assertShort(False)

    def test_kernel_without_pressure_information(self):
        self.state(43, 100, None)
        self.assertShort(False)
        self.state(10, 100, None)
        self.assertShort(True)

    def test_limits_from_the_config_file(self):
        self.state(43, 100, "7.23")
        (self.proc / "memory-short.conf").write_text("STALL_PCT=20\n")
        self.assertShort(False)

    def test_no_swap(self):
        self.state(10, 0, "40.00", swap_total=0)
        self.assertShort(False)

    def test_wait_returns_at_once_when_fine(self):
        self.state(50, 10, "0.00")
        r = self.run_script("wait", "20")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_wait_goes_ahead_after_the_limit(self):
        self.state(43, 100, "7.23")
        r = self.run_script("wait", "2")
        self.assertEqual(r.returncode, 0)
        self.assertIn("going ahead", r.stdout)

    def test_wait_ends_when_memory_recovers(self):
        self.state(43, 100, "7.23")
        p = subprocess.Popen(["bash", str(SCRIPT), "wait", "25"], env=self.env, stdout=subprocess.PIPE, text=True)
        self.assertIn("waiting for memory", p.stdout.readline())
        self.state(50, 40, "1.00")
        self.assertIn("fine again", p.communicate(timeout=20)[0])
        self.assertEqual(p.returncode, 0)

    def test_bad_arguments(self):
        for args in (["wait"], ["wait", "soon"], ["nonsense"]):
            self.assertEqual(self.run_script(*args).returncode, 2, args)


if __name__ == "__main__":
    unittest.main()
