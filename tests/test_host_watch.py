"""Tests for roles/host_watch/files/host-watch: what is reported, and what a deploy may accept."""

import importlib.machinery
import importlib.util
import ipaddress
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "roles/host_watch/files/host-watch"
loader = importlib.machinery.SourceFileLoader("host_watch", str(SCRIPT))
spec = importlib.util.spec_from_loader("host_watch", loader)
assert spec


class HostWatch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.hw = hw = importlib.util.module_from_spec(spec)
        loader.exec_module(hw)
        hw.STATE = pathlib.Path(tmp.name)
        self.host = {cat: {} for cat in hw.SNAPSHOT}  # the pretend host
        self.programs, self.temp, self.strangers, self.packaged = set(), set(), {}, {}
        self.sent = {}
        self.real_snapshot = hw.snapshot
        hw.snapshot = lambda fresh=False: {c: dict(v) for c, v in self.host.items()}
        hw.processes = lambda: (set(self.programs), set(self.temp))
        hw.logins = lambda since: dict(self.strangers)
        hw.shipped = lambda: self.packaged
        hw.config = lambda: {"admin_hint": "the admin", "workshop_users": [], "trusted_networks": []}
        hw.notify = lambda key, lines, *rest: self.sent.__setitem__(key.split(":")[1], lines)
        hw.cmd_accept("first", deploy=True)

    def check(self):
        """The categories with something to report."""
        self.sent.clear()
        self.hw.cmd_check()
        return {k: v for k, v in self.sent.items() if v}

    def test_quiet_when_nothing_changed(self):
        self.assertEqual(self.check(), {})

    def test_new_key_is_reported_until_accepted(self):
        self.host["access"]["/root/.ssh/authorized_keys"] = "a" * 32
        for _ in range(2):
            self.assertEqual(self.check(), {"access": ["new: /root/.ssh/authorized_keys"]})
        self.hw.cmd_accept("mine", deploy=False)
        self.assertEqual(self.check(), {})
        self.assertIn('"mine"', (self.hw.STATE / "accepted.log").read_text().splitlines()[-1])

    def test_removed_sudoers_file_is_reported_but_a_removed_unit_is_not(self):
        self.host["accounts"]["/etc/sudoers.d/x"] = self.host["autostart"]["/etc/cron.d/x"] = "a" * 32
        self.hw.cmd_accept("setup", deploy=False)
        self.host["accounts"], self.host["autostart"] = {}, {}
        self.assertEqual(self.check(), {"accounts": ["gone: /etc/sudoers.d/x"]})

    def test_packaged_config_is_explained_only_with_the_packages_content(self):
        self.packaged["/etc/pam.d/sshd"] = "b" * 32
        self.host["access"]["/etc/pam.d/sshd"] = "b" * 32
        self.assertEqual(self.check(), {})
        self.host["access"]["/etc/pam.d/sshd"] = "c" * 32
        self.assertIn("access", self.check())

    def test_unreadable_file_is_reported(self):
        self.host["access"]["/etc/pam.d/odd"] = None
        self.assertIn("access", self.check())

    def test_deploy_accepts_its_own_changes_only(self):
        self.host["accounts"]["login user mallory"] = "uid 0, /bin/sh"
        self.host["autostart"]["/etc/cron.d/known"] = "a" * 32
        self.hw.cmd_accept("base", deploy=False)
        self.host["access"]["/home/x/.ssh/authorized_keys"] = "a" * 32
        self.host["autostart"]["/etc/cron.d/known"] = "b" * 32  # changed by a stranger
        self.hw.cmd_deploying()
        self.host["autostart"]["/etc/cron.d/new"] = "c" * 32  # installed by the deploy
        self.hw.cmd_accept("deploy", deploy=True)
        self.assertEqual(
            self.check(),
            {"access": ["new: /home/x/.ssh/authorized_keys"], "autostart": ["changed: /etc/cron.d/known"]},
        )
        self.assertNotIn("authorized_keys", (self.hw.STATE / "accepted.log").read_text())

    def test_quiet_during_a_deploy_and_loud_after_a_failed_one(self):
        self.hw.cmd_deploying()
        self.host["autostart"]["/etc/cron.d/half"] = "c" * 32
        self.assertEqual(self.check(), {})
        os.utime(self.hw.STATE / "deploying", (0, 0))
        self.assertIn("autostart", self.check())

    def test_deploy_without_a_look_before_it_accepts_nothing(self):
        self.host["accounts"]["login user mallory"] = "uid 0, /bin/sh"
        with self.assertRaises(SystemExit):
            self.hw.cmd_accept("deploy", deploy=True)
        self.assertIn("accounts", self.check())

    def test_a_list_that_did_not_finish_keeps_the_known_one(self):
        def too_slow(*_a, **_k):
            raise subprocess.TimeoutExpired("find", 280)

        self.hw.SNAPSHOT = {cat: (lambda c=cat, **_k: dict(self.host[c])) for cat in self.host}
        self.hw.snapshot = self.real_snapshot
        self.host["suid"]["/usr/bin/su"] = "root:root 4755"
        self.host["listeners"]["sshd on port 22"] = "reachable from the network"
        self.hw.cmd_accept("base", deploy=False)
        self.hw.SNAPSHOT |= {"suid": too_slow, "listeners": too_slow}
        self.hw.cmd_deploying()
        self.hw.cmd_accept("deploy", deploy=True)
        base = self.hw.load("baseline.json", {})
        self.assertEqual(base["suid"], self.host["suid"])
        self.assertEqual(base["listeners"], self.host["listeners"])
        self.assertEqual(self.check(), {})
        (self.hw.STATE / "baseline.json").unlink()
        with self.assertRaises(SystemExit):
            self.hw.cmd_accept("first", deploy=True)

    def test_run_tells_too_slow_from_missing(self):
        self.assertEqual(self.hw.run("sleep", "5", timeout=0.1), "")
        self.assertEqual(self.hw.run("no-such-program", must_finish=True), "")
        with self.assertRaises(subprocess.TimeoutExpired):
            self.hw.run("sleep", "5", timeout=0.1, must_finish=True)

    def test_short_lived_things_need_two_looks(self):
        self.host["containers"]["tmp1"] = "alpine; no extra rights"
        self.programs, self.temp = {"web: /bin/sh"}, {"/tmp/x in user www-data"}
        self.assertEqual(self.check(), {})
        self.hw.cmd_show()  # looking by hand does not count as a look
        self.assertEqual(set(self.check()), {"containers", "programs", "tempexec"})

    def test_state_of_an_older_version_is_read(self):
        self.hw.save("last.json", {"programs": [], "temp": [], "at": 0})
        self.host["containers"]["new"] = "alpine; no extra rights"
        self.assertEqual(self.check(), {})
        self.assertIn("containers", self.check())

    def test_strange_login_stays_after_a_deploy(self):
        self.strangers = {"root from 203.0.113.5": "publickey, now"}
        self.check()
        self.strangers = {}
        self.hw.cmd_deploying()
        self.hw.cmd_accept("deploy", deploy=True)
        self.assertIn("logins", self.check())
        self.hw.cmd_accept("me, on holiday", deploy=False)
        self.assertEqual(self.check(), {})

    def test_logins_by_network(self):
        log = (
            "2026-01-01T10:00:00+0000 h sshd[1]: Accepted publickey for admin from 192.168.1.7 port 5 ssh2\n"
            "2026-01-01T10:00:00+0000 h sshd[1]: Accepted password for admin from 203.0.113.5 port 5 ssh2\n"
            "2026-01-01T10:00:00+0000 h sshd[1]: Failed password for root from 203.0.113.9 port 5 ssh2\n"
            "2026-01-01T10:00:00+0000 h sshd[1]: Accepted publickey for admin from fe80::1%eth0 port 5 ssh2\n"
        )
        found = self.hw.strange_logins(log, [ipaddress.ip_network("192.168.1.0/24")])
        self.assertEqual(list(found), ["admin from 203.0.113.5", "admin from fe80::1%eth0"])

    def test_package_differences_can_be_accepted(self):
        lines = "??5??????   /usr/bin/ls\n??5?????? c /etc/x.conf\nmissing     /usr/share/doc/x\n"
        self.hw.run = lambda *cmd, **kw: lines
        self.hw.cmd_packages()
        self.assertEqual(self.sent["packages"], ["??5??????   /usr/bin/ls"])
        self.hw.cmd_accept("rebuilt it", deploy=False)
        self.hw.cmd_packages()
        self.assertEqual(self.sent["packages"], [])


if __name__ == "__main__":
    unittest.main()
