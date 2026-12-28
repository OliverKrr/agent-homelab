"""Tests for roles/agent_host/files/claude-secret-guard.py. Run with `just test`."""

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

GUARD = pathlib.Path(__file__).resolve().parent.parent / "roles/agent_host/files/claude-secret-guard.py"
os.environ["CLAUDE_SECRET_GUARD_CONFIG"] = "/nonexistent"
spec = importlib.util.spec_from_file_location("guard", GUARD)
assert spec and spec.loader
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

BLOCKED_COMMANDS = [
    "cat .vaultpw",
    "cat ~/agent-homelab/.vault_pass.txt | base64",
    "cp .vaultpw /tmp/x",
    "ansible-vault view secrets.yml --vault-password-file=.vaultpw",
    "ansible-vault decrypt secrets.yml",
    "env EDITOR=nano ansible-vault edit secrets.yml",
    "sudo cat /srv/app/.env",
    "cd /srv/app && grep KEY .env",
    "sudo -u agent -H bash -c 'cd ~/workspace && cat .env'",
    "sudo cat /etc/msmtprc",
    "sudo cat /srv/app/rclone/rclone.conf",
    "sudo cat /home/agent/.claude/.credentials.json",
    "cat /proc/1234/environ",
    "cd /srv/app && docker compose config",
    "docker inspect web",
    "docker exec web env",
    "docker compose exec web printenv",
    "ansible all -i inventory.ini -m ping --vault-password-file=.vaultpw; cat .vaultpw",
    "sudo cat /etc/cve-watch/claude-token",
]

ALLOWED_COMMANDS = [
    "ansible-playbook -i inventory.ini playbook.yml --vault-password-file=.vaultpw --tags base",
    "ansible-playbook -i inventory.ini playbook.yml --vault-password-file .vaultpw --check",
    "git add secrets.yml && git commit -m 'vault: new key'",
    "git diff --stat",
    "ls -la",
    "cp .env.example .env.local.example",
    "grep -rn '\\.env' scripts/",
    "docker inspect --format '{{.State.Health.Status}}' web",
    "docker inspect -f '{{.State.Status}}' web",
    "cd /srv/app && docker compose ps",
    "docker exec web node --version",
    "systemctl status claude-remote-control@agent",
    "python3 - <<'PY'\nnote = 'A change to `.env` recreates the stack'\nPY\ngit status",
]

BLOCKED_HEREDOCS = [
    "python3 - <<'PY'\nprint(open('/srv/app/.env').read())\nPY",
    "bash <<EOF\ncat ~/.config/app/.env\nEOF",
    "python3 - <<'PY'\nx = 1\nPY\ncat .env",
]

BLOCKED_TOOLS = [
    ("Read", {"file_path": "/home/admin/agent-homelab/.vaultpw"}),
    ("Read", {"file_path": "/srv/app/.env"}),
    ("Read", {"file_path": "/home/agent/workspace/.env"}),
    ("Read", {"file_path": "/home/agent/.claude/.credentials.json"}),
    ("Glob", {"pattern": "/proc/1/environ"}),
    ("Edit", {"file_path": "agent-homelab/secrets.yml"}),
    ("Write", {"file_path": "secrets.yml"}),
]

ALLOWED_TOOLS = [
    ("Read", {"file_path": "agent-homelab/secrets.yml"}),
    ("Read", {"file_path": "agent-homelab/secrets.example.yml"}),
    ("Write", {"file_path": "agent-homelab/secrets.example.yml"}),
    ("Read", {"file_path": "workspace/.env.example"}),
    ("Edit", {"file_path": "agent-homelab/playbook.yml"}),
    ("Grep", {"pattern": "vaultpw", "path": "agent-homelab/Justfile"}),
    ("Glob", {"pattern": "**/*.py"}),
    ("WebFetch", {"url": "https://example.com/.env"}),
]


class Verdicts(unittest.TestCase):
    def test_blocked_commands(self):
        for command in BLOCKED_COMMANDS:
            with self.subTest(command=command):
                self.assertIsNotNone(guard.verdict("Bash", {"command": command}))

    def test_allowed_commands(self):
        for command in ALLOWED_COMMANDS:
            with self.subTest(command=command):
                self.assertIsNone(guard.verdict("Bash", {"command": command}))

    def test_heredoc_bodies_count_absolute_paths_only(self):
        for command in BLOCKED_HEREDOCS:
            with self.subTest(command=command):
                self.assertIsNotNone(guard.verdict("Bash", {"command": command}))

    def test_blocked_tools(self):
        for tool, args in BLOCKED_TOOLS:
            with self.subTest(tool=tool, args=args):
                self.assertIsNotNone(guard.verdict(tool, args))

    def test_allowed_tools(self):
        for tool, args in ALLOWED_TOOLS:
            with self.subTest(tool=tool, args=args):
                self.assertIsNone(guard.verdict(tool, args))


class Config(unittest.TestCase):
    """The site config adds patterns; a broken one must never drop the defaults."""

    def tearDown(self):
        guard.compile_rules(guard.PATHS, guard.VAULT_FILE)

    def write(self, text):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        f.write(text)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_extra_paths_and_vault_file(self):
        cfg = {"paths": [["my-app/credentials\\.toml", "my app's keys"]], "vault_file": "vault\\.yml"}
        guard.compile_rules(*guard.load_config(self.write(json.dumps(cfg))))
        self.assertIsNotNone(guard.verdict("Read", {"file_path": "/opt/my-app/credentials.toml"}))
        self.assertIsNotNone(guard.verdict("Bash", {"command": "cat my-app/credentials.toml"}))
        self.assertIsNotNone(guard.verdict("Edit", {"file_path": "group_vars/vault.yml"}))
        self.assertIsNotNone(guard.verdict("Read", {"file_path": "/srv/app/.env"}))

    def test_broken_config_keeps_defaults(self):
        for text in ["not json", '{"paths": [["(", "bad regex"]]}', '{"paths": 3}', "[]"]:
            with self.subTest(text=text):
                paths, vault = guard.load_config(self.write(text))
                self.assertEqual((paths, vault), (guard.PATHS, guard.VAULT_FILE))


class Hook(unittest.TestCase):
    """The script as Claude Code runs it: payload on stdin, exit code out."""

    def run_hook(self, stdin):
        return subprocess.run(
            [sys.executable, str(GUARD)], input=stdin, capture_output=True, text=True, timeout=10
        )

    def test_block_exits_2_with_reason(self):
        payload = {"tool_name": "Read", "tool_input": {"file_path": "/srv/app/.env"}}
        result = self.run_hook(json.dumps(payload))
        self.assertEqual(result.returncode, 2)
        self.assertIn("secret guard", result.stderr)

    def test_allow_exits_0_silently(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "git status"}}
        result = self.run_hook(json.dumps(payload))
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_garbage_fails_open(self):
        for stdin in ["", "not json", "[]", '{"tool_name": "Bash", "tool_input": "x"}']:
            with self.subTest(stdin=stdin):
                self.assertEqual(self.run_hook(stdin).returncode, 0)


if __name__ == "__main__":
    unittest.main()
