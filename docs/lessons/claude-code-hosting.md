# Claude Code hosting lessons

What it takes to keep Claude Code running unattended: Remote Control servers under systemd, headless
`claude -p` runs from cron, and browsers the agents drive.

## A claude.ai login dies about 30 days after it was made, and refreshes do not extend it

A server that worked for a month suddenly exits with `You must be logged in to use Remote Control`,
and headless runs fail with `OAuth session expired and could not be refreshed`. The refresh token
behind the login has a fixed lifetime of about 30 days from the login; refreshing the short-lived
access token does not move it. Watch the refresh token's expiry and warn a week ahead. Renewing needs
no terminal: `claude auth login` runs without a TTY, prints the sign-in URL and reads the code from
stdin, so a wrapper can drive it from a chat on the phone.

In the blueprint: the nightly `claude-code-update.sh` warns 7 days ahead; `claude-login` (`agent_host`
role) renews a login.

## Two concurrent token refreshes on one login kill it

Two `claude -p` runs started in the same second both found the access token expired and refreshed
with the same refresh token. The token rotates, so one refresh consumed it, the other was refused,
and the login was dead for every process sharing that credentials file, the Remote Control server
included (it carries on from memory until its next restart). Give every long-running server its own
`CLAUDE_CONFIG_DIR` and its own login, and space out starts of headless runs that share a login.

In the blueprint: each space in `agent_spaces` has its own config dir and login.

## Workspace trust is per directory, and an untrusted workspace only shows as `activating`

`claude remote-control` refuses to start in a directory whose trust dialog was never accepted, and
accepting it in `$HOME` does not cover the workspace. Under systemd with `Restart=always` the unit
exits, comes back a minute later, and `systemctl is-active` keeps saying `activating`, which reads
like a slow start. Only `journalctl -u <unit>` names the cause ("Workspace not trusted"). Accept trust
in the exact working directory, again whenever the workspace moves, or seed it in `.claude.json`.

In the blueprint: `claude-agent-prepare` (`agent_host` role) seeds trust and the Remote Control
consent.

## `NoNewPrivileges` on the Remote Control unit breaks `crontab`

Sessions get `crontabs/<user>/: fopen: Permission denied` from `crontab -l`, which looks like a
spool permission problem. `NoNewPrivileges=true` is inherited by every process a session starts and
strips setgid at exec, including `/usr/bin/crontab`. Drop it from the unit; isolation comes from the
user having no sudo and no docker group. Do not add the user to the `crontab` group instead: group
write on the spool lets that user create `crontabs/root`, which cron runs as root.

In the blueprint: the comment in `agent_host/templates/claude-remote-control.service.j2`.

## A managed-settings hook reaches every running session at once

A PreToolUse hook registered in `/etc/claude-code/managed-settings.json` refused calls in the very
session that deployed it, without a restart. A broken hook therefore stops every server and cron run
on the host together. Make the hook fail open (any internal error exits 0), give it tests, and before
deploying a change replay past tool calls from the transcripts (`~/.claude/projects/**/*.jsonl`)
through it. Text-matching hooks also read heredoc bodies, so prose that names a protected path trips
them.

In the blueprint: `claude-secret-guard.py` and its tests (`agent_host` role, `just test`).

## Headless `claude -p` reads piped stdin into its prompt

Started from `ssh host 'bash -s' < script`, the agent inherited the pipe and took the rest of the
script as part of its task; the commands after it never ran. Start every wrapped `claude -p` with
`</dev/null`. Also: a skill is a tool to a headless run, so `--allowedTools` needs `Skill(<name>)`
for each skill the prompt relies on, or it is denied without a word; and with `--allowedTools a b`
every word after the flag is a tool, so put the prompt right after `-p`.

## Headless runs refuse writes under `.claude`

`.claude/` directories and `~/.claude/settings.json` are protected: a write there asks for approval
even when `--allowedTools Write Edit` is set. In `claude -p` nobody can approve, so it is refused. An
unattended routine cannot edit its own skills or settings; have it hand the content to a person
instead of working around the refusal.

## A skill fires on a headless or Remote Control host only when it is model-invocable

Cron runs and Remote Control sessions from the phone have no slash-command menu, so a skill with
`disable-model-invocation: true` can never fire there: it looks installed and is inert. Skills meant
for such a host omit the flag and are named in the workspace's `CLAUDE.md`, so a run reaches them on
purpose. On a desktop the opposite trade can be right, since a user-invoked skill costs no
always-loaded description.

## Idle Remote Control servers and browsers only grow, so restart them

Remote Control servers and Chromiums each stay under their own `MemoryMax`, but together they filled
RAM and swap after a few days, because nothing restarted them. Restarting an idle server loses
nothing: it respawns every open session with `--resume`. Restart them nightly when idle (no
transcript written for a while), and the largest idle one under memory pressure. Measure anon plus
swap from `memory.stat`; `memory.current` includes page cache.

A server started with `--no-create-session-in-dir` opens no session until you start one, which saves
the memory of an unused one. But it archives its sessions when it stops, so a restart is no longer
free: set `monitoring_keep_open_sessions: true`, which restarts only servers without an open session.

In the blueprint: `claude-memory-reset` in the `monitoring` role.

## DevTools on a browser shared with another user exposes that user's files

A DevTools client can open `file://` pages and set the download directory, so it reads and writes
whatever the browser's user can. An agent driving an admin's browser can read the admin's secrets.
Run one Chromium per agent user, as that user, on a hidden display, and open each DevTools loopback
port to that one uid with an nftables rule on `meta skuid`. Keep that table separate: Debian's
`nftables.service` config starts with `flush ruleset`.

In the blueprint: the `agent_browser` role and its `cdp-guard` table.

## Close idle browsers by DevTools commands received, not by traffic

An open page keeps pushing events to an attached Playwright client for hours (on the order of
100 KB a minute) with no session using it, so a traffic-based idle check never fires. Count what
clients send (bytes received on Chromium's side of the DevTools port) and add a low-CPU condition, so
a person signing in over VNC, who sends no commands, keeps the browser open.

In the blueprint: `claude-memory-reset browser-idle` (`monitoring` role).

## Start browsers on demand through a socket unit

An always-on Chromium held a gigabyte or more for a browser used a few times a day. A systemd socket
holds the DevTools port, starts the browser on the first connection and forwards through
`systemd-socket-proxyd` to Chromium's own port. The proxy `BindsTo=` the browser, the browser is
`Restart=on-failure` so a stop sticks, and a deploy restarts only a browser that is running
(`try-restart`, or `PartOf=` its display), so it never opens one. Playwright MCP reconnects by itself
after a close.

In the blueprint: `chromium-hidden-cdp.socket` and `.service` in the `agent_browser` role.

## A sandbox with internet still reaches the host through its sockets

Giving a session a box of its own with an empty `/home`, `/var` and `/run` looks complete and is not. Abstract Unix sockets
have no path: they belong to the network namespace, so a box that shares the host's network reaches, for example, the
displays of signed-in browsers. Deny `AF_UNIX` there. A command the session starts can also read Claude's own
environment, login token included, through `/proc`, so give commands a process view of their own. Test the box from inside,
with a session that looks for ways out, and again after an update.

## Untrusted text, private data and a way out never meet in one session

Issues, logs, mails and web pages can carry instructions, and filters for them get bypassed. What holds is the split: a
session that reads foreign text has no secrets and no right to push or deploy; the program that has them never runs what
the session wrote before a check in a clean place, and takes the commands for that check from its own settings, not from
the changed repo. If a session needs two of the three, take the third away.

## An instruction test proves nothing until it fails without the instructions

To see whether a `CLAUDE.md` helps, one asks sessions questions about the repo. Ours passed all of them, and passed them too
with the documents removed: the answers were in the code, or the accepted patterns were too wide. Ask only what nothing but the
document says, keep the answer key out of the copy, and run it once without the document; that side has to lose.
