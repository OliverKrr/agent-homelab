#!/usr/bin/env python3
"""Claude Code PreToolUse hook: keep the host's secrets out of agent sessions.

Installed by the agent_host role as a managed hook (/etc/claude-code/managed-settings.json), so it
runs for every Claude Code process on the host, whichever user starts it. It reads the hook payload
on stdin and exits 2 with a reason on stderr (Claude Code then refuses the call and shows the reason
to the agent) when a tool call would read or rewrite a secret:

- an Ansible vault password file, and `ansible-vault view/decrypt/edit/rekey`;
- rendered env files (`.env`), `msmtprc` and `rclone.conf`, which hold decrypted keys;
- container env through `docker inspect` without --format, `docker compose config`,
  `docker exec <c> env|printenv`, `/proc/<pid>/environ`;
- Claude logins (`.credentials.json`);
- edits to the vault file itself (it is ciphertext: reading it is harmless, rewriting breaks it);
- anything listed in the config file (below), for the secrets of your own services.

Extra patterns come from /etc/claude-code/secret-guard.json (or $CLAUDE_SECRET_GUARD_CONFIG):

    {"paths": [["my-app/credentials\\.toml", "my app's API keys"]],
     "vault_file": "secrets\\.yml"}

Each pattern must match at the end of a path; in Bash commands it runs against every word.

It matches text, so it stops slips and naive prompt injections, not a determined shell (variables,
globs or a script file get past it). Any error inside the guard lets the call through: a managed
hook reaches every running session, and a bug here must never stop every agent on the host.
"""

import json
import os
import re
import sys

CONFIG = os.environ.get("CLAUDE_SECRET_GUARD_CONFIG", "/etc/claude-code/secret-guard.json")

# A path is one of these when the pattern matches at its end. In Bash commands the same
# patterns run against every word, where a word may also start after `=` or `:`.
PATHS = [
    (r"\.vaultpw|\.vault[-_]pass(word)?(\.txt)?", "the Ansible vault password"),
    (r"\.env", "a rendered env file with decrypted keys"),
    (r"msmtprc|rclone\.conf", "a rendered mail or cloud-storage credential"),
    (r"\.credentials\.json", "a Claude login"),
    (r"proc/[^/]+/environ", "a process environment"),
    (r"cve-watch/claude-token", "the CVE watch's Claude token"),
]
VAULT_FILE = r"secrets\.yml"

COMMANDS = [
    (r"\bansible-vault\s+(view|decrypt|edit|rekey)\b", "decrypts the vault"),
    (r"\bdocker(-compose|\s+compose)\b[^;|&]*\sconfig\b", "prints the stack's env values"),
    (r"\bdocker\s+(container\s+)?inspect\b(?![^;|&]*\s(-f|--format)\b)", "prints container env"),
    (r"\bdocker(\s+compose)?\s+exec\b[^;|&]*\s(env|printenv)(\s|$|[;|&])", "prints container env"),
]
COMMAND_RES = [(re.compile(p), why) for p, why in COMMANDS]

# Ansible itself may be handed the vault password file; nothing else may name it.
PASSWORD_FILE_ARG = re.compile(r"--vault-password-file(=|\s+)\S+")
WORD = re.compile(r"[^\s'\"`;|&<>()]+")
# A heredoc body is mostly prose or a script being written to a file, where "`.env`" in a sentence
# is common; inside one only an absolute or ~ path counts.
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(.*?)\n\s*\2\s*(?:\n|$)", re.S)


def load_config(path=CONFIG):
    """Defaults plus the site config. A missing or broken config keeps the defaults."""
    try:
        with open(path) as f:
            cfg = json.load(f)
        extra = [(str(p), str(why)) for p, why in cfg.get("paths", [])]
        vault = str(cfg.get("vault_file", VAULT_FILE))
        for p in [vault] + [p for p, _ in extra]:
            re.compile(p)
    except (OSError, ValueError, TypeError, AttributeError, re.error):
        return list(PATHS), VAULT_FILE
    return list(PATHS) + extra, vault


PATH_RES: list = []
WORD_RES: list = []
VAULT_RE = re.compile(VAULT_FILE)


def compile_rules(paths, vault):
    global PATH_RES, WORD_RES, VAULT_RE
    PATH_RES = [(re.compile(r"(^|/)(" + p + r")$"), why) for p, why in paths]
    WORD_RES = [(re.compile(r"(^|[/=:])(" + p + r")$"), why) for p, why in paths]
    VAULT_RE = re.compile(r"(^|/)(" + vault + r")$")


compile_rules(*load_config())


def words(command):
    bodies = []

    def cut(m):
        bodies.append(m.group(3))
        return m.group(0)[: m.start(3) - m.start(0)]

    head = HEREDOC.sub(cut, command)
    yield from WORD.findall(head)
    for body in bodies:
        yield from (w for w in WORD.findall(body) if w.startswith(("/", "~")))


def check_path(path):
    for rx, why in PATH_RES:
        if rx.search(path):
            return why
    return None


def check_command(command):
    for rx, why in COMMAND_RES:
        if rx.search(command):
            return why
    if re.search(r"\bansible(-playbook)?\b", command):
        command = PASSWORD_FILE_ARG.sub(" ", command)
    for word in words(command):
        for rx, why in WORD_RES:
            if rx.search(word):
                return why
    return None


def verdict(tool, args):
    """Return why the call is refused, or None to let it through."""
    if tool == "Bash":
        return check_command(str(args.get("command", "")))
    paths = [args.get(k) for k in ("file_path", "notebook_path", "path")]
    if tool == "Glob":
        paths.append(args.get("pattern"))
    for p in filter(None, paths):
        why = check_path(str(p))
        if why:
            return why
        if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit") and VAULT_RE.search(str(p)):
            return "the vault file (edit it with `ansible-vault edit`, outside the session)"
    return None


def main():
    try:
        payload = json.load(sys.stdin)
        why = verdict(payload.get("tool_name", ""), payload.get("tool_input") or {})
    except Exception:  # fail open, see the module docstring
        return 0
    if not why:
        return 0
    print(
        f"Blocked by the secret guard: this call touches {why}. Secrets stay out of the "
        "session. Work without the value, or ask the host's owner to run it themselves.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
