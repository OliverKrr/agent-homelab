"""Tests for the cve_watch role's scripts against a fake docker, trivy, curl, claude and host-notify.

They need Linux (GNU date and awk, flock) with bash, jq and PyYAML; elsewhere they are skipped. On a Mac:
    docker run --rm -v "$PWD:/repo" -w /repo debian:13 sh -c \
        'apt-get -qq update && apt-get -qq install -y jq python3-yaml >/dev/null && python3 -m unittest tests.test_cve_watch'
"""

import datetime
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any

FILES = Path(__file__).resolve().parent.parent / "roles/cve_watch/files"

# One program plays every external command, by the name it is called with. World: $0/../world.json.
FAKE = r"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

me, args = Path(sys.argv[0]).name, sys.argv[1:]
world_file = Path(sys.argv[0]).absolute().parent.parent / "world.json"
world = json.loads(world_file.read_text())


def save():
    world_file.write_text(json.dumps(world))


def log(kind, value):
    world.setdefault(kind, []).append(value)
    save()


def option(name, default=""):
    return args[args.index(name) + 1] if name in args else default


def image(ref):
    return ref if ref in world["images"] else world["tags"].get(ref)


def docker():
    images, containers = world["images"], world["containers"]
    if args[0] == "ps":
        found = list(containers.items())
        for a in args:
            if a.startswith("label=com.docker.compose.service="):
                found = [(n, c) for n, c in found if c["service"] == a.rsplit("=", 1)[1]]
        if "-q" in args:
            print("\n".join(n for n, c in found if c["service"]))
        elif option("--format") == "{{.Names}}":
            print("\n".join(n for n, _ in found))
    elif args[0] == "inspect":
        fmt, c = option("-f"), containers[args[-1]]
        if "compose.service" in fmt:
            print(c["service"])
        elif "config_files" in fmt:
            print(world["compose_file"])
        elif "compose.project" in fmt:
            print("stack")
        elif fmt == "{{.Config.Image}}":
            print(c["ref"])
        elif fmt == "{{.Image}}":
            print(c["image"])
        elif "RestartCount" in fmt:
            print("running 0")
        elif "State.Status" in fmt:
            print("running", images[c["image"]].get("health", "healthy"))
    elif args[:2] == ["image", "inspect"]:
        i = image(args[-1])
        if not i:
            sys.exit(1)
        fmt = option("-f")
        print(i if "Id" in fmt else images[i]["digest"] if "RepoDigests" in fmt else "2026-01-01T00:00:00Z")
    elif args[0] == "pull":
        if args[-1] not in world["registry"]:
            sys.exit(1)
        world["tags"][args[-1]] = world["registry"][args[-1]]
        log("pulled", args[-1])
    elif args[0] == "tag":
        world["tags"][args[2]] = image(args[1])
        save()
    elif args[0] == "run":
        print(images[args[args.index("sh") + 1]].get("version", ""))
    elif args[0] == "exec":
        print(images[containers[args[1]]["image"]].get("version", ""))
    elif args[:2] == ["compose", "up"]:
        for c in containers.values():
            if c["service"] == args[-1]:
                c["image"] = world["tags"][c["ref"]]
        log("ups", args[-1])
    elif args[:2] == ["compose", "build"]:
        world["tags"].update(world["builds"])
        log("built", args[-1])
    elif args[:2] == ["compose", "config"]:
        sys.exit("the rendered config holds the stack's secrets: never ask for it")


def curl():
    ref = args[-1]
    if "hub.docker.com" not in ref or ref not in world["hub"]:
        sys.exit(22)
    print(json.dumps(world["hub"][ref]))


def trivy():
    found = world["images"].get(args[-1], world).get("cves", [])
    print(json.dumps({"Results": [{"Class": world.get("kind", "os-pkgs"), "Target": world.get("target", ""), "Vulnerabilities": [
        {"Severity": s, "VulnerabilityID": i, "PkgName": p, "InstalledVersion": "1", "FixedVersion": "2",
         "Title": "a title"} for s, i, p in found]}]}))


def claude():
    if args == ["--version"]:
        return print("2.0.0 (Claude Code)")
    world.setdefault("claude_args", args)
    world["prompt"] = sys.stdin.read()
    save()
    print(json.dumps({"type": "result", "result": world["answer"]}))
    sys.exit(world.get("claude_exit", 0))


def host_notify():
    if args[0] == "send":
        log("mails", {"level": option("--level"), "key": option("--key"), "title": option("--title"),
                      "text": sys.stdin.read()})


def runuser():
    os.execvp(args[3], args[3:])  # runuser -u USER -- COMMAND...


def getent():
    print("x:x:1:1::/tmp:/bin/sh")


def uname():
    print({"-r": world.get("kernel", "6.12.70+deb13-amd64")}.get(args[0], "Linux"))


def dpkg_query():
    installed = world.get("installed", {})
    if args[-1] == "linux-image-*":
        print("ii  linux-image-6.12.70+deb13-amd64\nii  linux-image-amd64\nun  linux-image-cloud-amd64")
    elif args[-1] in installed:
        print("ii " + installed[args[-1]])
    else:
        sys.exit(1)


def apt_cache():
    print(f"{args[-1]}:\n  Installed: x\n  Candidate: " + world.get("offered", {}).get(args[-1], "(none)"))


def hook():
    log("followed", args)


def systemd_run():
    log("started", args[-1].rsplit("/", 1)[1])


globals().get(me.replace("-", "_"), lambda: None)()
"""
NAMES = ["docker", "curl", "trivy", "claude", "host-notify", "runuser", "getent", "systemd-run", "systemctl",
         "chown", "npm", "sleep", "uname", "dpkg-query", "apt-cache", "hook"]  # fmt: skip
HUB = "https://hub.docker.com/v2/namespaces/library/repositories/{}/tags/{}"
APPLY = 'Fine.\n```json\n{"decision": "apply", "fix_confirmed": true, "fixed_ids": ["CVE-1", "CVE-9"], "reason": "ok"}\n```'
HOLD = APPLY.replace('"apply"', '"hold"')


def pushed(hours: int) -> str:
    return (
        datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=hours)
    ).isoformat()


@unittest.skipUnless(
    sys.platform == "linux" and shutil.which("jq"), "needs Linux with jq"
)
class CveWatch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for d in ("bin", "conf", "state", "cache", "stack"):
            (self.dir / d).mkdir()
        for name in NAMES:
            (self.dir / "bin" / name).write_text(FAKE)
            (self.dir / "bin" / name).chmod(0o755)
        self.compose = self.dir / "stack/docker-compose.yml"
        self.compose.write_text(
            "services:\n"
            "  web: {image: 'nginx:stable', environment: {KEY: '${SECRET}'}, ports: !override ['80:80']}\n"
            "  app: {build: {context: ./app}}\n"
            "  other: {image: ghcr.io/you/other:1}\n"
        )
        (self.dir / "stack/app").mkdir()
        (self.dir / "stack/app/Dockerfile").write_text(
            "FROM --platform=linux/arm64 python:3-slim AS build\nRUN true\nFROM build AS mid\nFROM scratch\nFROM python:3-slim\n"
        )
        (self.dir / "conf/claude-token").write_text("token\n")
        self.configure()
        self.world: dict[str, Any] = {
            "compose_file": str(self.compose),
            "images": {
                "sha256:web1": {
                    "digest": "nginx@sha256:d1",
                    "version": "nginx/1.0",
                    "cves": [["HIGH", "CVE-1", "ssl"]],
                },
                "sha256:web2": {"digest": "nginx@sha256:d2", "version": "nginx/1.1"},
                "sha256:app1": {"digest": "", "cves": [["HIGH", "CVE-2", "libc"]]},
                "sha256:app2": {"digest": ""},
                "sha256:py": {"digest": "python@sha256:dp"},
                "sha256:other": {"digest": "", "cves": [["HIGH", "CVE-3", "zlib"]]},
            },
            "tags": {"nginx:stable": "sha256:web1", "stack-app": "sha256:app1"},
            "registry": {"nginx:stable": "sha256:web2", "python:3-slim": "sha256:py"},
            "builds": {"stack-app": "sha256:app2"},
            "hub": {
                HUB.format("nginx", "stable"): {
                    "digest": "sha256:d2",
                    "tag_last_pushed": pushed(30),
                },
                HUB.format("python", "3-slim"): {
                    "digest": "sha256:dp",
                    "tag_last_pushed": pushed(30),
                },
            },
            "containers": {
                "stack-web-1": {
                    "service": "web",
                    "ref": "nginx:stable",
                    "image": "sha256:web1",
                },
                "stack-app-1": {
                    "service": "app",
                    "ref": "stack-app",
                    "image": "sha256:app1",
                },
                "stack-other-1": {
                    "service": "other",
                    "ref": "ghcr.io/you/other:1",
                    "image": "sha256:other",
                },
            },
            "answer": APPLY,
        }

    def configure(self, **changes: str):
        conf = {
            "STACK_DIR": str(self.dir / "stack"), "DIGEST_AT": "never", "BRIEFING": "on", "CLAUDE_USER": "cvewatch",
            "CLAUDE_BIN": str(self.dir / "bin/claude"), "CLAUDE_CHANNEL": "stable", "CLAUDE_MODEL": "opus",
            "AUTOFIX": "on", "AUTOFIX_MIN_AGE_H": "24", "AUTOFIX_SKIP": "", "PAUSE_UNITS": "",
            "TOKEN_FILE": str(self.dir / "conf/claude-token"), "DECIDER_DIR": "", "DECIDER_ALIVE": "", "CHANGE_LOCK": "", "RUN_HOOK": "", "SWAPPED_HOOK": "",
            **changes,
        }  # fmt: skip
        (self.dir / "conf/cve-watch.conf").write_text(
            "".join(f"{k}='{v}'\n" for k, v in conf.items())
        )

    def run_script(self, name: str, *args: str) -> str:
        (self.dir / "world.json").write_text(json.dumps(self.world))
        env = {
            "HOME": "/", "LANG": "C.UTF-8",
            "CVE_WATCH_PATH": f"{self.dir}/bin:{os.environ['PATH']}",
            "CVE_WATCH_LIB": str(FILES / "cve-lib.sh"), "CVE_WATCH_CONF_DIR": str(self.dir / "conf"),
            "CVE_WATCH_STATE": str(self.dir / "state"), "CVE_WATCH_CACHE": str(self.dir / "cache"),
            "CVE_WATCH_HEALTH_TRIES": "2", "CVE_WATCH_LOCK_WAIT": "1", "PATH": "/usr/bin:/bin",
        }  # fmt: skip
        done = subprocess.run(
            ["bash", str(FILES / f"{name}.sh"), *args],
            check=False,
            env=env,
            capture_output=True,
            text=True,
        )
        self.code = done.returncode
        self.world = json.loads((self.dir / "world.json").read_text())
        self.assertNotIn("secrets", done.stdout + done.stderr)
        return done.stdout + done.stderr

    def scan(self):
        self.run_script("cve-scan")
        self.world["mails"] = []

    def running(self, service: str) -> str:
        return next(
            c["image"]
            for c in self.world["containers"].values()
            if c["service"] == service
        )

    def assert_kept(self, out: str):
        """The old image runs, and is back under the tag, so nothing else picks up the new one."""
        self.assertEqual(self.running("web"), "sha256:web1", out)
        self.assertEqual(self.world["tags"]["nginx:stable"], "sha256:web1", out)

    # ---------------------------------------------------------------- the service list
    def test_services_come_from_the_files_as_written(self):
        out = subprocess.run(
            ["/usr/bin/python3", FILES / "compose-services.py", self.compose],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            out.stdout.splitlines(),
            [
                "web\tpulled\t-",
                f"app\tbuilt\t{self.dir}/stack/app/Dockerfile",
                "other\tpulled\t-",
            ],
        )

    # ---------------------------------------------------------------- scan
    def test_scan_mails_a_finding_once_and_starts_the_fix(self):
        out = self.run_script("cve-scan")
        self.assertIn("ok: 3 open, 3 new", out)
        mail = self.world["mails"][0]
        self.assertEqual(mail["level"], "green")
        self.assertIn(
            "automatic: cve-autofix", mail["text"].split("CVE-1")[1].split("CVE-2")[0]
        )
        self.assertIn("pull the image again", mail["text"].split("CVE-3")[1])
        self.assertEqual(self.world["started"], ["cve-autofix"])
        self.assertIn("ok: 3 open, 0 new", self.run_script("cve-scan"))
        self.assertEqual(len(self.world["mails"]), 1)

    def test_scan_without_mail_leaves_findings_new(self):
        self.run_script("cve-scan", "--no-mail")
        self.assertNotIn("mails", self.world)
        self.assertNotIn("started", self.world)
        self.assertIn("3 new", self.run_script("cve-scan"))

    def test_critical_finding_starts_the_briefing(self):
        self.world["images"]["sha256:web1"]["cves"] = [["CRITICAL", "CVE-1", "ssl"]]
        self.run_script("cve-scan")
        self.assertEqual(self.world["mails"][0]["level"], "orange")
        self.assertEqual(self.world["started"], ["cve-briefing", "cve-autofix"])

    def test_scan_only_without_a_stack(self):
        self.configure(STACK_DIR="", AUTOFIX="off", BRIEFING="off")
        self.assertIn("ok: 3 open", self.run_script("cve-scan"))
        self.assertNotIn("started", self.world)

    def test_scan_covers_extra_binaries(self):
        tool = self.dir / "tool"
        tool.write_text("")
        (self.dir / "conf/binaries.tsv").write_text(
            f"tool\t{tool}\tbump tool_version\n"
        )
        self.world["cves"] = [["HIGH", "CVE-7", "golang.org/x/net"]]
        self.run_script("cve-scan")
        self.assertIn("fix: bump tool_version", self.world["mails"][0]["text"])

    def accept(self, *rows: tuple[str, ...]):
        (self.dir / "conf/accepted.tsv").write_text(
            "".join("\t".join(r) + "\n" for r in rows)
        )

    def test_accepted_findings_are_neither_mailed_nor_counted(self):
        self.world["target"] = "usr/local/bin/gosu"
        self.accept(
            ("nginx:*", "usr/local/bin/gosu", "*", "2999-01-01", "only starts it")
        )
        out = self.run_script("cve-scan", "--digest")
        self.assertIn("ok: 2 open, 2 new", out)
        self.assertNotIn("CVE-1", self.world["mails"][0]["text"])
        self.assertIn(
            "1x nginx:* usr/local/bin/gosu *, until 2999-01-01: only starts it",
            self.world["mails"][1]["text"],
        )
        self.assertIn("CVE-1", (self.dir / "state/accepted-findings.tsv").read_text())

    def test_an_accepted_finding_elsewhere_or_after_its_end_counts(self):
        self.world["target"] = "usr/bin/server"
        self.accept(
            ("nginx:*", "usr/local/bin/gosu", "*", "2999-01-01", "another file"),
            ("nginx:*", "*", "*", "2020-01-01", "over"),
        )
        self.assertIn("ok: 3 open", self.run_script("cve-scan", "--digest"))
        self.assertIn("over EXPIRED", self.world["mails"][1]["text"])
        self.assertIn(
            "another file (matches nothing now", self.world["mails"][1]["text"]
        )

    # ---------------------------------------------------------------- the host itself
    def host_open(self) -> list[list[str]]:
        return [
            r.split("\t")
            for r in (self.dir / "state/host-open.tsv").read_text().splitlines()
        ]

    def follow(self, ready: str = "-", fixed: str = "6.12.80", package: str = "kernel"):
        row = ["2026-01-01", "CVE-K", "HIGH", package, fixed, "https://x", ready]
        (self.dir / "state/host-open.tsv").write_text("\t".join(row) + "\n")

    def test_a_kernel_advisory_stays_open_until_the_kernel_runs(self):
        self.scan()
        self.brief({"id": "CVE-K", "component": "kernel", "severity": "high", "affected": True,
                    "host_package": "kernel", "fixed_version": "6.12.80", "source": "https://x"})  # fmt: skip
        self.assertEqual([m["level"] for m in self.world["mails"]], ["green"])
        self.assertEqual(
            self.host_open()[0][1:],
            ["CVE-K", "HIGH", "kernel", "6.12.80", "https://x", "-"],
        )
        self.assertIn("1 open, 0 closed, 0 late", self.run_script("cve-scan"))
        self.world["offered"] = {
            "linux-image-amd64": "1:6.12.80-1"
        }  # there, but the old one still runs
        self.assertIn("1 open, 0 closed, 0 late", self.run_script("cve-scan"))
        self.assertEqual(self.host_open()[0][6], str(datetime.date.today()))
        self.world["kernel"] = "6.12.80+deb13-amd64"
        self.assertIn("0 open, 1 closed", self.run_script("cve-scan"))
        self.assertEqual(self.host_open(), [])
        self.assertIn("Fixed on the host", self.world["mails"][-1]["title"])

    def test_an_update_that_is_not_taken_is_an_alert(self):
        self.follow(ready="2026-01-02")
        self.world["offered"] = {"linux-image-amd64": "6.12.80-1"}
        self.assertIn("1 late", self.run_script("cve-scan"))
        self.assertIn(
            ("orange", "cve-host-late"),
            [(m["level"], m["key"]) for m in self.world["mails"]],
        )

    def test_a_package_is_compared_by_the_distributions_version(self):
        self.follow(package="openssh-server", fixed="1:10.0p1-7+deb13u3")
        self.world["installed"] = {"openssh-server": "1:10.0p1-7+deb13u2"}
        self.assertIn("1 open, 0 closed", self.run_script("cve-scan"))
        self.world["installed"] = {"openssh-server": "1:10.0p1-7+deb13u3"}
        self.assertIn("0 open, 1 closed", self.run_script("cve-scan"))

    def test_an_unknown_fixed_version_stays_open_and_is_filled_in_later(self):
        self.scan()
        item = {
            "id": "CVE-K",
            "component": "kernel",
            "severity": "high",
            "affected": True,
            "host_package": "kernel",
        }
        self.brief(item)
        self.assertEqual(self.host_open()[0][4], "?")
        self.assertIn("1 open, 0 closed", self.run_script("cve-scan"))
        self.brief({**item, "fixed_version": "6.12.80"})
        self.assertIn("CVE-K\tkernel", self.world["prompt"])
        self.assertEqual([r[4] for r in self.host_open()], ["6.12.80"])

    def test_made_up_packages_and_versions_are_not_followed(self):
        self.scan()
        base = {"component": "x", "severity": "high", "affected": True}
        self.brief({**base, "id": "A", "host_package": "no-such"}, {**base, "id": "B", "host_package": "-x; rm"},
                   {**base, "id": "C"}, {**base, "id": "D", "host_package": "kernel", "fixed_version": "$(id)"})  # fmt: skip
        self.assertEqual([(r[1], r[4]) for r in self.host_open()], [("D", "?")])
        self.assertEqual(self.world["mails"][0]["level"], "orange")

    def test_a_critical_hole_in_the_host_is_an_alert_at_once(self):
        self.scan()
        self.brief(
            {
                "id": "CVE-K",
                "component": "kernel",
                "severity": "critical",
                "affected": True,
                "host_package": "kernel",
            }
        )
        self.assertEqual(self.world["mails"][0]["level"], "orange")

    # ---------------------------------------------------------------- briefing
    def brief(self, *items: dict, extra: str = "") -> str:
        self.world["answer"] = (
            extra
            + "```json\n"
            + json.dumps({"items": list(items), "sources": ["x"]})
            + "\n```"
        )
        return self.run_script("cve-briefing")

    def test_briefing_mails_new_items_once_and_checks_the_service(self):
        self.scan()
        item = {
            "id": "CVE-9",
            "component": "nginx",
            "severity": "high",
            "affected": True,
            "service": "web",
        }
        made_up = {
            "id": "CVE-8",
            "component": "x",
            "severity": "medium",
            "affected": "unknown",
            "service": "app; rm",
        }
        fine = {"id": "CVE-6", "component": "y", "severity": "high", "affected": False}
        out = self.brief(item, made_up, fine)
        self.assertIn("items: 3, new and actionable: 2", out)
        rows = [
            r.split("\t")
            for r in (self.dir / "state/reported.tsv").read_text().splitlines()
        ]
        self.assertEqual(
            [(r[1], r[3]) for r in rows], [("CVE-9", "web"), ("CVE-8", "-")]
        )
        self.assertIn("new and actionable: 0", self.brief(item))
        self.assertEqual(len(self.world["mails"]), 1)

    def test_claude_gets_only_the_web_tools(self):
        self.scan()
        self.brief()
        args = self.world["claude_args"]
        self.assertEqual(args[args.index("--tools") + 1], "WebFetch,WebSearch")
        self.assertIn("--safe-mode", args)
        self.assertNotIn("token", self.world["prompt"].split("## Today")[1])

    def test_briefing_without_json_fails_loudly(self):
        self.scan()
        self.world["answer"] = "All good."
        self.run_script("cve-briefing")
        self.assertIn("no valid json block", self.world["mails"][0]["title"])

    # ---------------------------------------------------------------- autofix
    def test_fix_is_applied_when_every_gate_passes(self):
        self.scan()
        out = self.run_script("cve-autofix")
        self.assertEqual(self.running("web"), "sha256:web2", out)
        self.assertEqual(self.world["tags"]["cve-autofix-rollback:web"], "sha256:web1")
        self.assertEqual(self.world["mails"][0]["level"], "green")
        self.assertEqual(self.world["ups"], ["web"])
        self.assertEqual(
            self.world["pulled"], ["nginx:stable"]
        )  # nothing else is pulled

    def test_containers_outside_the_stack_can_follow_a_swap(self):
        self.configure(SWAPPED_HOOK="hook")
        self.scan()
        self.run_script("cve-autofix")
        self.assertEqual(self.world["followed"], [["web", "nginx:stable"]])

    def test_young_image_waits_silently(self):
        self.scan()
        self.world["hub"][HUB.format("nginx", "stable")]["tag_last_pushed"] = pushed(3)
        out = self.run_script("cve-autofix")
        self.assertIn("minimum 24h", out)
        self.assert_kept(out)
        self.assertEqual(self.world["mails"], [])

    def test_image_that_is_not_the_hubs_is_refused(self):
        self.scan()
        self.world["hub"][HUB.format("nginx", "stable")]["digest"] = "sha256:d"
        out = self.run_script("cve-autofix")
        self.assertIn("not Docker Hub's current", out)
        self.assert_kept(out)

    def test_new_critical_is_held_without_asking_claude(self):
        self.scan()
        self.world["images"]["sha256:web2"]["cves"] = [["CRITICAL", "CVE-5", "ssl"]]
        out = self.run_script("cve-autofix")
        self.assert_kept(out)
        self.assertNotIn("prompt", self.world)
        self.assertEqual(self.world["mails"][0]["level"], "orange")

    def test_review_can_only_say_apply(self):
        for answer in (
            HOLD,
            "Looks fine, apply it.",
            APPLY.replace("true", "false"),
            APPLY.replace('"apply"', '"APPLY!"'),
        ):
            with self.subTest(answer=answer):
                self.setUp()
                self.scan()
                self.world["answer"] = answer
                out = self.run_script("cve-autofix")
                self.assert_kept(out)
                self.assertEqual(self.world["mails"][0]["level"], "orange")
                self.assertIn(
                    "decided in the last 24 h", self.run_script("cve-autofix")
                )

    def test_each_claude_run_is_told_to_the_hook(self):
        hook = self.dir / "hook"
        hook.write_text(f'#!/bin/sh\necho "$1 $2 $4" >> {self.dir}/runs\nexit 1\n')
        hook.chmod(0o755)
        self.configure(RUN_HOOK=str(hook))
        self.scan()
        self.run_script("cve-autofix")
        self.assertEqual(
            (self.dir / "runs").read_text(),
            f"cve-watch {self.dir}/state/autofix-trace-web.jsonl 0\n",
        )
        self.assertEqual(self.running("web"), "sha256:web2")

    def test_failed_review_run_is_a_hold(self):
        self.scan()
        self.world["claude_exit"] = 1
        self.assert_kept(self.run_script("cve-autofix"))

    def test_unhealthy_image_is_rolled_back(self):
        self.scan()
        self.world["images"]["sha256:web2"]["health"] = "unhealthy"
        out = self.run_script("cve-autofix")
        self.assert_kept(out)
        self.assertEqual(self.world["ups"], ["web", "web"])
        self.assertIn("ROLLED BACK", self.world["mails"][0]["title"])

    def test_dry_run_changes_nothing(self):
        self.scan()
        out = self.run_script("cve-autofix", "--dry-run")
        self.assertIn("would swap now", out)
        self.assert_kept(out)
        self.assertNotIn("ups", self.world)

    def test_skipped_and_foreign_services_are_left_alone(self):
        self.configure(AUTOFIX_SKIP="web")
        self.scan()
        out = self.run_script("cve-autofix")
        self.assertIn("other: not a Docker Hub tag", out)
        self.assertNotIn("pulled", self.world)

    def test_advisory_alone_is_applied_and_closed(self):
        self.world["images"]["sha256:web1"]["cves"] = []
        self.scan()
        self.brief(
            {
                "id": "CVE-9",
                "component": "nginx",
                "severity": "medium",
                "affected": True,
                "service": "web",
            }
        )
        self.world["answer"] = APPLY
        out = self.run_script("cve-autofix")
        self.assertEqual(self.running("web"), "sha256:web2", out)
        self.assertIn(
            "CVE-9\tnginx\t-\t", (self.dir / "state/reported.tsv").read_text()
        )

    def test_a_fix_without_named_ids_keeps_the_reported_advisories(self):
        self.scan()
        self.brief({"id": "CVE-9", "component": "nginx", "severity": "high", "affected": True, "service": "web"})
        self.world["answer"] = APPLY.replace('["CVE-1", "CVE-9"]', "[]")
        self.run_script("cve-autofix")
        self.assertEqual(self.running("web"), "sha256:web2")
        self.assertIn("CVE-9", (self.dir / "state/reported.tsv").read_text())

    def test_advisory_waits_for_another_version(self):
        self.world["images"]["sha256:web1"]["cves"] = []
        self.world["images"]["sha256:web2"]["version"] = "nginx/1.0"
        self.scan()
        self.brief(
            {
                "id": "CVE-9",
                "component": "nginx",
                "severity": "medium",
                "affected": True,
                "service": "web",
            }
        )
        self.assert_kept(self.run_script("cve-autofix"))

    def test_rebuild_checks_the_base_image_and_swaps(self):
        self.scan()
        out = self.run_script("cve-autofix", "--rebuild")
        self.assertEqual(
            self.world["pulled"], ["python:3-slim"]
        )  # once, and not the stage names
        self.assertEqual(self.running("app"), "sha256:app2", out)
        self.assertIn("app: not due", self.run_script("cve-autofix", "--rebuild"))

    def test_rebuild_can_build_elsewhere_and_builds_here_when_that_fails(self):
        builder = self.dir / "builder"
        self.configure(BUILD_COMMAND=str(builder))
        for code, built in ((0, ["elsewhere"]), (3, ["elsewhere", "app"])):
            with self.subTest(code=code):
                self.world.pop("built", None)
                builder.write_text(
                    f'#!/bin/sh\n[ "$1" = app ] && docker compose build elsewhere\nexit {code}\n'
                )
                builder.chmod(0o755)
                self.run_script("cve-autofix", "--rebuild", "app")
                self.assertEqual(self.world["built"], built)
                self.assertEqual(self.running("app"), "sha256:app2")

    def test_the_scan_tells_kinds_of_packages_apart(self):
        self.world["kind"] = "lang-pkgs"
        self.scan()
        rows = [
            r.split("\t")
            for r in (self.dir / "state/findings.tsv").read_text().splitlines()
        ]
        self.assertEqual({(len(r), r[8]) for r in rows}, {(10, "lang-pkgs")})

    def test_rebuild_waits_for_a_young_base_image(self):
        self.scan()
        self.world["hub"][HUB.format("python", "3-slim")]["tag_last_pushed"] = pushed(3)
        self.run_script("cve-autofix", "--rebuild")
        self.assertNotIn("built", self.world)
        self.assertEqual(self.running("app"), "sha256:app1")

    def test_a_held_change_lock_delays_the_swap_and_no_more(self):
        lock = self.dir / "change.lock"
        self.configure(CHANGE_LOCK=str(lock))
        self.scan()
        with lock.open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            out = self.run_script("cve-autofix")
        self.assertIn("is still held", out)
        self.assertEqual(self.running("web"), "sha256:web2", out)

    # ---------------------------------------------------------------- a decider of the host's own
    def decider(self, alive: bool = True) -> Path:
        folder = self.dir / "decider"
        folder.mkdir()
        if alive:
            (folder / "alive").touch()
        self.configure(DECIDER_DIR=str(folder), DECIDER_ALIVE=str(folder / "alive"))
        self.scan()
        return folder

    def answer(self, folder: Path, answer: str, digest: str = "sha256:d2"):
        (folder / "answers/web.json").write_text(
            json.dumps({"digest": digest, "answer": answer})
        )

    def age_plan(self, hours: int):
        plan = self.dir / "state/plan-web.json"
        plan.write_text(
            json.dumps(
                json.loads(plan.read_text()) | {"ts": int(time.time()) - hours * 3600}
            )
        )

    def test_plan_leaves_the_swap_to_the_decider(self):
        folder = self.decider()
        out = self.run_script("cve-autofix", "--plan")
        self.assert_kept(out)
        plan = json.loads((folder / "plans/web.json").read_text())
        self.assertEqual((plan["digest"], plan["ref"]), ("sha256:d2", "nginx:stable"))
        self.assertEqual(self.world["mails"], [])
        out = self.run_script("cve-autofix", "--plan")
        self.assertIn("waits for the decider", out)
        self.assert_kept(out)

        out = self.run_script("cve-autofix", "--apply", "web", "sha256:d2")
        self.assertEqual((self.code, self.running("web")), (0, "sha256:web2"), out)
        self.assertFalse((folder / "plans/web.json").exists())
        self.assertIn("web updated", self.world["mails"][0]["title"])

    def test_apply_carries_out_nothing_but_the_plan(self):
        folder = self.decider()
        self.run_script("cve-autofix", "--apply", "web", "sha256:d2")
        self.assertEqual(self.code, 3)
        self.run_script("cve-autofix", "--plan")
        # The decider's copy is not believed.
        plan = folder / "plans/web.json"
        plan.write_text(plan.read_text().replace("sha256:d2", "sha256:evil"))
        self.assert_kept(
            self.run_script("cve-autofix", "--apply", "web", "sha256:evil")
        )
        self.assertEqual(self.code, 3)
        # Docker Hub serves another image by now.
        self.world["hub"][HUB.format("nginx", "stable")]["digest"] = "sha256:d9"
        self.assert_kept(self.run_script("cve-autofix", "--apply", "web", "sha256:d2"))
        self.assertEqual(self.code, 3)

    def test_apply_reports_a_rollback(self):
        self.decider()
        self.run_script("cve-autofix", "--plan")
        self.world["images"]["sha256:web2"]["health"] = "unhealthy"
        self.assert_kept(self.run_script("cve-autofix", "--apply", "web", "sha256:d2"))
        self.assertEqual(self.code, 1)

    def test_a_dead_decider_stops_no_fix(self):
        folder = self.decider()
        self.run_script("cve-autofix", "--plan")
        self.answer(folder, "wait", "sha256:older")
        old = time.time() - 16 * 60
        os.utime(folder / "alive", (old, old))
        out = self.run_script("cve-autofix", "--plan")
        self.assertEqual(self.running("web"), "sha256:web2", out)
        self.assertIn("no sign of life", self.world["mails"][0]["text"])
        self.assertEqual(self.world["mails"][0]["level"], "green")

    def test_a_decider_that_never_ran_stops_no_fix(self):
        self.decider(alive=False)
        out = self.run_script("cve-autofix", "--plan")
        self.assertEqual(self.running("web"), "sha256:web2", out)

    def test_a_silent_decider_is_overruled_after_12_hours(self):
        self.decider()
        self.run_script("cve-autofix", "--plan")
        self.age_plan(11)
        self.assert_kept(self.run_script("cve-autofix", "--plan"))
        self.age_plan(12)
        out = self.run_script("cve-autofix", "--plan")
        self.assertEqual(self.running("web"), "sha256:web2", out)
        self.assertEqual(self.world["mails"][0]["level"], "orange")

    def test_an_answer_holds_the_fix(self):
        for answer in ("no", "wait"):
            with self.subTest(answer=answer):
                self.setUp()
                folder = self.decider()
                self.run_script("cve-autofix", "--plan")
                self.answer(folder, answer)
                self.age_plan(48)
                self.assert_kept(self.run_script("cve-autofix", "--plan"))
                self.answer(
                    folder, answer, "sha256:other"
                )  # an answer about another image counts for nothing
                self.run_script("cve-autofix", "--plan")
                self.assertEqual(self.running("web"), "sha256:web2")


if __name__ == "__main__":
    unittest.main()
