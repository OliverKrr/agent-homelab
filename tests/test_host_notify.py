"""Tests for roles/notify/files/host-notify: what is mailed when, with and without a tracker."""

import argparse
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import sys
import tempfile
import time
import unittest
from datetime import datetime
from unittest import mock

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "roles/notify/files/host-notify"
loader = importlib.machinery.SourceFileLoader("host_notify", str(SCRIPT))
spec = importlib.util.spec_from_loader("host_notify", loader)
assert spec
URL = "https://tracker.example/"


class HostNotify(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.hn = hn = importlib.util.module_from_spec(spec)
        loader.exec_module(hn)
        hn.STATE_DIR, hn.CONF = self.tmp / "state", self.tmp / "none.json"
        hn.STATE_DIR.mkdir()
        self.sent, self.clock = [], time.time()
        hn.send_mail = lambda c, subject, text, html: self.sent.append((subject, text)) or True
        hn.schedule_flush = lambda: None
        self.patch(mock.patch.object(hn, "time", mock.Mock(wraps=time, time=lambda: self.clock)))
        self.patch(mock.patch.object(sys, "stdin", io.StringIO("log line")))
        self.tracker = self.tmp / "tracker"
        (self.tracker / "spool").mkdir(parents=True)
        self.c = {**hn.conf(), "tracker_dir": str(self.tracker), "tracker_url": URL}
        self.tick()

    def patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def tick(self, hours=0.0, alive=True):
        self.clock += hours * 3600
        (self.tracker / "alive").touch()
        os.utime(self.tracker / "alive", (self.clock, self.clock) if alive else (0, 0))

    def send(self, level="orange", key="k", after=1):
        self.hn.cmd_send(argparse.Namespace(level=level, key=key, title=f"{key} broke", impact="", action="",
                                            status="", source="t", now=False, after=after), self.c)  # fmt: skip
        self.hn.cmd_flush(self.c)

    def ok(self, key="k"):
        self.hn.cmd_ok(argparse.Namespace(key=key, note="", source=""), self.c)
        self.hn.cmd_flush(self.c)

    def events(self):
        return [json.loads(f.read_text()) for f in sorted((self.tracker / "spool").glob("*.json"))]

    def types(self):
        return [e["type"] for e in self.events()]

    def test_without_a_tracker_every_alert_is_mailed_daily(self):
        self.c["tracker_dir"] = ""
        self.send()
        self.tick(1)
        self.send()
        self.assertEqual((len(self.sent), self.events()), (1, []))
        self.tick(23.5)
        self.send()
        self.assertEqual(len(self.sent), 2)

    def test_red_is_mailed_at_once(self):
        self.send("red")
        self.assertEqual(len(self.sent), 1)
        self.assertIn(URL, self.sent[0][1])
        self.assertEqual(self.types(), ["signal", "mailed"])

    def test_orange_waits_a_day_then_mails_once(self):
        for _ in range(23):
            self.send()
            self.tick(1)
        self.assertEqual(self.sent, [])
        self.tick(0.6)
        self.send()
        self.assertEqual(len(self.sent), 1)
        for _ in range(48):
            self.tick(1)
            self.send()
        self.assertEqual(len(self.sent), 1)

    def test_a_daily_job_failing_twice_is_mailed(self):
        for n, gap in enumerate((23.99, 24.01, 24.9), 1):
            self.send(key=f"job{n}")
            self.tick(gap)
            self.send(key=f"job{n}")
            self.assertEqual(len(self.sent), n, gap)

    def test_one_shot_orange_reaches_only_the_tracker(self):
        self.send()
        self.tick(30)
        self.send(key="other")
        self.assertEqual(self.sent, [])
        self.assertEqual([e["key"] for e in self.events()], ["k", "other"])

    def test_escalation_to_red_mails(self):
        self.send()
        self.send("red")
        self.assertEqual(len(self.sent), 1)

    def test_a_dead_tracker_means_mail_as_without_one(self):
        self.tick(alive=False)
        self.send()
        self.assertEqual(len(self.sent), 1)

    def test_an_unwritable_spool_does_not_stop_a_mail(self):
        (self.tracker / "spool").rename(self.tracker / "gone")
        with contextlib.redirect_stderr(io.StringIO()):
            self.send("red")
        self.assertEqual(len(self.sent), 1)

    def test_clear_is_sent_once_even_after_the_incident_expired(self):
        self.send()
        self.tick(30)
        self.send(key="other")  # expires k
        self.ok()
        self.ok()
        self.assertEqual([e["key"] for e in self.events() if e["type"] == "clear"], ["k"])

    def test_first_miss_of_a_noisy_check_stays_quiet(self):
        self.send("red", after=2)
        self.assertEqual((self.events(), self.sent), ([], []))
        self.send("red", after=2)
        self.assertEqual(self.types(), ["signal", "mailed"])
        self.assertEqual(len(self.sent), 1)

    def test_digest_is_weekly_while_the_tracker_lives(self):
        class Day(datetime):
            day_of_month = 5  # Tuesday

            @classmethod
            def now(cls, tz=None):
                return cls(2027, 1, cls.day_of_month, 7, 2, tzinfo=tz)

        self.hn.datetime = Day
        self.send("green")
        a = argparse.Namespace(force=False)
        self.hn.cmd_digest(a, self.c)
        self.assertEqual(self.sent, [])
        Day.day_of_month = 4  # Monday
        self.hn.cmd_digest(a, self.c)
        self.hn.cmd_digest(a, self.c)
        self.assertEqual(len(self.sent), 1)
        self.assertIn(" weekly digest: 1 item(s)", self.sent[0][0])
        self.send("green")
        Day.day_of_month = 5
        self.tick(alive=False)
        self.hn.cmd_digest(a, self.c)
        self.assertIn(" daily digest", self.sent[-1][0])

    def test_tracker_down_is_mailed_on_the_second_poll_and_clears(self):
        self.tick(alive=False)
        self.hn.check_tracker(self.c)
        self.hn.cmd_flush(self.c)
        self.assertEqual(self.sent, [])
        self.hn.check_tracker(self.c)
        self.hn.cmd_flush(self.c)
        self.assertEqual(len(self.sent), 1)
        self.tick()
        self.hn.check_tracker(self.c)
        with self.hn.State() as s:
            self.assertNotIn("tracker-down", s.inc)

    def test_restart_loop_hold_and_advice(self):
        restarts = 0

        def fake(cmd, **_kw):
            out = {"list-units": "x.service loaded active running X", "show": f"Id=x.service\nNRestarts={restarts}"}
            return argparse.Namespace(stdout=out.get(cmd[1], ""))

        hold = self.tmp / "hold"
        c = {**self.c, "watch_units": ["x.service"], "restart_hold_file": str(hold), "restart_actions": {"x": "Call Sam."}}
        self.patch(mock.patch.object(self.hn.subprocess, "run", fake))

        def poll():
            nonlocal restarts
            restarts += 5
            self.hn.check_restart_loops(c)
            self.hn.cmd_flush(c)
            return len(self.sent)

        poll()  # the first look only notes the counts
        hold.touch()
        os.utime(hold, (self.clock, self.clock))
        self.assertEqual(poll(), 0)
        os.utime(hold, (self.clock - 3600, self.clock - 3600))
        self.assertEqual(poll(), 1)
        self.assertIn("Call Sam.", self.sent[0][1])

    def poll(self, checks=None, **conf):
        """One hc_poll; without checks there is no API key. Returns the URLs that were pinged."""
        hn, pinged = self.hn, []
        hn.HC_KEY, hn.HC_HEARTBEAT = self.tmp / "api-key", self.tmp / "heartbeat-url"
        hn.HC_HEARTBEAT.write_text("https://ping.example/me\n")
        if checks is not None:
            hn.HC_KEY.write_text("k")
        self.patch(mock.patch.object(hn, "hc_call", lambda *_a: {"checks": checks}))
        self.patch(mock.patch.object(hn.urllib.request, "urlopen", lambda u, **_k: pinged.append(u) or io.BytesIO()))
        hn.cmd_hc_poll(argparse.Namespace(seed=False), {**hn.conf(), **conf})
        hn.cmd_flush({**hn.conf(), **conf})
        return pinged

    def test_a_second_host_without_api_key_still_pings_its_heartbeat(self):
        self.assertEqual(self.poll(), ["https://ping.example/me"])

    def test_a_check_marked_red_says_what_to_do(self):
        late = {"status": "down", "timeout": 600, "grace": 60, "last_ping": "2026-01-01T00:00:00+00:00"}
        beat = {"name": "host-heartbeat", "status": "up", "channels": "x"}
        self.poll([beat, {**late, "name": "second-host"}, {**late, "name": "job"}], hc_red={"second-host": "Unlock it."})
        subject, text = self.sent[0]
        self.assertTrue(subject.startswith("🔴"))
        self.assertIn("🔴 second-host failed or is late (healthchecks.io)  →  Unlock it.", text)
        self.assertIn("🟠 job failed", text)

    def test_the_label_names_the_host_in_the_subject(self):
        item = {"level": "red", "key": "k", "title": "Down", "ts": self.clock}
        self.assertEqual(self.hn.compose([item], {**self.hn.conf(), "label": "attic"})[0], "🔴 Action needed · attic · Down")
        self.assertEqual(self.hn.compose([item], self.hn.conf())[0], "🔴 Action needed · Down")


if __name__ == "__main__":
    unittest.main()
