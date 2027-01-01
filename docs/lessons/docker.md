# Docker lessons

Failures met running a Docker Compose stack next to the agents on a small host. Each one was silent
until something else broke.

## Docker's published ports skip ufw over IPv4

`ufw status` shows 443 limited to an allowlist, yet any IPv4 client reaches the container. Docker
publishes a port with a DNAT rule, so the packet is routed through `FORWARD` and never meets ufw's
`INPUT` rules; the `DOCKER-USER` chain, the one place Docker leaves for you, holds only `RETURN`.
Put the same allowlist into `DOCKER-USER` for new connections entering on the internet-facing
interfaces, and reapply it whenever Docker starts, because Docker rebuilds its chains.

In the blueprint: the `firewall` role's `docker-user-guard.service` (`PartOf=docker.service`).

## `docker compose restart` never applies `.env` changes

A deploy renders a new `.env`, restarts your Compose project, and the container still runs with the old values.
`restart` only bounces the existing containers with the environment they were created with; it never
re-reads `.env` or the compose file (Ansible's `docker_compose_v2` with `state: restarted` ignores
`recreate:` too). A handler meant to apply configuration must recreate:
`docker compose up -d --force-recreate`, or `state: present` with `recreate: always`. Keep `restart`
for bouncing a process whose configuration did not change.

## A wedged but running container is never restarted

`docker ps` says `Up 3 days`, restart count 0, while the process burns every core in garbage
collection and drags the host into swap. `restart: unless-stopped` reacts only to an exit, and a
process stuck at its heap ceiling never exits. Give the runtime its own ceiling (for Node,
`--max-old-space-size`) so it crashes cleanly, put `mem_limit` above that ceiling, and add a
healthcheck in which the process reports its own condition: probe latency cannot tell a GC spiral from
a busy small host. Compose has no restart-on-unhealthy, so something outside has to act on it.

In the blueprint: the `monitoring` role's `restart-unhealthy` (a container without a healthcheck is
invisible to it, so declaring one is the opt-in).

## When many containers turn unhealthy at once, the host is the problem

A starved host (RAM and swap full) fails every healthcheck together. A restart script then issues
hundreds of `docker restart`s in a few hours, each adding load. Worse, `docker restart` marks the
container as stopped by hand before starting it; when the start half times out the mark stays, and
after the eventual hard reset `unless-stopped` leaves those containers off. Restart nothing when
several containers are unhealthy at once and report memory instead; and run
`docker compose up -d --no-recreate` a few minutes after boot to bring back anything left stopped.

In the blueprint: the storm guard in the `monitoring` role's `restart-unhealthy`
(`monitoring_storm_threshold`).

## Containers can end up sharing a MAC address while every healthcheck stays green

After an image updater recreated a database and its linked containers, the site intermittently failed
to reach its database and cache ("No route to host", seconds-long timeouts) while all containers
reported healthy. Docker derives a MAC from the IPv4 address, the updater carried old MACs across the
recreate, the containers got new addresses, and two pairs collided; the bridge flapped frames between
them. Pin `ipv4_address` per service under an explicit `ipam` subnet so the MAC is deterministic.
Check with `docker inspect` for any repeated MAC. Healthchecks that only probe loopback cannot see a
network fault, so at least one probe must cross the network to a peer.

## A Dockerfile `VOLUME` on baked-in content freezes it across rebuilds

Every deploy rebuilds the image, yet files the image ships under some path never change in the
running container. A `VOLUME` directive on that path makes Docker create an anonymous volume at first
creation, filled from the image at that moment. Anonymous volumes survive
`up -d --build --force-recreate` (only `-V` renews them), and Docker never re-copies image content
into an existing volume. Never declare `VOLUME` on a path whose content ships in the image; a bind
mount works without it.

## One shared network lets every service reach unauthenticated backends

With all services on one Compose network, any container can talk to a passwordless Redis (whose
contents a PHP app may unserialize) or to php-fpm's FastCGI port, which runs whatever PHP a client
sends because FastCGI has no authentication. A compromise of any small sidecar becomes a compromise of
the app. Put the database, cache and app server on an `internal: true` network that only the reverse
proxy also joins, and give the app a separate egress network if it needs the internet. Scripts reach
databases through `docker exec`, not the network.

## nginx takes the first matching regex location, so deny rules go above `\.php$`

Deny rules for `uploads/*.php` or a config file sat below `location ~ \.php$`, so they never ran:
an uploaded PHP file was handed to PHP-FPM, and the config file was executed. nginx evaluates regex
locations in file order and stops at the first match. Put every regex deny before the PHP location,
add `try_files $uri =404` to it so only existing files reach FPM, and check with a request for
`/uploads/x.php` that must answer 403. The trap returns whenever a location is added.

## A container's swap limit decays to unlimited minutes after it starts

`memswap_limit` equal to `mem_limit` should forbid swap, yet the container's `memory.swap.max` reads
`max` a few minutes later. With the systemd cgroup driver, runc writes the file but leaves the scope
unit at `MemorySwapMax=infinity`, and systemd rewrites every sibling scope from its unit properties
whenever any unit starts in `system.slice` (a timer, a cron job, another container). Copy each
container's limit onto its scope with `systemctl set-property --runtime`, at start and on every
container start event.

In the blueprint: `docker-swapcap.service` in the `base` role.

## A swap cap does not protect a container's code pages

Containers that cannot swap still slowed to a crawl when agent sessions and browsers filled RAM and
swap: the kernel evicted the containers' file pages, so they re-read their code from disk over and
over, healthchecks timed out and the restart loop began. Reclaim protection is a different knob: set
`MemoryLow` on each serving container's scope, and the sum on `system.slice`, since a child's
`memory.low` only counts up to its parent's. Then bound the things that grow (see the agent hosting
lessons).

In the blueprint: `container_memory_low_mb` and the `system.slice` drop-in in the `base` role.

## A hard power loss leaves NUL bytes in Docker's json-file logs, and `docker logs` stops

After a power cut, `docker logs` fails for a container with
`invalid character '\x00' looking for beginning of value`, `--tail` and `--since` included, so the
container looks log-less exactly when you need its logs. Blocks ext4 had allocated before the crash
came back as zeros, and one such line breaks Docker's reader for the whole file. Find them with
`grep -c -aP '\x00' "$(docker inspect -f '{{.LogPath}}' <container>)"`. Drop the lines before Docker
starts; on a running container rewrite the file in place (same inode), never with `sed -i` or a
rename, because dockerd keeps writing to the inode it opened.

In the blueprint: `docker-log-repair` in the `base` role, run once per boot before `docker.service`
(`docker-log-repair --check` lists damaged files at any time).

## Debian's `docker.io` puts `dockerd` in `/usr/sbin`, Docker's packages in `/usr/bin`

A check for `/usr/bin/dockerd` finds Docker CE and misses Debian's own `docker.io` package, so
whatever hangs on it is skipped without a word. Here it was the DOCKER-USER guard: on a host with
`docker.io`, a published 443 bypassed the allowlist while every deploy reported success. Test for
both paths, or for the service, and run your checks on a host built the same way as production.

In the blueprint: the `firewall` role's Docker check.

## Docker never cleans up after itself

Every build leaves cache, and every replaced image stays behind without a tag. Nobody notices until the disk is full: on
one small server it was 84 GB of cache and 80 unused images within months. Clean up by rule and on a timer, but never with
`docker system prune --volumes`: a volume whose container happens to be stopped counts as unused, and it holds your
data. When the disk fills up, ask `docker system df` first; a `du` over the whole disk takes minutes and loads a
Raspberry Pi heavily.

In the blueprint: the `disk_cleanup` role.

## Back up a live SQLite database through its backup API, not as a file

In WAL mode the newest rows may be only in the `-wal` file, and a copy reads the files at different moments, so the
backup can be torn without anything saying so. Use `sqlite3 <db> ".backup <copy>"` or your library's backup call, which
gives one consistent file, and upload that one. When you restore, delete the old `-wal` and `-shm` files next to it.
