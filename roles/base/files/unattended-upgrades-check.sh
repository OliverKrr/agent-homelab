#!/bin/bash
# Watchdog for unattended-upgrades, reported to Healthchecks.io.
#
# Why this exists: MailReport is "only-on-error" (roles/base/tasks/upgrades.yml), so a
# healthy host is silent, and silence is exactly what a broken Origins-Pattern looks
# like: nightly runs exiting 0 while matching zero packages, hundreds pending.
# A mail-on-change report cannot catch that either: there is no change.
# So the aliveness signal is inverted here — this script decides whether the
# upgrade pipeline is *healthy*, and Healthchecks turns both "unhealthy" and "this
# script stopped reporting at all" into one alert.
#
# Healthchecks check config that matches the cron job: period 1 day, grace 6 h.
# Settings: /etc/unattended-upgrades-check.conf (HC_URL, optional; ADMIN_HINT). Problems also go out
# through host-notify (key unattended-upgrades), so the watchdog is never silently
# inert: an unconfigured watchdog is the failure it guards against.
set -u

export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
HC_URL=""
ADMIN_HINT="your admin agent"
LOG=/var/log/unattended-upgrades/unattended-upgrades.log
REBOOT_FLAG=/var/run/reboot-required
# The apt-daily-upgrade timer carries RandomizedDelaySec, so a run can land
# anywhere in a ~1 h window; 36 h means "missed a whole night", not "ran late".
MAX_LOG_AGE_HOURS=36
# Steady state is a handful of pending packages from origins that are
# deliberately not auto-upgraded. 25 fires early while staying clear of that noise.
MAX_PENDING=25
# Automatic-Reboot fires nightly, so a reboot flag should never survive two nights.
MAX_REBOOT_PENDING_DAYS=2

# shellcheck source=/dev/null
. "${UNATTENDED_CHECK_CONF:-/etc/unattended-upgrades-check.conf}" 2>/dev/null || true

problems=()
details=()

now=$(date +%s)

# --- 1. Did unattended-upgrades run at all? -----------------------------------
if [ ! -f "$LOG" ]; then
  problems+=("unattended-upgrades log $LOG does not exist — has the job ever run?")
else
  age_h=$(( ( now - $(stat -c %Y "$LOG") ) / 3600 ))
  if [ "$age_h" -gt "$MAX_LOG_AGE_HOURS" ]; then
    problems+=("unattended-upgrades has not written its log for ${age_h}h (limit ${MAX_LOG_AGE_HOURS}h)")
  fi
  details+=("last log write: ${age_h}h ago")
fi

# --- 2. Did the last run fail? -----------------------------------------------
# `Result` is the systemd verdict for the last completed run of the timer's unit.
result=$(systemctl show apt-daily-upgrade.service -p Result --value 2>/dev/null || echo unknown)
if [ "$result" != "success" ] && [ "$result" != "unknown" ]; then
  problems+=("apt-daily-upgrade.service last result: ${result}")
fi
details+=("apt-daily-upgrade.service result: ${result}")

# --- 3. Are packages piling up? ----------------------------------------------
# The check that catches a pattern matching nothing. NoLocking so it never
# blocks on (or fights) a concurrent apt run; -s so it only simulates.
# A failing apt-get is a problem of its own: it lists nothing, which would look like "all up to date".
if plan=$(apt-get -s -o Debug::NoLocking=true upgrade 2>&1); then
  pending=$(grep -c '^Inst' <<<"$plan")
else
  pending=0
  problems+=("apt-get cannot plan an upgrade: $(grep -m1 '^E:' <<<"$plan")")
fi
if [ "$pending" -gt "$MAX_PENDING" ]; then
  problems+=("${pending} packages pending upgrade (limit ${MAX_PENDING}) — check that the Origins-Pattern still matches: unattended-upgrade --dry-run -v")
fi
details+=("pending upgrades: ${pending}")

# --- 4. Is a reboot stuck pending? -------------------------------------------
if [ -f "$REBOOT_FLAG" ]; then
  rb_days=$(( ( now - $(stat -c %Y "$REBOOT_FLAG") ) / 86400 ))
  if [ "$rb_days" -ge "$MAX_REBOOT_PENDING_DAYS" ]; then
    problems+=("reboot has been required for ${rb_days} days despite Automatic-Reboot")
  fi
  details+=("reboot-required: yes (${rb_days}d)")
fi

# --- Report ------------------------------------------------------------------
body=$(
  printf 'Host: %s\nChecked: %s\n\n' "$(hostname)" "$(date --iso-8601=seconds)"
  if [ "${#problems[@]}" -gt 0 ]; then
    printf 'PROBLEMS:\n'
    printf -- '- %s\n' "${problems[@]}"
    printf '\n'
  fi
  printf 'Status:\n'
  printf -- '- %s\n' "${details[@]}"
)

if [ -n "$HC_URL" ]; then
  if [ "${#problems[@]}" -gt 0 ]; then
    curl -fsS -m 10 --retry 2 -H 'Content-Type: text/plain' \
      --data-binary "$body" -o /dev/null "${HC_URL}/fail" || true
  else
    curl -fsS -m 10 --retry 2 -H 'Content-Type: text/plain' \
      --data-binary "$body" -o /dev/null "$HC_URL" || true
  fi
fi
# The mail goes through host-notify; healthchecks.io's check of the same name reports under the same key.
if [ "${#problems[@]}" -gt 0 ]; then
  printf '%s\n' "$body" | host-notify send --level orange --key unattended-upgrades \
    --source unattended-upgrades-check \
    --title "Security updates: ${problems[0]:0:90}" \
    --impact "Debian security fixes may not be installing." \
    --action "None today; if this is still open in 24 h, ask $ADMIN_HINT to look at it." \
    --status "${#problems[@]} problem(s); checked daily at 08:00" || true
else
  host-notify ok --key unattended-upgrades --source unattended-upgrades-check || true
fi

exit 0
