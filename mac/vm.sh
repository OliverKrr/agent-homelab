#!/bin/bash
# The Mac's side of agent-homelab: a Debian VM that the playbook sets up like any other host.
#   vm.sh check      what is there and what is missing; changes nothing (the default)
#   vm.sh up         make the VM from mac/vm.yaml, or start it
#   vm.sh always-on  never sleep, start after a power cut, start the VM with the Mac (asks for your Mac password)
# The VM is called homelab; HOMELAB_VM=<name> takes another one.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
VM="${HOMELAB_VM:-homelab}"
missing=0

is() {  # is <what> <how to get it> <command...>
  local what="$1" fix="$2"; shift 2
  if "$@" >/dev/null 2>&1; then printf '  ok       %s\n' "$what"
  else printf '  MISSING  %s: %s\n' "$what" "$fix"; missing=$((missing + 1)); fi
}
exists()  { grep -qx "$VM" <<<"$(limactl list --quiet 2>/dev/null)"; }
answers() { limactl shell --workdir / "$VM" true </dev/null; }
at_boot() { test -f "/Library/LaunchDaemons/io.lima-vm.daemon.$VM.plist"; }
power()   { pmset -g custom | awk -v k="$1" -v v="$2" '$1 == k { found = 1; if ($2 != v) bad = 1 } END { exit !(found && !bad) }'; }
laptop()  { grep -q InternalBattery <<<"$(pmset -g batt)"; }
need_lima() { command -v limactl >/dev/null || { echo "Install Lima first: brew install lima" >&2; exit 1; }; }

check() {
  is "Lima" "brew install lima" command -v limactl
  is "VM $VM" "just mac up" exists
  is "VM $VM answers" "just mac up" answers
  is "VM $VM starts with the Mac" "just mac always-on" at_boot
  is "the Mac never sleeps" "just mac always-on" power sleep 0
  is "the Mac starts after a power cut" "just mac always-on" power autorestart 1
  if grep -q 'FileVault is On' <<<"$(fdesetup status)"; then
    echo "  note     FileVault is on: after a restart the Mac waits for your password, and the VM with it"
  fi
  [ "$missing" = 0 ]
}

up() {
  need_lima
  if exists; then answers 2>/dev/null || limactl start --tty=false "$VM"
  else limactl start --tty=false --name="$VM" "$HERE/vm.yaml"; fi
  answers && echo "VM $VM answers."
}

always_on() {
  need_lima
  laptop && { echo "This Mac has a battery: it has to keep its sleep settings, so nothing was changed." >&2; exit 2; }
  exists || { echo "No VM $VM yet: just mac up" >&2; exit 1; }
  sudo pmset -a sleep 0 disksleep 0 autorestart 1
  limactl autostart enable --condition=boot "$VM"
}

case "${1:-check}" in
  check) check ;;
  up) up ;;
  always-on) always_on ;;
  *) sed -n '2,6p' "$0"; exit 64 ;;
esac
