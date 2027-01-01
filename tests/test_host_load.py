"""host-load: what a minute looks like, when it alerts, and its checks of one's own. Run with `just test`."""

import contextlib
import gzip
import importlib.machinery
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("host_load", str(ROOT / "roles/host_load/files/host-load"))
host_load = importlib.util.module_from_spec(importlib.util.spec_from_loader("host_load", loader))
loader.exec_module(host_load)


def minute(**more):
    return {"t": datetime.now().astimezone().isoformat(timespec="seconds"), "load": 1.0, "mem_free": 2000, "swap": 100, "wait": {}, "cpu": 10, "disk": 0,
            "use": {"cloudflared": [3.0, 50]}, "pages": {"game": 100}, "checks": {}} | more


class Load(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        (self.dir / "conf").write_text(json.dumps({"busy": 90, "slow": 3, "keep_days": 60, "after": {"cpu": 15, "pages": 4, "check": 3}}))
        self.said = []
        for name, value in (("DIR", self.dir), ("CONF", self.dir / "conf"), ("programs", lambda: ["php 90%"])):
            p = mock.patch.object(host_load, name, value)
            p.start()
            self.addCleanup(p.stop)
        run = host_load.subprocess.run

        def real_check(command):
            with mock.patch.object(host_load.subprocess, "run", run):
                return host_load.check(command)

        self.real_check = real_check
        p = mock.patch.object(host_load.shutil, "which", lambda name: name)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(host_load.subprocess, "run", lambda argv, **k: self.said.append((argv[1], argv[argv.index("--key") + 1], k.get("input", ""))))
        p.start()
        self.addCleanup(p.stop)

    def minutes(self, *lines):
        for line in lines:
            with mock.patch.object(host_load, "measure", lambda conf, last, line=line: (line, {"at": 1})):
                host_load.record()

    def test_one_bad_minute_is_written_down_but_not_reported(self):
        self.minutes(minute(pages={"game": 9000}), minute())
        self.assertEqual(self.said, [])
        self.assertIn('"wrong":["pages"]', next(self.dir.glob("*.jsonl")).read_text())

    def test_what_lasts_is_reported_and_closed_again(self):
        self.minutes(*[minute(pages={"game": "HTTP 502"})] * 5)
        self.assertEqual([s[:2] for s in self.said], [("send", "host-load-pages")] * 2)  # host-notify bundles repeats
        self.assertIn("game (HTTP 502)", self.said[0][2])
        self.minutes(minute(), minute())
        self.assertEqual([s[:2] for s in self.said[2:]], [("ok", "host-load-pages")])

    def test_a_check_of_ones_own_alerts_by_its_exit_code(self):
        self.minutes(*[minute(checks={"queue": [0, "3 waiting"]})] * 5)
        self.assertEqual(self.said, [])
        self.minutes(*[minute(checks={"queue": [2, "900 waiting"]})] * 3)
        self.assertEqual(self.said[0][:2], ("send", "host-load-check-queue"))
        self.assertIn("queue: 900 waiting", self.said[0][2])

    def test_a_check_is_run_without_a_shell_and_never_breaks_the_record(self):
        self.assertEqual(self.real_check("echo one; touch two"), [0, "one; touch two"])
        self.assertEqual(self.real_check("false"), [1, ""])
        self.assertEqual(self.real_check("/does/not/exist"), [1, "FileNotFoundError"])

    def test_a_busy_processor_has_a_quarter_of_an_hour(self):
        self.minutes(*[minute(cpu=99)] * 14)
        self.assertEqual(self.said, [])
        self.minutes(minute(cpu=99))
        self.assertEqual(self.said[0][:2], ("send", "host-load-cpu"))

    def test_old_days_are_packed_and_then_deleted_and_can_be_read(self):
        yesterday = datetime.now().astimezone() - timedelta(days=1)
        (self.dir / f"{yesterday:%Y-%m-%d}.jsonl").write_text(json.dumps(minute(t=yesterday.isoformat(timespec="seconds"), cpu=77)) + "\n{cut off")
        (self.dir / "2020-01-01.jsonl.gz").write_bytes(gzip.compress(b"{}\n"))
        self.minutes(minute())
        self.assertEqual(sorted(f.suffix for f in self.dir.glob("*.jsonl*")), [".gz", ".jsonl"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(sys, "argv", ["host-load", "worst"]):
            host_load.main()
        self.assertIn("77", out.getvalue())

    def test_without_the_notify_role_the_record_is_still_written(self):
        with mock.patch.object(host_load.shutil, "which", lambda name: None):
            self.minutes(*[minute(cpu=99)] * 20)
        self.assertEqual(self.said, [])
        self.assertIn('"wrong":["cpu"]', next(self.dir.glob("*.jsonl")).read_text())

    def test_no_command_line_is_read(self):
        self.assertNotIn("cmdline", (ROOT / "roles/host_load/files/host-load").read_text())


if __name__ == "__main__":
    unittest.main()
