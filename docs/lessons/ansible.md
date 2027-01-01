# Ansible lessons

Traps in Ansible itself. All of them end with a run that reports success.

## `--skip-tags always` also skips the handler flush

A tag-scoped run with `--skip-tags always` copies new source, notifies a rebuild handler, and ends
without running it; the next run sees no change and notifies nothing, so the rebuild never happens.
Ansible tags its implicit end-of-play handler flush `always` as well. Use the flag only for tags that
notify no handler, or give the tag its own `meta: flush_handlers` task carrying the same tag. Plain
`--tags` runs are unaffected.

In the blueprint: tasks whose effect must land in a tag-scoped run restart their unit inline instead
of through a handler (the `firewall` role's DOCKER-USER guard, for one).

## A bash `${#array[@]}` in a `.j2` template breaks Jinja

Templating a shell script fails with `Missing end of comment tag`: brace-hash opens a Jinja comment,
and bash uses exactly that for array length. Wrap the script body in a Jinja raw block and keep the
lines that need real variables outside it. Do not name the raw tags in a shell comment in the same
file: Jinja reads them there too, and the rest of the file ships unrendered while the task reports
`changed`. Verify by grepping the deployed file for `{{` and `{%`, not by rereading the source.
Better still, make the script a plain file that reads its few settings from a file in `/etc`: then
Jinja never sees it, and tests can run it as it is.

In the blueprint: `base/files/unattended-upgrades-check.sh` (bash arrays) is such a plain file;
`base/templates/docker-swapcap.sh.j2` (a Go-template `docker inspect` format) uses a raw block.

## `backup: true` fails on a vfat boot partition

`lineinfile` with `backup: true` on `/boot/firmware/cmdline.txt` fails with Errno 22: Ansible's
backup file name contains `:` and `@`, which FAT rejects. It fails before writing, so the boot file
survives, but the change never applies either. Make the backup yourself with a `command: cp ...` task
and `creates:`, which also keeps the first, pristine copy.

In the blueprint: the `raspberry_pi` role.

## `ansible_managed` exists only in templates

`{{ ansible_managed }}` renders in a `template` task but fails a `copy` task whose `content` uses it.
In `copy` content, write the header as plain text.

In the blueprint: inline units and config files written with `copy` carry a literal
"Managed by agent-homelab (Ansible)" line.

## `get_url` reports a change in check mode when the server answers 304

For a file that already exists, `get_url` sends `If-Modified-Since`; a server that honours it
answers 304 with no body, and in check mode the module compares that empty body with the file and
reports `changed`. Real runs stay unchanged, so only `--check` lies, on every run. Fetch such files
once (guard the task on the file existing) when a package keeps them current anyway, as Tailscale's
does for its keyring.

In the blueprint: the `tailscale` role's repository tasks.

## A handler that fails drops every handler after it, and the next run reports success

One handler fails (a container that does not start), and the play stops before the others. Their files are already in
place, so the next run finds nothing changed, notifies nobody and ends with `failed=0`, while services still run their
old code. After a failed handler, look up what the `changed` tasks of that run had notified and do it by hand, or
restart in a task that compares instead of a handler. A green second run proves nothing here; compare what runs with
the repo.

In the blueprint: the delicate restarts (`net_guard`, the DOCKER-USER guard) are tasks, not handlers.
