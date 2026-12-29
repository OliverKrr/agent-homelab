"""Tests for the monitoring role's scripts, with docker, systemctl and host-notify stubbed."""

import os
import pathlib
import subprocess
import tempfile
import time
import unittest

FILES = pathlib.Path(__file__).resolve().parent.parent / "roles/monitoring/files"
MB = 1048576


class Sandbox(unittest.TestCase):
    script = ""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        (self.tmp / "bin").mkdir()
        self.calls_file = self.tmp / "calls"
        self.stub("host-notify", f'echo "notify $*" >> {self.calls_file}; [ "$1" = ok ] || cat > {self.tmp}/mail')
        self.stub("free", "echo mem")

    def stub(self, name, body):
        p = self.tmp / "bin" / name
        p.write_text(f"#!/bin/bash\n{body}\n")
        p.chmod(0o755)

    def conf(self, **settings):
        base = {"PATH": f"{self.tmp}/bin:$PATH", "LOG": self.tmp / "log", "STATE": self.tmp / "state", **settings}
        (self.tmp / "conf").write_text("".join(f'{k}="{v}"\n' for k, v in base.items()))

    def run_script(self, *args):
        """Runs it and returns what it did: the restarts and mails, in order."""
        self.calls_file.write_text("")
        var = self.script.upper().replace("-", "_") + "_CONF"
        env = {**os.environ, var: str(self.tmp / "conf")}
        r = subprocess.run(["bash", str(FILES / self.script), *args], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.out = r.stdout
        return self.calls_file.read_text().splitlines()


class RestartUnhealthy(Sandbox):
    script = "restart-unhealthy"

    def setUp(self):
        super().setUp()
        self.conf()
        self.stub(
            "docker",
            f"""cd {self.tmp}
case "$1" in
  ps) [ ! -e dead ] || exit 1
      case "$*" in *health=unhealthy*) cat unhealthy ;; *" -a "*) cat running stopped ;; *) cat running ;; esac ;;
  restart) echo "restart $2" >> calls; ! grep -qx "$2" broken ;;
esac""",
        )
        self.state()

    def state(self, unhealthy="", running="", stopped="", broken=""):
        for name, value in (("unhealthy", unhealthy), ("running", running), ("stopped", stopped), ("broken", broken)):
            (self.tmp / name).write_text("".join(f"{c}\n" for c in value.split()))

    def test_all_healthy_clears(self):
        self.state(running="web db")
        self.assertEqual(self.run_script(), ["notify ok --key containers-unhealthy --source restart-unhealthy"])

    def test_a_working_restart_is_green(self):
        self.state(unhealthy="web", running="web db")
        restart, mail = self.run_script()
        self.assertEqual(restart, "restart web")
        self.assertIn("--level green", mail)
        self.assertIn("Restarted unhealthy container(s): web", mail)

    def test_a_failed_restart_stays_open_until_the_container_runs(self):
        self.state(unhealthy="web db", running="web db", broken="web")
        calls = self.run_script()
        self.assertEqual(calls[:2], ["restart web", "restart db"])
        self.assertIn("--level orange", calls[2])
        self.assertIn("Restart failed for unhealthy container(s): web ", calls[2])
        self.assertIn("Restarted unhealthy container(s): db", calls[3])
        self.state(running="db", stopped="web")
        self.assertEqual(self.run_script(), [])
        self.state(running="db web")
        self.assertIn("notify ok", self.run_script()[0])

    def test_a_removed_container_does_not_keep_the_alert_open(self):
        self.state(unhealthy="web", running="web", broken="web")
        self.run_script()
        self.state(running="db")
        self.assertIn("notify ok", self.run_script()[0])

    def test_an_unrelated_stopped_container_does_not_matter(self):
        self.state(running="db", stopped="one-shot")
        self.assertIn("notify ok", self.run_script()[0])

    def test_a_storm_restarts_nothing(self):
        self.state(unhealthy="a b c", running="a b c")
        (mail,) = self.run_script()
        self.assertIn("3 containers unhealthy at once: a, b, c", mail)

    def test_no_all_clear_when_docker_does_not_answer(self):
        (self.tmp / "dead").touch()
        self.assertEqual(self.run_script(), [])

    def test_only_the_named_project(self):
        self.conf(PROJECT="shop")
        self.stub("docker", f'echo "$*" >> {self.tmp}/args')
        self.run_script()
        self.assertIn("label=com.docker.compose.project=shop", (self.tmp / "args").read_text())


class MemoryReset(Sandbox):
    script = "claude-memory-reset"

    def setUp(self):
        super().setUp()
        t = self.tmp
        self.conf(AGENTS=t / "agents", BROWSERS=t / "browsers", PROC=t / "proc", CGROUP=t / "cg")
        (t / "agents").mkdir()
        (t / "agents" / "demo").write_text("# comment\nbig ann big.service required /w/big - 9222\nsmall ann small.service required /w/small - -\n")
        (t / "browsers").write_text("desk ann 9222 19222 user\nhidden bob 9223 19223\n")
        for unit, mib in (("big.service", 500), ("small.service", 100), ("chromium-desk", 300), ("chromium-hidden", 50)):
            cg = t / "cg" / unit
            cg.mkdir(parents=True)
            (cg / "memory.stat").write_text(f"file 9\nanon {mib * MB}\n")
            (cg / "cpu.stat").write_text("usage_usec 5000000\n")
        for pid, cfg in (("1", "/other"), ("2", "")):
            (t / "proc" / pid).mkdir(parents=True)
            (t / "proc" / pid / "environ").write_text(f"A=b\0CLAUDE_CONFIG_DIR={t}{cfg}\0" if cfg else "A=b\0")
        self.stub(
            "systemctl",
            f"""unit=${{*: -1}}
case "$*" in
  *ControlGroup*) echo "/$unit" ;;
  *MainPID*) [ "$unit" = big.service ] && echo 1 || echo 2 ;;
  *is-active*) case "$unit" in chromium-desk) [ "$1 $2 $3" = "--user -M ann@" ] ;; *) [ "$1" != --user ] ;; esac ;;
  *) echo "$*" >> {self.calls_file} ;;
esac""",
        )
        self.stub("getent", f"echo x:x:1:1::{t}/home:/bin/sh")
        # like the real one: refuses what is no port, and knows the traffic per port
        self.stub("ss", f"""args=$*; port=${{args##*:}}; port=${{port% )}}
[[ $port =~ ^[0-9]+$ ]] || {{ echo "Error: \\"$port\\" does not look like a port." >&2; exit 1; }}
cat {t}/ss-$port 2>/dev/null; true""")
        self.stub("sleep", ":")
        self.short(True)

    def short(self, yes):
        self.stub("memory-short", 'echo "swap 99% full"' if yes else "exit 1")

    def transcript(self, cfg, slug, age_min=0):
        d = self.tmp / cfg / "projects" / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / "s.jsonl").write_text("{}")
        t = time.time() - age_min * 60
        os.utime(d / "s.jsonl", (t, t))

    def test_nightly_resets_every_idle_unit(self):
        self.assertEqual(
            self.run_script("nightly"),
            ["restart big.service", "restart small.service", "--user -M ann@ stop chromium-desk", "stop chromium-hidden"],
        )

    def test_a_busy_server_and_its_browser_are_left_alone(self):
        self.transcript("other", "-w-big")  # the directory of the running process, not ~/.claude
        self.assertEqual(self.run_script("nightly"), ["restart small.service", "stop chromium-hidden"])

    def test_old_transcripts_and_the_default_directory(self):
        self.transcript("other", "-w-big", age_min=45)
        self.transcript("home/.claude", "-w-small")
        self.assertNotIn("restart small.service", self.run_script("nightly"))
        self.assertIn("restart big.service", self.calls_file.read_text())

    def test_guard_takes_the_largest_and_then_the_next(self):
        calls = self.run_script("guard")
        self.assertEqual(calls[0], "restart big.service")
        self.assertIn("--level green --key memory-guard", calls[1])
        self.assertIn("Why: swap 99% full.", (self.tmp / "mail").read_text())
        self.assertEqual(self.run_script("guard"), ["--user -M ann@ stop chromium-desk"])  # no second mail

    def keep_open(self, *open_pids):
        t = self.tmp
        self.conf(AGENTS=t / "agents", BROWSERS=t / "browsers", PROC=t / "proc", CGROUP=t / "cg", KEEP_OPEN=1)
        self.stub("pgrep", f'case " {" ".join(open_pids)} " in *" $2 "*) echo 99 ;; *) exit 1 ;; esac')

    def test_nightly_keeps_a_server_with_an_open_session(self):
        self.keep_open("1")
        calls = self.run_script("nightly")
        self.assertNotIn("restart big.service", calls)
        self.assertIn("restart small.service", calls)
        self.assertIn("--user -M ann@ stop chromium-desk", calls)  # its browser is idle all the same

    def test_guard_takes_an_open_session_only_when_nothing_else_is_left(self):
        self.keep_open("1", "2")
        first = [self.run_script("guard")[0] for _ in range(3)]
        self.assertEqual(first, ["--user -M ann@ stop chromium-desk", "stop chromium-hidden", "restart big.service"])

    def test_status_names_an_open_session(self):
        self.keep_open("1")
        self.assertEqual(self.run_script("status"), [])
        self.assertRegex(self.out, r"big.service +big +500 +yes, session open")

    def test_guard_does_nothing_without_a_shortage(self):
        self.short(False)
        self.assertEqual(self.run_script("guard"), [])

    def test_an_unused_browser_closes_and_a_used_one_stays(self):
        self.assertEqual(self.run_script("browser-idle"), [])
        old = int(time.time()) - 1900
        for unit, received in (("chromium-desk", 0), ("chromium-hidden", 7)):
            (self.tmp / "state" / f"browser-{unit}").write_text(f"{old} {received} 5000 {old}\n")
        self.assertEqual(self.run_script("browser-idle"), ["--user -M ann@ stop chromium-desk"])

    def test_a_browser_with_traffic_stays(self):
        old = int(time.time()) - 1900
        for unit, port in (("chromium-desk", 19222), ("chromium-hidden", 19223)):
            (self.tmp / f"ss-{port}").write_text("0 0 a b bytes_sent:9 bytes_received:40\n0 0 a c bytes_received:2\n")
            (self.tmp / "state").mkdir(exist_ok=True)
            (self.tmp / "state" / f"browser-{unit}").write_text(f"{old} 41 5000 {old}\n")
        self.assertEqual(self.run_script("browser-idle"), [])
        self.assertIn(" 42 5000 ", (self.tmp / "state" / "browser-chromium-desk").read_text())

    def test_status_changes_nothing(self):
        self.assertEqual(self.run_script("status"), [])
        self.assertRegex(self.out, r"chromium-desk +desk's browser +300 +yes")


if __name__ == "__main__":
    unittest.main()
