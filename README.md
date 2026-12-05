# agent-homelab

Run [Claude Code](https://code.claude.com) agents unattended on a small server at home, reachable from
the Claude app on your phone, with the monitoring, security and self-maintenance that an always-on
host needs. An Ansible project for any Debian 12/13 host, arm64 or amd64, extracted from a setup that runs
on a **Raspberry Pi 4 with an SSD**. Every role is tested on a fresh Debian 13 (trixie) container
before release.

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
  fire together, one reminder a day per open problem, a daily digest for everything else.
  earlyoom ends a runaway process before the host swaps itself unreachable, and says so by mail.
  Unattended security upgrades, with a watchdog that notices when they silently stop matching.
- **Raspberry Pi specifics** in their own optional role: the memory cgroup controller Raspberry Pi
  OS ships disabled (without it every container `mem_limit` is silently ignored) and pressure stall
  information.

## Roles

| Role | What it does | Default |
| --- | --- | --- |
| `base` | packages, locale, earlyoom with a kill mailer, container swap-limit watcher, unattended-upgrades with a watchdog | on |
| `raspberry_pi` | `cgroup_enable=memory` and `psi=1` on the kernel cmdline (vfat-safe backup) | off |
| `notify` | msmtp to your SMTP relay, `host-notify`, digest and poll timers | on |
| `agent_host` | Node.js, Claude Code per agent user, managed settings and the secret guard, the Remote Control units, nightly updater, `claude-login`, workspace autosave | on |

More roles are on the way: per-agent isolation for agents that browse the web, browsers on demand,
firewall and Tailscale, healthchecks.io dead-man switches.

## Quick start

On your control machine (macOS, Linux or WSL) with `ansible`, `just` and `uv`:

```sh
git clone https://github.com/OliverKrr/agent-homelab && cd agent-homelab
just setup
cp inventory.example.ini inventory.ini                 # your host and admin login
cp group_vars/all.example.yml group_vars/all.yml       # mail relay, agents, optional roles
cp secrets.example.yml secrets.yml                     # fill in, then:
ansible-vault encrypt secrets.yml                      # password in .vaultpw (chmod 600)
just check                                             # dry run with diff
just deploy
```

Then, once per agent, the login that cannot be automated (the playbook prints these steps too):

```sh
sudo -iu agent
cd ~/workspace && claude        # /login, accept the workspace trust dialog, exit
claude remote-control --name homelab-agent --spawn same-dir
                                # answer "Enable Remote Control?" with y, Ctrl+C once connected
exit
sudo systemctl start claude-remote-control-agent
```

The host now appears as a device in the Claude app.

## Day to day

| What | How |
| --- | --- |
| Renew an agent's claude.ai login | `sudo claude-login -a agent start`, open the URL, then `printf '%s\n' '<code>' \| sudo claude-login -a agent code` |
| Update Claude Code now | `just update-claude` (otherwise nightly at 04:15) |
| See open alerts | `sudo host-notify list` |
| Send yourself sample mails | `sudo host-notify test` |
| Run one role | `just deploy --tags agent_host` |

## Development

`just test` runs the secret guard's tests, `just lint` runs yamllint and ansible-lint, as CI does.

## License

MIT
