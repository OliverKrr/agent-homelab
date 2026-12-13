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

## Build-time base images escape the cooldown

`docker compose up --build` without `--pull` reuses the base image already cached on the host, so a
source-built service never sees a patched `python:*-slim` or `node:*-slim` until someone pulls it;
and a plain `pip install .` in a Dockerfile, or Go modules, have no age gate at all. Pull and
age-check base images before a rebuild, and list the paths no cooldown covers so they get looked at.
