"""Tests for the scripts of the roles base and raspberry_pi (memory-short has its own file). Run with `just test`."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

ROLES = pathlib.Path(__file__).resolve().parent.parent / "roles"


class Stubbed(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.calls = self.tmp / "calls"
        self.stub("host-notify", f'echo "$*" >> {self.calls}; [ "$1" = ok ] || cat >> {self.tmp}/mail')

    def stub(self, name, body):
        path = self.bin / name
        path.write_text(f"#!/bin/bash\n{body}\n")
        path.chmod(0o755)

    def called(self):
        lines = self.calls.read_text().splitlines() if self.calls.exists() else []
        self.calls.unlink(missing_ok=True)
        return lines


@unittest.skipUnless(sys.platform == "linux", "needs GNU date and stat")
class UpgradesCheck(Stubbed):
    def setUp(self):
        super().setUp()
        self.log = self.tmp / "unattended.log"
        self.log.write_text("ran\n")
        self.settings()
        self.stub("systemctl", "echo success")
        self.stub("hostname", "echo demo")
        self.stub("curl", f'echo "curl ${{*: -1}}" >> {self.calls}')
        self.packages(3)

    def settings(self, url="https://ping.example/x"):
        (self.tmp / "conf").write_text(
            f"HC_URL='{url}'\nADMIN_HINT='the admin space'\nLOG={self.log}\n"
            f"REBOOT_FLAG={self.tmp}/reboot\nPATH={self.bin}:$PATH\n"
        )

    def packages(self, n):
        self.stub("apt-get", f'for i in $(seq {n}); do echo "Inst pkg$i"; done; echo "Conf pkg1"')

    def run_check(self):
        env = {**os.environ, "UNATTENDED_CHECK_CONF": str(self.tmp / "conf")}
        script = ROLES / "base/files/unattended-upgrades-check.sh"
        r = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return self.called()

    def assertProblem(self, text):
        ping, mail = self.run_check()
        self.assertEqual(ping, "curl https://ping.example/x/fail")
        self.assertIn("send --level orange --key unattended-upgrades", mail)
        self.assertIn("ask the admin space to look at it", mail)
        self.assertIn(text, (self.tmp / "mail").read_text())

    def test_healthy(self):
        ping, mail = self.run_check()
        self.assertEqual(ping, "curl https://ping.example/x")
        self.assertTrue(mail.startswith("ok --key unattended-upgrades"), mail)

    def test_without_a_ping_url(self):
        self.settings(url="")
        self.assertEqual(len(self.run_check()), 1)
        self.packages(26)
        self.assertEqual(len(self.run_check()), 1)

    def test_packages_pile_up(self):
        self.packages(25)
        self.assertTrue(self.run_check()[1].startswith("ok "))
        self.packages(26)
        self.assertProblem("26 packages pending")

    def test_a_failing_apt_is_not_all_up_to_date(self):
        self.stub("apt-get", 'echo "E: The package lists could not be parsed" >&2; exit 100')
        self.assertProblem("apt-get cannot plan an upgrade: E: The package lists could not be parsed")

    def test_the_job_stopped_running(self):
        old = time.time() - 40 * 3600
        os.utime(self.log, (old, old))
        self.assertProblem("has not written its log for 40h")
        self.log.unlink()
        self.assertProblem("does not exist")

    def test_the_last_run_failed(self):
        self.stub("systemctl", "echo exit-code")
        self.assertProblem("last result: exit-code")

    def test_a_reboot_stays_pending(self):
        flag = self.tmp / "reboot"
        flag.touch()
        self.assertTrue(self.run_check()[1].startswith("ok "))
        old = time.time() - 2 * 86400 - 60
        os.utime(flag, (old, old))
        self.assertProblem("required for 2 days")


class DockerLogRepair(unittest.TestCase):
    def test_drops_only_the_damaged_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for name in ("good", "bad"):
                (root / name).mkdir()
                (root / name / "config.v2.json").write_text(json.dumps({"Name": f"/{name}"}))
            good, bad = root / "good/good-json.log", root / "bad/bad-json.log"
            good.write_bytes(b'{"log":"a"}\n')
            bad.write_bytes(b'{"log":"1"}\n\0\0\0{"log":"2"}\n{"log":"3"}\n')
            bad.chmod(0o640)

            def run(*args):
                return subprocess.run(
                    [sys.executable, "-I", str(ROLES / "base/files/docker-log-repair"), *args],
                    env={**os.environ, "DOCKER_LOG_ROOT": tmp}, capture_output=True, text=True, timeout=30,
                ).stdout.strip()

            self.assertEqual(run("--check"), "bad: NUL bytes in bad-json.log")
            self.assertIn(b"\0", bad.read_bytes())
            self.assertEqual(run(), "bad: dropped 1 line(s) from bad-json.log")
            self.assertEqual(bad.read_bytes(), b'{"log":"1"}\n{"log":"3"}\n')
            self.assertEqual(bad.stat().st_mode & 0o777, 0o640)
            self.assertEqual(good.read_bytes(), b'{"log":"a"}\n')
            self.assertEqual(run(), "no damaged container logs")


class WifiFallback(Stubbed):
    def setUp(self):
        super().setUp()
        self.radio = self.tmp / "radio"
        self.stub("nmcli", f'[ $# = 3 ] || exec cat {self.radio}\n'
                           f'[ "$3" = on ] && echo enabled > {self.radio} || echo disabled > {self.radio}')
        self.stub("logger", "true")
        text = (ROLES / "raspberry_pi/templates/wifi-fallback.sh.j2").read_text()
        for old, new in (("{{ raspberry_pi_wired_interface }}", "eth0"), ("/sys/class/net/", f"{self.tmp}/"),
                         ("/usr/local/sbin/host-notify", f"{self.bin}/host-notify")):
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.assertNotIn("{{", text)
        (self.tmp / "eth0").mkdir()
        self.script = self.tmp / "wifi-fallback"
        self.script.write_text(text)

    def state(self, carrier, addr, radio):
        (self.tmp / "eth0/carrier").write_text(f"{carrier}\n")
        self.stub("ip", f"echo '2: eth0    inet {addr} brd 192.0.2.255 scope global eth0'" if addr else "true")
        self.radio.write_text(f"{radio}\n")
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}"}
        subprocess.run(["bash", str(self.script)], env=env, check=True, timeout=30)
        return self.radio.read_text().strip(), self.called()

    def test_the_cable_works(self):
        self.assertEqual(self.state(1, "192.0.2.5/24", "disabled"), ("disabled", []))
        radio, calls = self.state(1, "192.0.2.5/24", "enabled")
        self.assertEqual(radio, "disabled")
        self.assertTrue(calls[0].startswith("ok --key wifi-fallback"), calls)

    def test_the_cable_is_out(self):
        radio, calls = self.state(0, "", "disabled")
        self.assertEqual(radio, "enabled")
        self.assertIn("--level orange --key wifi-fallback", calls[0])
        self.assertEqual(self.state(0, "", "enabled"), ("enabled", []))

    def test_no_lease_leaves_the_radio_alone(self):
        self.assertEqual(self.state(1, "", "disabled"), ("disabled", []))
        self.assertEqual(self.state(1, "", "enabled"), ("enabled", []))


if __name__ == "__main__":
    unittest.main()
