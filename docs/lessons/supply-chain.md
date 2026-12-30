# Supply-chain lessons

How new third-party code is allowed onto the host.

## Use one 3-day cooldown on every automatic update path

Every path that pulls new code waits until a release is at least 3 days old: the image updater
(Watchtower's `WATCHTOWER_COOLDOWN_DELAY`), npm (`min-release-age=3` in `.npmrc`), uv
(`exclude-newer = "3 days"` under `[tool.uv]`), Dependabot (`cooldown: default-days: 3`). Hijacked
releases are usually spotted and yanked within hours to two days, so the window catches most of
them; it does not depend on semver, so there are no separate major and minor counts. Keep the values
equal so no path becomes the easy way in.

In the blueprint: partly. Claude Code follows the `stable` dist-tag by default
(`claude_code_channel`), which trails `latest` by about a week; the apt sources (Debian, NodeSource,
Tailscale, Cloudflare) take updates as they are published. Apply the cooldown to the update paths of
what you add.

## A verified security fix may skip the cooldown after 24 hours

The cost of a cooldown is that a security fix waits too. Let one service take a newer image of its
own tag early when deterministic gates pass: the digest is the registry's current one and at least
24 hours old, a scanner shows the advisory fixed and nothing new at critical severity, and the
healthcheck passes after the swap, else roll back. If a model reviews the change, let it only veto:
fix service, tag and digest before it runs, so a poisoned advisory page cannot widen what the gates
allow. Pull that one image by hand rather than running a stack-wide `pull` and recreate, which skips
the cooldown for every image at once.

If another program coordinates the changes on the host, let it decide when the fix goes in, not whether it
is safe: the gates run before it is asked and again before the swap, and when it stops answering the
fix goes in without it. Otherwise a hung coordinator turns into an open vulnerability.

In the blueprint: `cve-autofix` in the `cve_watch` role (off by default; `cve_watch_decider_dir` for the
coordinator).

## A scanner misses vulnerabilities in a vendor's own packages

Trivy matches packages against the distribution's security tracker. The official nginx image installs
nginx from nginx.org's repository, which no tracker covers, so a remotely exploitable nginx bug can
leave the scan of that image empty. The same goes for any server whose image carries the vendor's own
build. Record the real versions (`nginx -v`, `mariadb --version`) next to the scan and compare them
with the vendors' advisory pages; that comparison is a job a model does well, as long as it only
reads and a script decides what to do with the answer.

In the blueprint: the inventory of `cve-scan` and the daily `cve-briefing` (`cve_watch` role).

## An advisory reported once is an advisory forgotten

A hole in the host's kernel is often public weeks before the distribution ships the fix. A watch that
reports each advisory once and then stays quiet has told you about it on the one day you could do nothing.
Keep such an advisory as an open row with the fixed version, compare that with what really runs
(`uname -r`, not the installed package: a new kernel needs a restart), and alert only when the fix has been
available for days and is still not in use. Nobody has to remember anything, and nobody gets a daily mail
about something that has to wait.

The opposite noise is the finding that never matters: a Go helper that only switches the user when a
database starts, or the npm of a base image whose app starts with node. Left in the list, a hundred of them
hide the next real one. Accept them by image and path, with a reason and an end date.

In the blueprint: `host-open.tsv` and `cve_watch_accepted` in the `cve_watch` role.

## A model that reads the open web gets web tools and nothing else

An advisory page is untrusted input, and a prompt injection acts with whatever the run may do. Give a
headless `claude -p` that reads the web `--tools "WebFetch,WebSearch"` and `--safe-mode`, an empty
working directory and a user that owns nothing; put what it needs into the prompt, and keep secrets out
of it, since a URL it fetches can carry the prompt away. Let its answer be data: a script parses one
json block, checks service names against the real list, and treats a missing or odd answer as "no".

In the blueprint: `claude_run` in the `cve_watch` role.

## Trivy unpacks images into `/tmp`, which is RAM on Debian 13

Debian 13 mounts `/tmp` as a tmpfs of half the memory. Trivy unpacks image layers and a Java database
of about 1 GB there, so on a small host every scan dies with "no space left on device" while the disk
is nearly empty. Point `TMPDIR` at a directory on disk.

In the blueprint: `cve-lib.sh` in the `cve_watch` role.

## Build-time base images escape the cooldown

`docker compose up --build` without `--pull` reuses the base image already cached on the host, so a
source-built service never sees a patched `python:*-slim` or `node:*-slim` until someone pulls it;
and a plain `pip install .` in a Dockerfile, or Go modules, have no age gate at all. Pull and
age-check base images before a rebuild, and list the paths no cooldown covers so they get looked at.

In the blueprint: `cve-autofix --rebuild` (`cve_watch` role) does this nightly for services built from
source; dependency versions still come from their lockfiles.

## A lockfile bump fixes nothing until the deploy installs from the lockfile

Updating `uv.lock` or `package-lock.json` for a security fix only helps if the host installs exactly
those versions. `pip install ./src` reads `pyproject.toml`'s ranges and keeps any dependency that is
already installed, so a venv on the host can stay on the vulnerable version through every deploy.
Install from the lock: `uv sync --frozen` or `npm ci` in an image, or, where the host has only pip,
`uv export --frozen --no-dev --no-emit-project` to a hashed requirements file and
`pip install --require-hashes -r` it before the package itself. After a dependency deploy, read the
installed versions on the host rather than trusting the deploy's success.

## Clear a Dependabot backlog with one lockfile refresh

Dependabot opens one pull request per update or group, and all of them touch the same lockfile:
merge one and the rest conflict until Dependabot rebases them. Refresh the lockfile once on the main
branch instead (`npm update`, `uv lock --upgrade`, `go get -u ./...`), run the checks, and push; the
package managers' own cooldowns still apply. Leave the covered pull requests open: Dependabot closes
them itself as up to date, while closing them by hand makes it comment on each one, and every comment
is a notification.
