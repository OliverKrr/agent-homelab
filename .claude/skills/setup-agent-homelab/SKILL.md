---
name: setup-agent-homelab
description: Sets up this repo's playbook on a Raspberry Pi, another Debian host, a Mac (in a Debian VM) or a Pi and a Mac together - writes the inventory and group_vars from the examples, deploys role by role with a read-only check after each, and hands over the steps that need a person (vault values, claude.ai logins, deploy keys, Tailscale approval). Use when someone wants Claude Code agents running on their own home server, Raspberry Pi or Mac mini with this repo, or wants to add a role, an agent, a space or a browser to a host it already set up.
---

# Set up agent-homelab

You run on the control machine (macOS, Linux or WSL), in a clone of this repo, and reach the host
over SSH. The person owns every secret and every account; you own the files, the commands and the
checks.

## Steps

1. **Which setup, then probe.** Ask whether the host is a Raspberry Pi or other Debian computer, a Mac, or both, and
   take `examples/pi`, `examples/mac` or `examples/pi-and-mac`. With both, the Pi serves what must always answer and the
   Mac runs the agents, unless the person says otherwise. Run `ansible --version`, `just --version`, `uv --version`
   locally. With a Mac you must be running on that Mac: read "On a Mac" in the README, tell the person its limits,
   run `just mac check`, then `just mac up`; the VM is then the host, its admin login has sudo without a password, and
   every `ssh <admin>@<host> '<command>'` below is `limactl shell --workdir / homelab bash -c '<command>'`. For any other host, with the address and admin login the person gives you:
   `ssh <admin>@<host> 'sudo -n true && echo sudo-ok; . /etc/os-release; echo $ID $VERSION_ID; uname -m; cat /proc/device-tree/model 2>/dev/null; ls /boot/firmware/cmdline.txt'`.
   If `sudo-ok` is missing, every `just` command below gets `-K` and the person types the password.
   Done when you know: Debian 12/13 or Raspberry Pi OS, arm64 or amd64, Pi model or none, whether
   `/boot/firmware/cmdline.txt` exists, and passwordless sudo yes/no.

2. **Ask for what you cannot know, in one message.** Map the wish onto variables with the table
   below and ask only what is left open: the agents (names, what each is for, a private workspace
   repo or a plain directory), whether any agent browses the web, spaces wanted, the mail relay and
   address, Tailscale (existing tailnet, tag in the policy), healthchecks.io, the timezone. Done when
   every enable flag in `group_vars/all.example.yml` has a yes or no from the person or from step 1.

   | The person wants | Variables |
   | --- | --- |
   | an agent on the phone | one `claude_agents` entry; its own user, workspace and login |
   | that agent to browse | an `agent_browsers` entry with the same `user`, `browser:` on the agent, `browser_viewer_user: <admin>`, `enable_agent_browser` |
   | several topics, one login each, cheap to add | `enable_agent_spaces`, one `claude_spaces` entry per topic (they share the `spaces` user, so at most one browser between them) |
   | the agents kept off the home network | `enable_net_guard` (on in the Mac examples); a way out for one user in `net_guard_allow`, after that user exists |
   | a Raspberry Pi | `enable_raspberry_pi` in its `host_vars`, only when `/boot/firmware/cmdline.txt` exists |
   | no containers | `base_docker: false`, `enable_monitoring` keeps only the memory reset |
   | reach it from outside home | `enable_tailscale`, a `tailscale-policy.hujson` from the example with their login in `tests`; `enable_firewall` only after Tailscale works (step 6) |
   | a Raspberry Pi on cable that also has Wi-Fi set up | `raspberry_pi_wifi_fallback: true` |
   | to hear about break-ins or changes nobody ordered | `enable_host_watch`; `host_watch_trusted_networks` when they log in over SSH from outside the LAN and the tailnet |
   | known vulnerabilities in the containers found, or fixed | `enable_cve_watch` alone scans and mails; `cve_watch_stack_dir` plus the token adds `cve_watch_briefing`, then `cve_watch_autofix` once a dry run looks right |
   | to know afterwards why something was slow | `enable_host_load`, `host_load_pages` |
   | images built on the host, or a small disk | `enable_disk_cleanup` |
   | publish a site from it | `enable_cloudflare_tunnel`, `firewall_https_sources` at `[lan]` at most |

3. **Write the local files.** `cp -R examples/<setup>/. .` and
   `cp group_vars/all.example.yml group_vars/all.yml`, then fill them from steps 1-2, what holds for one
   host only in `host_vars/<host>.yml`; every port,
   display and user in `agent_browsers` is unique. Run `just setup`. Done when both files hold no
   `example.com` value the person did not choose, and `ansible homelab -m ping` answers `pong`.

4. **Hand over the secrets.** `cp secrets.example.yml secrets.yml` and tell the person which keys
   their choices need and where each value comes from (reference below). They fill the file, create
   `.vaultpw` (`chmod 600`), and run `ansible-vault encrypt secrets.yml` themselves; you read neither
   file back. Done when `head -1 secrets.yml` starts with `$ANSIBLE_VAULT` and `.vaultpw` exists.

5. **Deploy role by role, in the playbook's order** (`firewall` is last there too), skipping roles
   switched off: for each, `just check --tags <role>`, read the diff, `just deploy --tags <role>`,
   then its read-only checks from [references/verify.md](references/verify.md). On a fresh host the
   check of `base` fails (check mode needs `python3-apt`, which `base` installs), and so does any
   check whose task needs a package that role or an earlier one installs: read that role's
   `tasks/main.yml` instead of the diff, deploy, then run the check again, which must show
   `changed=0`. A space with a `repo` stops the `agent_spaces` deploy on purpose with "Deploy keys
   to register", and an agent's workspace repo prints its key and carries on: copy the printed keys
   to the step 7 list and go on with the next role; the role deploys cleanly once the keys are added. Done when every enabled role has deployed
   with `failed=0` (that one stop aside) and passed its checks.
   Report each failed check with its output; fix it before the next role, unless only the person
   can (a password, an account): then it goes on the step 7 list and you carry on.

6. **Firewall last.** `firewall_ssh_from` holds every network the person administers from: the
   LAN, plus the address this session comes from (`ssh <admin>@<host> 'echo $SSH_CLIENT'`, first
   field) when that is outside it; Tailscale is trusted by the role anyway. Hold an SSH connection
   open while `just deploy --tags firewall` runs (`ssh <admin>@<host> sleep 900 &`), then log in
   afresh. Done when a fresh SSH login succeeds with `sudo ufw status` showing `Status: active`.

7. **Hand over the person's steps**, as one numbered list with the exact commands:
   - each agent and space: `sudo claude-login -a <name> start`, open the URL, sign in with that
     agent's claude.ai account, then `printf '%s\n' '<code>' | sudo claude-login -a <name> code`;
     the unit starts by itself and the device appears in the Claude app;
   - each workspace or space repo: the deploy key the play printed, added with write access, then
     `just deploy --tags <role>` again;
   - Tailscale without an auth key: `sudo tailscale up --advertise-tags=<tags> --hostname=<host>`
     and the URL it prints; exit node or routes: approve them in the admin console;
   - Tailscale without a policy OAuth client: paste `tailscale-policy.hujson` in the admin console
     (Access controls); the default policy lets every tailnet device reach every port of the host;
   - a tunnel: create it in the Cloudflare dashboard (Zero Trust, Networks, Tunnels), put its token
     into `secrets.yml` with `just edit-secrets`, `just deploy --tags cloudflare_tunnel`, then add a
     public hostname per site pointing at the local service;
   - each browser: `ssh -L <vnc_port>:127.0.0.1:<vnc_port> <admin>@<host>`, a VNC viewer on
     `localhost:<vnc_port>`, and signing in to the sites that agent needs;
   - with a Mac: `just mac always-on` in a terminal (it asks for the Mac password), and `just mac check` after the
     next restart;
   - with `enable_raspberry_pi`: a reboot when convenient (the kernel flags apply at boot);
   - anything from step 5 that only they can fix (the relay password: `just edit-secrets`, then
     `just deploy --tags notify` and `sudo host-notify test`).
   - optional: a small knowledge base for the sessions that will maintain this host (README, "Give your server's
     Claude a memory"). Offer it, in a private repo of theirs, built the way they want it.
   Done when the person has the list; after their logins, `sudo claude-login -a <name> status`
   shows each unit `active`.

## Reference

**Where the secret values come from** (only the keys the enabled roles use):
- `smtp_password`: the relay's password; for Gmail an app password (needs 2-step verification on
  the account), with `smtp_host: smtp.gmail.com`, port 587.
- `tailscale_authkey`: optional; admin console, Settings, Keys, a tagged auth key with the tags in
  `tailscale_tags`. Empty: the person joins by hand in step 7.
- `tailscale_policy_client_id`, `tailscale_policy_client_secret`: optional; admin console, Settings,
  Trust credentials, an OAuth client with the `policy_file` scope. Empty: the policy is pasted by hand.
- `cloudflare_tunnel_token`: optional at first; the tunnel's token from the dashboard, the long
  string in its install command. Empty: cloudflared is installed and waits (step 7).
- `cve_watch_claude_token`: only with the CVE briefing or autofix; they run `claude setup-token` on
  their own machine and paste the token it prints. The runs count against that account's usage.
- `healthchecks_api_key`: a read-write API key of their healthchecks.io project (Settings, API
  Access).

**Secrets stay with the person.** Write the values neither into chat nor into a file; when a check
needs one, the person runs it. The vault password goes into `.vaultpw` by their hand. If a command
would print a secret, run the version that prints its status instead (`claude-login status`,
`healthchecks-ctl status`).

**Adding to a host already set up** (an agent, a space, a browser, a role): edit `group_vars/all.yml`
or that host's `host_vars` file, then step 5 for the affected roles only, then the matching items of step 7.
