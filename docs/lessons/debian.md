# Debian and Raspberry Pi OS lessons

Host-level traps on Debian 13 and Raspberry Pi OS. The common thread: a service that is installed,
enabled and quiet is not necessarily doing its job.

## unattended-upgrades can match nothing for weeks while every run succeeds

Hundreds of packages pending, dozens of them security fixes, on a host whose nightly run exits 0 and
logs "No packages found that can be upgraded unattended". The stock
`Allowed-Origins { "${distro_id}:${distro_codename}"; }` expands to `a=<codename>`, but `a=` is the
archive, and on Raspberry Pi OS the archive is `stable` while `trixie` is only the codename (`n=`).
Read the real origins with `apt-cache policy`, match with `Origins-Pattern` on `codename=` (and add
the Raspberry Pi archive, which ships the kernel and firmware), and confirm with the
"Allowed origins are:" line of `unattended-upgrade --dry-run -v`. A mail on change cannot catch this
failure, since nothing changes; a pending-package count can.

In the blueprint: the `base` role's `upgrades.yml`, and `unattended-upgrades-check.sh`, a daily
watchdog that grades log age, the service result and the pending count and reports to healthchecks.io.

## Debian's cron ignores `CRON_TZ`

A crontab that sets `CRON_TZ=America/New_York` still fires in the system timezone: Debian's cron does
not implement it, as its crontab(5) says. Schedules therefore follow the host's timezone, daylight
saving included. Set the timezone you want with `timedatectl` and leave `CRON_TZ` out, and remember
that changing the host timezone moves every cron line.

## fail2ban dies on a duplicate option and stays failed while enabled

`fail2ban-client status` says `Failed to access socket path`: `is-enabled` is `enabled`,
`is-active` is `failed`, and the host has had no brute-force protection for months. A `jail.local`
made as a full copy of `jail.conf` with edits carried the same option twice in `[DEFAULT]`; fail2ban
1.1 treats that as fatal, where older versions silently took the last value. A restart handler still
reports success, because systemd accepted the restart. Keep `jail.local` to the options that differ,
and check liveness with `systemctl is-active` plus a non-zero jail count; to prove a jail works, look
for a non-zero `Total banned`.

In the blueprint: the `firewall` role's minimal `jail.local.j2`.

## nginx behind Docker's NAT logs the bridge address as every client

Every access-log line shows the same client, the Docker bridge gateway, so every nginx-fed fail2ban
jail stays at `Total banned: 0` and a per-client `limit_req` becomes one bucket shared by the whole
internet. With a published port the TCP peer nginx sees is the bridge, so `set_real_ip_from` listing
only the CDN's ranges never matches. Add the bridge range (`172.16.0.0/12`) to `set_real_ip_from`.
Behind a CDN or tunnel, host-firewall bans block nothing anyway, since traffic arrives from the
proxy: enforce at the CDN or in nginx. To spot it: `awk '{print $1}' access.log | sort | uniq -c`.

## Raspberry Pi OS ships the memory cgroup controller disabled, so `mem_limit` is ignored

`docker info` warns "No memory limit support", `docker inspect` shows `Memory=0` for a container
with `mem_limit`, and `docker stats` reports `0B / 0B`: no error anywhere. `cgroup_disable=memory`
comes from the device tree's boot arguments, not `cmdline.txt`; the firmware puts `cmdline.txt` last
and the last flag wins, so append `cgroup_enable=memory` (the older `cgroup_memory=1` is gone from
recent kernels). It needs a reboot, and a container's limit is fixed at creation, so recreate the
containers afterwards and verify in `memory.max` under `/sys/fs/cgroup`.

In the blueprint: the `raspberry_pi` role (also turns on `psi=1`).

## A memory stall never trips the hardware watchdog; earlyoom does

A small host that filled RAM and swap stayed unreachable for hours (SSH, VPN and agents gone) until
someone pulled the plug. The hardware watchdog never fired, because systemd kept feeding it while
everything else stalled. earlyoom kills the largest process early, at a few percent of available RAM
and free swap; tell it to prefer the things that grow (Claude, Chromium) and to avoid databases,
Docker, SSH and the VPN.

In the blueprint: earlyoom with a kill mailer in the `base` role (`memory.yml`).

## MemAvailable says 43 % while the host is out of memory

Load 20 on a 4 GB host, sessions time out, the disk reads 80 MB/s without pause, and `free` shows
plenty available. The swap was full. With nowhere to put idle memory, the kernel evicts the code of
running programs instead and reads it back moments later. `MemAvailable` counts that code as
reclaimable, so no check built on it fires, earlyoom included. Judge by the swap's fill level together
with the time programs wait for memory: `memory.pressure` of `system.slice` and `user.slice` under
`/sys/fs/cgroup` (`psi=1` on a Raspberry Pi). The host-wide `/proc/pressure/memory` also counts the
kernel's own reclaim and reads 6 to 7 % on a healthy host with a busy disk.

Swap in compressed RAM fills by its uncompressed size: 2 GB full held only 0.6 GB of RAM, so a larger
one was nearly free. What else helped: heavy jobs that wait until the shortage is over.

In the blueprint: `memory-short` (`base` role), used by the guard in `monitoring` and the scans in
`cve_watch`; `raspberry_pi_zram_mb` in the `raspberry_pi` role.

## Raspberry Pi OS keeps the journal in RAM, so a crash takes the evidence with it

After an unplanned reboot `journalctl -b -1` has nothing: Raspberry Pi OS ships
`Storage=volatile` for journald (`/usr/lib/systemd/journald.conf.d/40-rpi-volatile-storage.conf`)
to spare the SD card. The previous boot is still in `/var/log/syslog`, because journald forwards to
rsyslog; read that first, or keep the journal on disk with a size cap.

In the blueprint: `raspberry_pi_persistent_journal` in the `raspberry_pi` role (off by default); the
`base` role installs rsyslog.

## Debian 13 puts the old locale back at every boot

The locale you set in `/etc/default/locale` holds until the next reboot, then `C.UTF-8` is back.
On Debian 13 that file is a link to `/etc/locale.conf`, and systemd-tmpfiles recreates the link at
every boot (`L+ /etc/default/locale` in `/usr/lib/tmpfiles.d/debian.conf`). A tool that replaces the
link with a file of its own loses to it; write through the link (Ansible's `copy` with
`follow: true`) or use `localectl set-locale`.

In the blueprint: the `base` role's locale task.

## An alarm for host changes is read only when deploys explain themselves

A file-integrity checker cannot tell your own change from a stranger's, so it reports both: hundreds of
lines after every deploy and package upgrade, until nobody opens the mails. Let the deploy take part.
Look once before it changes anything and note what is unexplained, then accept at its end only what
changed in between; accepting the whole present state would also accept whatever an intruder did before
the deploy. For packaged configuration files compare with the hash dpkg recorded, so upgrades explain
themselves too. Report what comes and goes, such as a build's processes, only when two looks in a row
see it.

In the blueprint: the `host_watch` role, with `pre_tasks` and `post_tasks` in `playbook.yml`.

## In a Lima VM, `useradd` runs out of subordinate ids

After a few agents the next user fails with "Can't get unique subordinate UID range". Lima gives its first user a billion
subordinate ids, which fills the range Debian hands out from. Raise `SUB_UID_MAX` and `SUB_GID_MAX` in
`/etc/login.defs`; above Lima's block there is room.

In the blueprint: the `provision` part of `mac/vm.yaml`.

## cron's short PATH and a discarded stderr hide the real fault

cron runs root's jobs with `PATH=/usr/bin:/bin`, so a tool in `/usr/sbin` is "not found", and a script with
`2>/dev/null || true` then reports something else entirely, such as a missing login. Set the PATH inside the script, put the
tool's own error text into the alert, and test the way cron does:
`sudo env -i HOME=/root PATH=/usr/bin:/bin <script>`. Also keep a fallback outside the substitution:
`x=$(cmd) || x='[]'`, because in `x=$(cmd || echo '[]')` the failed command's output stays in `x`.

## A systemd path unit watches nothing behind a wildcard directory

`PathExistsGlob=/var/lib/app/in/*/*.json` loads, shows as active and never fires for a new file: systemd puts its watch on
the last directory before the wildcard. Write one line per directory, and add a slow timer for what slips through. Test
with two files in a row, since the first may have been picked up by the start itself.
