#!/bin/bash
# Installed by the base role.
# Mails when earlyoom ends a process. earlyoom itself runs sandboxed (DynamicUser, ProtectSystem)
# and cannot send mail, so this follows its journal instead. Kills within 15 s go into one mail,
# with the memory picture; the processes' command lines are cut off, since an argument may carry
# something that does not belong in a mail. Unit: earlyoom-mail.service.
set -u

report() { # $1 = body file
  {
    echo
    echo "-- host memory --"
    free -m
    echo
    echo "-- largest units (MiB, RAM / swap) --"
    for d in /sys/fs/cgroup/system.slice/*/ /sys/fs/cgroup/user.slice/*/*/; do
      [ -r "${d}memory.current" ] || continue
      echo "$(( $(cat "${d}memory.current") / 1048576 )) $(( $(cat "${d}memory.swap.current" 2>/dev/null || echo 0) / 1048576 )) $(basename "$d")"
    done | sort -rn | head -10
  } >> "$1"
}

journalctl -t earlyoom -f -n 0 -o short-iso | while IFS= read -r line; do
  # "to process": at every start earlyoom also logs "sending SIGTERM when mem avail <= ...", no kill.
  case "$line" in *"sending SIG"*" to process "*) ;; *) continue ;; esac
  body=$(mktemp)
  {
    echo "earlyoom ended a process on $(hostname) because memory ran short (available RAM and free"
    echo "swap both below its limits; see /etc/default/earlyoom). Without it the host would have"
    echo "started to swap until nothing answered."
    echo
    echo "${line%%, cmdline*}"
  } > "$body"
  # whatever else earlyoom reports in the next 15 s belongs to the same event
  while IFS= read -r -t 15 more; do
    case "$more" in *"sending SIG"*" to process "*|*"exited after"*|*"escalating"*) echo "${more%%, cmdline*}" >> "$body" ;; esac
  done
  report "$body"
  name=$(sed -n 's/.*sending SIG[A-Z]* to process [0-9]* uid [0-9]* "\([^"]*\)".*/\1/p' "$body" | head -1)
  # One key for all kills: the first is mailed, more within a day only count up (host-notify).
  /usr/local/sbin/host-notify send --level orange --key earlyoom --source earlyoom \
    --title "Memory ran short: earlyoom ended ${name:-a process}" \
    --impact "That process was stopped so the host kept answering; a Claude session or browser restarts on its next use." \
    --action "None. If it happens daily, find out what keeps filling the memory." \
    --status "Handled" < "$body" || logger -t earlyoom-mail "host-notify failed"
  rm -f "$body"
done
