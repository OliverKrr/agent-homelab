# Security

This repo sets up hosts that hold claude.ai logins, deploy keys and browser sessions, so a flaw in a
role can expose more than the host.

## Reporting a vulnerability

Report it privately through GitHub: the repo's **Security** tab, **Report a vulnerability**. Please
do not open a public issue for it. Include the role or file, what an attacker can do, and the
conditions (which variables, which network position).

## Scope

In scope: the roles, their defaults and templates, the secret guard (`roles/agent_host`), the setup
skill's instructions where following them leaves a host exposed, and the CI workflow.

Out of scope: Claude Code, Tailscale, Cloudflare, Docker or Debian themselves (report those
upstream), and hosts whose configuration deliberately departs from the documented defaults.

## What the defaults assume

- Agents run as separate unprivileged users; none is in the `docker` group, since that group is
  root.
- Nothing but SSH answers from outside the host unless you add HTTPS sources; browsers' DevTools and
  VNC listen on loopback only.
- With Tailscale, the firewall trusts `tailscale0`, so the tailnet policy is the filter: start from
  `tailscale-policy.example.hujson`.
- Secrets live in an Ansible vault on your control machine and are rendered root-only on the host.

## Known limitations

Deliberate trade-offs or open work; a fix for any of them is welcome.

- **Spaces share one user**, so a compromised space can read the other spaces' logins and deploy
  keys. A topic with anything sensitive gets its own agent (its own user).
- **The DOCKER-USER guard covers 443 only.** Any other port a container publishes bypasses ufw
  (Docker's DNAT); publish such ports on `127.0.0.1` or behind the reverse proxy.
- **Third-party apt repositories** (NodeSource, Tailscale, Cloudflare) are trusted on first use, not
  pinned to their own packages, and updated unattended.
- **The secret guard is a speed bump, not a boundary:** it checks Claude Code's file and shell tools,
  not MCP tools, so an agent's own browser can still open `file://` paths in its home.
- **`host_watch` is an alarm, not a lock.** Someone with root can switch it off or accept their own
  change; data being read, UDP ports and processes that live less than 5 minutes stay unseen.
- **The CVE briefing sends the inventory out.** Component versions, open findings and your exposure notes
  go to the model, and a prompt injection on a page it reads could put them into a URL it fetches.
  Leave `cve_watch_briefing` off if that is too much.
- **The CVE autofix trusts Docker Hub and Trivy.** Its gates catch a young, swapped or visibly worse
  image; a compromise that nobody has noticed after 24 hours passes them. A service without a
  healthcheck is only checked for staying up.
- **`net_guard` holds users, not containers or root.** It filters what the host itself sends; traffic that Docker
  forwards from a container passes it. In a VM on a Mac, root reaches the home network and even the Mac's own `127.0.0.1`.
- **healthchecks.io ping URLs** sit in root scripts that every local user can read; an agent could
  send a false "healthy" ping.
- **The admin login is in the `docker` group**, which is root-equivalent: anything running as the
  admin, an admin Claude session included, can become root without a password.
- **Remote Control units are not sandboxed** beyond running as their own user (no `PrivateTmp`,
  `ProtectSystem`); `NoNewPrivileges` is off because it breaks `crontab` for the agents.

