# agent-homelab

[![CI](https://github.com/OliverKrr/agent-homelab/actions/workflows/ci.yml/badge.svg)](https://github.com/OliverKrr/agent-homelab/actions/workflows/ci.yml)

A home for your [Claude Code](https://code.claude.com) agents, on a **Raspberry Pi**, on a **Mac**, or on both.
They run unattended, you reach them from the Claude app on your phone, and the computer looks after itself:
monitoring, security updates, and alerts by mail when something needs you.

It is an Ansible project for Debian 12/13, arm64 or amd64, extracted from a setup that runs on a
Raspberry Pi 4 and a Mac mini. A Mac gets its Debian as a small virtual machine, so the same roles work
everywhere and the agents never see the Mac's own files.

| You have | How it runs | Start from |
| --- | --- | --- |
| a Raspberry Pi or another Debian computer, such as a Debian VM on Proxmox | everything on it | [examples/pi](examples/pi) |
| a Mac that stays on, such as a Mac mini | everything in a Debian VM on it | [examples/mac](examples/mac) |
| both | the Pi serves what must always answer, the Mac runs the agents, which need the memory | [examples/pi-and-mac](examples/pi-and-mac) |

![You chat in the Claude app, a small computer at home does the work, and your agents keep going when your laptop is closed](docs/flow.svg)

The same in detail:

![Overview: you reach the agents from the Claude app, the server looks after itself, and every alert takes one path to your inbox](docs/overview.svg)

On the web, with pictures: [oliverkrr.de/projects/agent-homelab](https://oliverkrr.de/projects/agent-homelab/)

Four of its lessons in pictures: [Four failures that looked healthy](https://oliverkrr.de/posts/failures-that-looked-healthy/)

What you get:

- **Agents on your phone.** Each agent is an unprivileged Linux user running a Claude Code
  [Remote Control](https://code.claude.com/docs/en/remote-control) server as a systemd unit. It shows
  up as a device in the Claude app; you open sessions on the host from anywhere. Outbound HTTPS
  only, no open port.
- **Guard rails.** A managed PreToolUse hook (the *secret guard*, with tests) refuses tool calls
  that would read the vault password, decrypt the vault, print container env or read a rendered
  `.env` or a Claude login, for every Claude process on the host, whichever user starts it. Agent
  users get no sudo and no docker group.
- **Self-maintenance.** A nightly updater moves every agent to the new Claude Code release, rolls
  back a broken install, restarts a server only when no session is open, and warns a week before a
  claude.ai login runs out. `claude-login` renews a login from a phone chat, no terminal needed.
  An agent's workspace can be a private repo it commits and pushes itself, with an autosave as the
  safety net.
- **Operations.** One mail path (`host-notify`): a traffic light per mail, bundling of alerts that
  fire together, one reminder a day per open problem, a daily digest for everything else; a tracker of
  your own can take the alerts as open items instead.
  earlyoom ends a runaway process before the host swaps itself unreachable, and says so by mail.
  Unattended security upgrades, with a watchdog that notices when they silently stop matching.
- **Spaces.** One Remote Control server per topic (a project, a chore, a hobby), all as one
  unprivileged user, each with its own claude.ai login, private repo and deploy key, so they show
  up as separate devices in the Claude app. Sharing the user means one compromised space can reach
  the others; a topic with anything sensitive gets its own agent instead.
- **Browsers on demand.** An agent that browses gets a Chromium of its own that runs as its own
  user on a hidden display, started on the first DevTools connection and closed when idle. An
  nftables guard opens each DevTools port to its one user; you sign in over VNC through an SSH
  tunnel.
- **Kept apart from your home.** On a Mac, or wherever you want it, an nftables guard lets the agents reach
  the internet but not your home network, your tailnet or the Mac itself.
- **Network.** ufw default-deny with an SSH allowlist, fail2ban, an optional HTTPS allowlist that
  also holds for Docker's published ports, Tailscale (tagged join, exit node, subnet routes), and a
  Cloudflare Tunnel to publish a site without a port forward or a public address.
- **Self-healing.** Containers whose healthcheck says unhealthy are restarted (unless many fail at
  once, which means the host is starved); idle Claude servers and browsers are restarted or closed
  before they fill the memory; a weekly cleanup removes what Docker leaves behind. healthchecks.io is the dead-man switch for the host as a whole.
- **A CVE watch that fixes what it can prove.** Trivy scans every running container four times a day
  and mails new findings that have a fix, once each. Two optional layers build on it: a daily
  headless Claude run with web access and nothing else reads the vendor advisories a scanner cannot
  match, and an autofix updates one Compose service at a time, only when the image is Docker Hub's
  own and at least 24 hours old, Trivy sees a fix and nothing worse, a second Claude run finds no
  sign of a bad release, and the healthcheck passes. Otherwise the old image stays or comes back.
  A program of your own may decide when a checked fix goes in; if it falls silent, the fix goes in anyway.
- **An alarm for changes nobody ordered.** Every 5 minutes `host-watch` compares login users, sudo
  rights, SSH keys, units, cron jobs, open ports, setuid programs and container rights with an
  accepted baseline, and reports programs run from `/tmp` and SSH logins from unknown networks.
  Deploys and package upgrades explain themselves, so what is left is worth reading.
- **Raspberry Pi specifics** in their own optional role: the memory cgroup controller Raspberry Pi
  OS ships disabled (without it every container `mem_limit` is silently ignored) and pressure stall
  information.

## Roles

| Role | What it does | Default |
| --- | --- | --- |
| `base` | packages, locale, earlyoom with a kill mailer, `memory-short` (tells a real memory shortage from a full page cache), container swap-limit watcher, unattended-upgrades with a watchdog, strict ARP, boot-time repair of Docker logs after a power loss | on |
| `raspberry_pi` | `cgroup_enable=memory` and `psi=1` on the kernel cmdline (vfat-safe backup), optional larger compressed swap, Wi-Fi-as-fallback and on-disk journal | off |
| `notify` | msmtp to your SMTP relay, `host-notify`, digest and poll timers | on |
| `net_guard` | agents reach the internet, not the home network, the tailnet or, in a VM, the computer around it; exceptions per user | off, on in the Mac examples |
| `agent_host` | Node.js, Claude Code per agent user, managed settings and the secret guard, the Remote Control units, nightly updater, `claude-login`, workspace autosave | on |
| `agent_spaces` | the `spaces` user and one `claude-space@<name>` server per entry of `claude_spaces`, each with its own login, repo and deploy key | off |
| `agent_browser` | a hidden, socket-activated Chromium per agent user, the cdp-guard nftables table, Playwright MCP | off |
| `tailscale` | Tailscale with a tagged join, optional exit node and subnet routes, the tailnet policy pushed from `tailscale-policy.hujson` | off |
| `cloudflare_tunnel` | cloudflared from Cloudflare's apt repo as a hardened service with the tunnel's token, the Origin CA root, restart on upgrade | off |
| `monitoring` | `restart-unhealthy` with a storm guard, `claude-memory-reset` for idle servers and browsers | on |
| `cve_watch` | a Trivy scan of the running containers every 6 hours; optional: a daily Claude advisory briefing, gated automatic updates and rebuilds of one Compose stack | off |
| `host_watch` | reports new users, keys, units, ports, setuid programs, container rights and logins that no deploy explains; nightly check of every packaged program | off |
| `disk_cleanup` | once a week: Docker images nobody uses, old build cache and package caches; never a volume | off |
| `host_load` | once a minute: processor, memory, who used most, how fast your pages answer, checks of your own; 60 days to look back, alerts when it stays bad | off |
| `healthchecks` | `healthchecks-ctl` and the API key the host heartbeat needs, optional timezone sync | off |
| `firewall` | ufw default-deny, SSH and HTTPS allowlists, the DOCKER-USER guard, fail2ban | off |

Roles run in the order of this table: `agent_browser` after the roles that create its users, and
`firewall` last, once SSH over Tailscale works.

## What you need

- **A host**, one of:
  - Debian 12 or 13 (or Raspberry Pi OS), arm64 or amd64, reachable over SSH with a login that has sudo.
    A Raspberry Pi 4 or 5 with 4 GB or more and an SSD works well. On Proxmox, use a VM rather than an LXC
    container: the roles set up Docker, a firewall and memory limits, which expect a kernel of their own. We have
    not tried Proxmox ourselves yet.
  - a Mac with Apple silicon and 16 GB or more, with [Lima](https://lima-vm.io) (`brew install lima`). See
    [On a Mac](#on-a-mac) for what it can and cannot do.
- **A control machine** (macOS, Linux or WSL) with `ansible`, `just` and `uv`. For a VM on a Mac it is that Mac.
- **A claude.ai account per agent and per space**: each signs in once and shows up as its own device.
- **An SMTP relay** for the alert mails (the `notify` role is on by default), e.g. a Gmail app password.
- **Optional:** a private GitHub repo per workspace or space (each gets its own deploy key), a
  Tailscale tailnet, a Cloudflare account for a tunnel, a healthchecks.io project.

Prefer to have Claude Code do it? Open this repo in Claude Code on your control machine and ask it to
set up agent-homelab: the `setup-agent-homelab` skill asks what you want, writes the files below,
deploys role by role with a check after each, and hands you the steps only you can do (secrets,
sign-ins, deploy keys).

## Quick start

On your control machine:

```sh
git clone https://github.com/OliverKrr/agent-homelab && cd agent-homelab
just setup
cp -R examples/pi/. .                                  # or examples/mac, examples/pi-and-mac
just mac up                                            # with a Mac: make the VM
# now put your host's address and admin login into inventory.ini (the Mac's VM needs neither)
cp group_vars/all.example.yml group_vars/all.yml       # mail relay, agents, optional roles
cp tailscale-policy.example.hujson tailscale-policy.hujson   # with Tailscale: your tailnet policy
cp secrets.example.yml secrets.yml                     # fill in, then:
ansible-vault encrypt secrets.yml                      # password in .vaultpw (chmod 600)
just deploy --tags base                                # first: installs what check mode needs
just check                                             # dry run with diff
just deploy
```

Each repo gets its own deploy key, printed by the deploy: add it to that repo with write access
(Settings, Deploy keys), then run `just deploy` again. A space with a `repo` stops the deploy there
on purpose; an agent's workspace prints its key and carries on.

If your admin login needs a password for sudo, add `-K` (`just deploy -K`). Without a vault yet,
`ansible-vault encrypt` asks for a new password; put the same one in `.vaultpw` first
(`chmod 600 .vaultpw`) so `just` can read it.

Then log each agent in to claude.ai, once (the playbook seeds the workspace trust and the Remote
Control consent, so no terminal session as the agent is needed):

```sh
sudo claude-login -a agent start                          # prints a sign-in URL
printf '%s\n' '<code>' | sudo claude-login -a agent code   # the code the page shows; starts the unit
```

The host now appears as a device in the Claude app.

## On a Mac

`just mac up` makes a Debian VM called `homelab` from [mac/vm.yaml](mac/vm.yaml) (4 cores, 8 GB, 60 GB at most;
change the file first if you want more). No folder of the Mac is shared with it and none of its ports opens on
the Mac. `just mac check` says what is missing, and `just mac always-on` keeps the Mac awake, starts it after a
power cut and starts the VM with it. That last one asks for your Mac password and refuses a MacBook.

Where this guide says `ssh <admin>@<host>`, use `limactl shell homelab`; for the browser's port it is
`ssh -F ~/.lima/homelab/ssh.config -L 5902:127.0.0.1:5902 lima-homelab`.

Good to know before you choose:

- **With FileVault on, a Mac waits for its password after every restart**, and so does the VM. Agents can wait;
  a website that must always answer belongs on a Pi.
- **Starting the VM at boot, before anyone signs in, is set up but has not been seen working yet**, not even on
  the Mac this comes from. Check it after your first restart.
- CI covers the Debian part. The Mac part is tried by hand, on Apple silicon; Intel Macs are untested.

## With both

`examples/pi-and-mac` has one inventory with two hosts. What both share is in `group_vars/all.yml`, what differs
in `host_vars/pi.yml` and `host_vars/mac-vm.yml`; move a role from one to the other by moving its line. Deploy
from the Mac; `just deploy --limit pi` takes one host alone. Both mail you themselves, with their name in the
subject. If one falls silent it cannot say so: give the VM a healthchecks.io check of its own
(`mac_heartbeat_url` in `secrets.yml`), and the Pi, with the `healthchecks` role, reports it.

## Day to day

| What | How |
| --- | --- |
| Renew an agent's claude.ai login | `sudo claude-login -a agent start`, open the URL, then `printf '%s\n' '<code>' \| sudo claude-login -a agent code` |
| Update Claude Code now | `just update-claude` (otherwise nightly at 04:15) |
| See open alerts | `sudo host-notify list` |
| Send yourself sample mails | `sudo host-notify test` |
| Log a space in | `sudo claude-login -a <space> start`, then `... code` as above |
| Look after the Mac's side | `just mac check` |
| Sign a browser in to a site | `ssh -L 5902:127.0.0.1:5902 <admin>@<host>`, then a VNC viewer on `localhost:5902` |
| Why it was slow an hour ago, or last night | `sudo host-load show`, `sudo host-load worst` |
| What a cleanup of the disk would delete | `sudo disk-cleanup --dry-run` |
| Is memory short, and why | `sudo memory-short` (prints nothing when it is not) |
| What holds the memory | `sudo claude-memory-reset status` |
| List the healthchecks.io checks | `sudo healthchecks-ctl list` |
| What changed on the host unexplained | `sudo host-watch show`, then `sudo host-watch accept --note "why"` |
| Scan for vulnerabilities now | `sudo cve-scan` (`--no-mail` only prints) |
| What would the autofix do | `sudo cve-autofix --dry-run --no-mail` |
| Is the tunnel up | `curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:20241/ready` → `200` |
| Run one role | `just deploy --tags agent_host` |

## Lessons

[docs/lessons/](docs/lessons/README.md) holds what running this took to learn: Docker publishing
past ufw, Claude Code logins that die after 30 days, browsers that expose their user's files over
DevTools, a firewall that silently drops the tailnet, and about forty more. Each says what you see,
why, and where the blueprint handles it.

## Your own repos

[templates-for-your-repos/space/](templates-for-your-repos/space/README.md) is the starting point for
a space's private repo: a `CLAUDE.md` with browser and personal-data rules, and a notes
file for what the sessions find out.
[templates-for-your-repos/trip-planner/](templates-for-your-repos/trip-planner/README.md) is a space
for planning one trip: rules for booking proposals and personal data, notes on closures
and seasonal traps, and a static travel report with a map for family and friends (a fictional
example trip included).

## Give your server's Claude a memory

The Claude Code session you use to change your server starts from zero each time. Let it write down what it
found out, and the next session does not search for the same fault again. Keep that in a private repo of your
own next to this one: a fork of this repo is public, and such notes describe your network. How you organise
them is up to you. To begin, start a session in the new repo and ask:

> Set up a small knowledge base in this repo for what we learn about my server. Suggest a simple structure,
> say in its `CLAUDE.md` when to read it and when to add to it, and write a skill for adding something. No
> passwords or keys go in there.

Start small and let it grow with what you really look up. [The lessons here](docs/lessons/README.md) show what
such an entry can look like.

## Development

`just test` runs the tests of the secret guard, host-watch and, on Linux, of the CVE watch
(`just test-linux` runs them in a container elsewhere); `just lint` runs yamllint and ansible-lint, as CI does.

## More

The setup behind this blueprint also runs tools of my own, from CLIs for agents to self-hosted services:
**[oliverkrr.de](https://oliverkrr.de/)** shows them with pictures and how they fit together.

## Support

This blueprint is free. If it is useful to you, you can
[leave a tip on Ko-fi](https://ko-fi.com/oliverkrr). It is optional and unlocks nothing.

## License

MIT — see [LICENSE](LICENSE).
