# Read-only checks per role

Run each over `ssh <admin>@<host>`, after the role's deploy. Each line says what passes. None of
them changes the host or prints a secret. `systemctl` runs under `sudo`, so the checks also work on
a host without a user D-Bus session.

## base
- `sudo systemctl is-active earlyoom` → `active`.
- `sudo systemctl is-enabled unattended-upgrades` → `enabled`.
- With `base_docker`: `sudo docker info --format '{{.ServerVersion}}'` prints a version;
  `sudo systemctl is-enabled docker-log-repair` → `enabled`; `sudo docker-log-repair --check` →
  `no damaged container logs`.
- With `base_sshd_hardening`: `sudo sshd -T | grep '^permitrootlogin'` → `permitrootlogin no`.
- With `base_arp_strict`: `/usr/sbin/sysctl -n net.ipv4.conf.all.arp_ignore net.ipv4.conf.all.arp_announce` → `1`, `2`.

## raspberry_pi
- `grep -o 'cgroup_enable=memory' /boot/firmware/cmdline.txt` prints the flag; it takes effect at
  the next boot, after which `cat /sys/fs/cgroup/cgroup.controllers` lists `memory`.
- With `raspberry_pi_wifi_fallback`: `sudo systemctl is-active wifi-fallback.timer` → `active`, and
  `nmcli radio wifi` → `disabled` while the cable has a link.
- With `raspberry_pi_persistent_journal`: `journalctl --list-boots | wc -l` grows past 1 after a reboot.

## notify
- `sudo host-notify test` → exit 0 and `3 test mails handed to the relay`; then ask the person
  whether they arrived. On a failure, `sudo tail -5 /var/log/msmtp.log` names the relay's answer
  (535: the relay refused the user or password).

## net_guard
- `sudo systemctl is-active net-guard` → `active`. The deploy itself tests that a user is refused on the way to the gateway.
- `sudo -u nobody curl -s -o /dev/null -m 10 -w '%{http_code}' https://github.com` → `200`: the internet stays open.

## agent_host
- Per agent: `sudo systemctl show claude-remote-control-<name> -p ActiveState,ConditionResult` →
  `inactive` with `ConditionResult=no` before the login (the unit waits for one), `active` after.
- `sudo claude-login -a <name> status` → "no credentials file" before the login.
- The secret guard is wired: `sudo python3 -c "import json; print(json.load(open('/etc/claude-code/managed-settings.json'))['hooks'])"`
  names `/etc/claude-code/secret-guard.py`.
- `sudo -iu <user> claude --version` prints a version.

## agent_spaces
- `cat /etc/claude-agents/agents.d/spaces` lists one row per space.
- Per space: `sudo systemctl is-enabled claude-space@<name>` → `enabled`.

## agent_browser
- `sudo systemctl is-active cdp-guard <name>-display <name>-vnc chromium-<name>-cdp.socket` → all
  `active`; `chromium-<name>` stays `inactive` until first use.
- `sudo -u <user> curl -s -m 30 http://127.0.0.1:<cdp_port>/json/version` prints a `"Browser"`
  line (this starts the browser); the same as any other user prints nothing.
- `sudo nft list table inet cdp_guard` shows one rule per port.

## firewall
- `sudo ufw status` → `Status: active` with the SSH allow; `sudo systemctl is-active fail2ban` → `active`.
- A fresh SSH login from the admin's machine succeeds.

## tailscale
- `tailscale status` shows the host once joined; before that, the join command from step 7.
- With a policy file and OAuth client: a second `just deploy --tags tailscale` reports the policy
  tasks unchanged. Without them the play prints "The tailnet policy is not managed here": then
  the person narrows the policy in the console (step 7).

## cloudflare_tunnel
- `cloudflared --version` prints a version; `apt-config dump | grep -c pkg.cloudflare.com` → 1 with
  unattended upgrades on.
- With a token: `sudo systemctl is-active cloudflared` → `active`, and
  `curl -s -o /dev/null -w '%{http_code}' http://<cloudflare_tunnel_metrics>/ready` → `200` (at
  least one connection to Cloudflare is up). `Provided Tunnel token is not valid` in
  `sudo journalctl -u cloudflared -n 5` means the token was copied incompletely.
- Per public hostname: a request from outside, while `curl -s http://<metrics>/metrics | grep
  total_requests` rises.

## monitoring
- `sudo claude-memory-reset status` prints a table (empty before any agent runs).
- `sudo crontab -l | grep -c '^#Ansible: \(claude memory reset\|claude browser idle\|restart unhealthy\)'`
  → 4 (3 with `monitoring_restart_unhealthy: false`).

## cve_watch
- `sudo cve-scan --no-mail` ends with `ok: <n> open, <n> new`. The first run downloads the
  vulnerability database and scans every image, so give it several minutes on a Raspberry Pi.
- `sudo crontab -l | grep -c '^#Ansible: cve-watch'` → 1, plus 1 with the briefing, plus 1 with autofix.
- With the briefing: `sudo cve-briefing --no-mail` ends with `ok`.
- With autofix: `sudo cve-autofix --dry-run --no-mail` ends with `ok` and says per service what it would do.

## host_watch
- `systemctl list-timers 'host-watch*' --no-legend | wc -l` → 2.
- `sudo host-watch show` prints nothing right after a deploy. A line it does print was there before the
  deploy: find what made that change, and let the person decide before anyone runs `accept --note`.

## disk_cleanup
- `sudo disk-cleanup --dry-run` exits 0 and lists what would go.
- `systemctl list-timers disk-cleanup.timer --no-legend | wc -l` → 1.

## host_load
- Two minutes after the deploy `sudo host-load show` prints at least one line with a number under `cpu%`.
- Each page of `host_load_pages` shows milliseconds there, each check its text.

## healthchecks
- `sudo healthchecks-ctl status` → `key ok (read-write)`; without a key it says how to add one.
