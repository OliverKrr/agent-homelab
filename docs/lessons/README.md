# Lessons

What running Claude Code agents on a home server taught, one finding per section: what you see,
why it happens, what to do, and, where one does, which role of this blueprint handles it. Some come
from services the blueprint does not ship (a reverse proxy, a Compose stack) and apply once you run
your own. Most of these failed silently, so they are worth reading before you change the matching
role.

## Docker

- [Docker's published ports skip ufw over IPv4](docker.md#dockers-published-ports-skip-ufw-over-ipv4)
- [`docker compose restart` never applies `.env` changes](docker.md#docker-compose-restart-never-applies-env-changes)
- [A wedged but running container is never restarted](docker.md#a-wedged-but-running-container-is-never-restarted)
- [When many containers turn unhealthy at once, the host is the problem](docker.md#when-many-containers-turn-unhealthy-at-once-the-host-is-the-problem)
- [Containers can end up sharing a MAC address while every healthcheck stays green](docker.md#containers-can-end-up-sharing-a-mac-address-while-every-healthcheck-stays-green)
- [A Dockerfile `VOLUME` on baked-in content freezes it across rebuilds](docker.md#a-dockerfile-volume-on-baked-in-content-freezes-it-across-rebuilds)
- [One shared network lets every service reach unauthenticated backends](docker.md#one-shared-network-lets-every-service-reach-unauthenticated-backends)
- [nginx takes the first matching regex location, so deny rules go above `\.php$`](docker.md#nginx-takes-the-first-matching-regex-location-so-deny-rules-go-above-php)
- [A container's swap limit decays to unlimited minutes after it starts](docker.md#a-containers-swap-limit-decays-to-unlimited-minutes-after-it-starts)
- [A swap cap does not protect a container's code pages](docker.md#a-swap-cap-does-not-protect-a-containers-code-pages)
- [A hard power loss leaves NUL bytes in Docker's json-file logs, and `docker logs` stops](docker.md#a-hard-power-loss-leaves-nul-bytes-in-dockers-json-file-logs-and-docker-logs-stops)
- [Debian's `docker.io` puts `dockerd` in `/usr/sbin`, Docker's packages in `/usr/bin`](docker.md#debians-dockerio-puts-dockerd-in-usrsbin-dockers-packages-in-usrbin)
- [Docker never cleans up after itself](docker.md#docker-never-cleans-up-after-itself)
- [Back up a live SQLite database through its backup API, not as a file](docker.md#back-up-a-live-sqlite-database-through-its-backup-api-not-as-a-file)

## Ansible

- [`--skip-tags always` also skips the handler flush](ansible.md#--skip-tags-always-also-skips-the-handler-flush)
- [A bash `${#array[@]}` in a `.j2` template breaks Jinja](ansible.md#a-bash-array-in-a-j2-template-breaks-jinja)
- [`backup: true` fails on a vfat boot partition](ansible.md#backup-true-fails-on-a-vfat-boot-partition)
- [`ansible_managed` exists only in templates](ansible.md#ansible_managed-exists-only-in-templates)
- [`get_url` reports a change in check mode when the server answers 304](ansible.md#get_url-reports-a-change-in-check-mode-when-the-server-answers-304)
- [A handler that fails drops every handler after it, and the next run reports success](ansible.md#a-handler-that-fails-drops-every-handler-after-it-and-the-next-run-reports-success)

## Debian and Raspberry Pi OS

- [unattended-upgrades can match nothing for weeks while every run succeeds](debian.md#unattended-upgrades-can-match-nothing-for-weeks-while-every-run-succeeds)
- [Debian's cron ignores `CRON_TZ`](debian.md#debians-cron-ignores-cron_tz)
- [fail2ban dies on a duplicate option and stays failed while enabled](debian.md#fail2ban-dies-on-a-duplicate-option-and-stays-failed-while-enabled)
- [nginx behind Docker's NAT logs the bridge address as every client](debian.md#nginx-behind-dockers-nat-logs-the-bridge-address-as-every-client)
- [Raspberry Pi OS ships the memory cgroup controller disabled, so `mem_limit` is ignored](debian.md#raspberry-pi-os-ships-the-memory-cgroup-controller-disabled-so-mem_limit-is-ignored)
- [A memory stall never trips the hardware watchdog; earlyoom does](debian.md#a-memory-stall-never-trips-the-hardware-watchdog-earlyoom-does)
- [MemAvailable says 43 % while the host is out of memory](debian.md#memavailable-says-43--while-the-host-is-out-of-memory)
- [Raspberry Pi OS keeps the journal in RAM, so a crash takes the evidence with it](debian.md#raspberry-pi-os-keeps-the-journal-in-ram-so-a-crash-takes-the-evidence-with-it)
- [Debian 13 puts the old locale back at every boot](debian.md#debian-13-puts-the-old-locale-back-at-every-boot)
- [An alarm for host changes is read only when deploys explain themselves](debian.md#an-alarm-for-host-changes-is-read-only-when-deploys-explain-themselves)
- [In a Lima VM, `useradd` runs out of subordinate ids](debian.md#in-a-lima-vm-useradd-runs-out-of-subordinate-ids)
- [cron's short PATH and a discarded stderr hide the real fault](debian.md#crons-short-path-and-a-discarded-stderr-hide-the-real-fault)
- [A systemd path unit watches nothing behind a wildcard directory](debian.md#a-systemd-path-unit-watches-nothing-behind-a-wildcard-directory)

## Network

- [Publish a site through a Cloudflare Tunnel instead of a port forward](network.md#publish-a-site-through-a-cloudflare-tunnel-instead-of-a-port-forward)
- [Keep the tunnel token off cloudflared's command line](network.md#keep-the-tunnel-token-off-cloudflareds-command-line)
- [The dashboard creates a tunnel CNAME only where no record exists](network.md#the-dashboard-creates-a-tunnel-cname-only-where-no-record-exists)
- [Prove a host uses the tunnel with cloudflared's request counter](network.md#prove-a-host-uses-the-tunnel-with-cloudflareds-request-counter)
- [A resolver caches an early NXDOMAIN for a new name](network.md#a-resolver-caches-an-early-nxdomain-for-a-new-name)
- [Server-sent events stream through cloudflared without changing its settings](network.md#server-sent-events-stream-through-cloudflared-without-changing-its-settings)
- [Tailscale reaches a host on a line without a public IPv4](network.md#tailscale-reaches-a-host-on-a-line-without-a-public-ipv4)
- [ufw drops tailnet traffic unless it trusts `tailscale0`](network.md#ufw-drops-tailnet-traffic-unless-it-trusts-tailscale0)
- [Keep the tailnet policy in git, with tests, and push it through the API](network.md#keep-the-tailnet-policy-in-git-with-tests-and-push-it-through-the-api)
- [Trust an identity header only on a port that only the proxy's user can reach](network.md#trust-an-identity-header-only-on-a-port-that-only-the-proxys-user-can-reach)
- [Two interfaces in one subnet: a repeater makes the host lose its wired LAN route](network.md#two-interfaces-in-one-subnet-a-repeater-makes-the-host-lose-its-wired-lan-route)
- [A VM on a Mac reaches the Mac's own `127.0.0.1`](network.md#a-vm-on-a-mac-reaches-the-macs-own-127001)
- [IPv6 forwarding for an exit node can take the host's own IPv6 away](network.md#ipv6-forwarding-for-an-exit-node-can-take-the-hosts-own-ipv6-away)

## Claude Code hosting

- [A claude.ai login dies about 30 days after it was made, and refreshes do not extend it](claude-code-hosting.md#a-claudeai-login-dies-about-30-days-after-it-was-made-and-refreshes-do-not-extend-it)
- [Two concurrent token refreshes on one login kill it](claude-code-hosting.md#two-concurrent-token-refreshes-on-one-login-kill-it)
- [Workspace trust is per directory, and an untrusted workspace only shows as `activating`](claude-code-hosting.md#workspace-trust-is-per-directory-and-an-untrusted-workspace-only-shows-as-activating)
- [`NoNewPrivileges` on the Remote Control unit breaks `crontab`](claude-code-hosting.md#nonewprivileges-on-the-remote-control-unit-breaks-crontab)
- [A managed-settings hook reaches every running session at once](claude-code-hosting.md#a-managed-settings-hook-reaches-every-running-session-at-once)
- [Headless `claude -p` reads piped stdin into its prompt](claude-code-hosting.md#headless-claude--p-reads-piped-stdin-into-its-prompt)
- [Headless runs refuse writes under `.claude`](claude-code-hosting.md#headless-runs-refuse-writes-under-claude)
- [A skill fires on a headless or Remote Control host only when it is model-invocable](claude-code-hosting.md#a-skill-fires-on-a-headless-or-remote-control-host-only-when-it-is-model-invocable)
- [Idle Remote Control servers and browsers only grow, so restart them](claude-code-hosting.md#idle-remote-control-servers-and-browsers-only-grow-so-restart-them)
- [DevTools on a browser shared with another user exposes that user's files](claude-code-hosting.md#devtools-on-a-browser-shared-with-another-user-exposes-that-users-files)
- [Close idle browsers by DevTools commands received, not by traffic](claude-code-hosting.md#close-idle-browsers-by-devtools-commands-received-not-by-traffic)
- [Start browsers on demand through a socket unit](claude-code-hosting.md#start-browsers-on-demand-through-a-socket-unit)
- [A sandbox with internet still reaches the host through its sockets](claude-code-hosting.md#a-sandbox-with-internet-still-reaches-the-host-through-its-sockets)
- [Untrusted text, private data and a way out never meet in one session](claude-code-hosting.md#untrusted-text-private-data-and-a-way-out-never-meet-in-one-session)
- [An instruction test proves nothing until it fails without the instructions](claude-code-hosting.md#an-instruction-test-proves-nothing-until-it-fails-without-the-instructions)

## Supply chain

- [Use one 3-day cooldown on every automatic update path](supply-chain.md#use-one-3-day-cooldown-on-every-automatic-update-path)
- [A verified security fix may skip the cooldown after 24 hours](supply-chain.md#a-verified-security-fix-may-skip-the-cooldown-after-24-hours)
- [A scanner misses vulnerabilities in a vendor's own packages](supply-chain.md#a-scanner-misses-vulnerabilities-in-a-vendors-own-packages)
- [A model that reads the open web gets web tools and nothing else](supply-chain.md#a-model-that-reads-the-open-web-gets-web-tools-and-nothing-else)
- [Trivy unpacks images into `/tmp`, which is RAM on Debian 13](supply-chain.md#trivy-unpacks-images-into-tmp-which-is-ram-on-debian-13)
- [Build-time base images escape the cooldown](supply-chain.md#build-time-base-images-escape-the-cooldown)
- [A lockfile bump fixes nothing until the deploy installs from the lockfile](supply-chain.md#a-lockfile-bump-fixes-nothing-until-the-deploy-installs-from-the-lockfile)
- [Clear a Dependabot backlog with one lockfile refresh](supply-chain.md#clear-a-dependabot-backlog-with-one-lockfile-refresh)
