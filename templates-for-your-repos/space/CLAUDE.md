# <Space name>

<!-- Template from agent-homelab (templates-for-your-repos/space). Replace every <...> placeholder,
delete these comments, then commit. -->

Claude Code space for <purpose: one sentence on the topic this space exists for>. Sessions run over
Remote Control on the home server (device card `<session name>`, checkout `~/<name>` of the spaces
user). `AGENTS.md` is a symlink to this file, for tools that read that name.

## Sources and rules

Source of truth: <the document, sheet or site that holds the plan>. This repo explains
the plan; it does not replace it.

- Read the source of truth at the start of every session. On a conflict with this repo, the source of
  truth wins.
- In the source of truth, change only what you are asked to. Your own ideas there are proposals,
  marked as yours.
- Web checks: prefer official sources and give the date you checked.
- <Language, formats and any other house rules of this topic.>
- **This repo is yours: change it without asking, and commit and push each change** once it is
  complete. Stage explicit paths, `git pull --rebase`, then `git push`. If the push fails, resolve a
  conflict you can, otherwise say so and leave the commit in place.
- Work on your own: research, open pages, keep this repo and the source of truth current. Stop only
  where the owner's permission or hands are needed (see "Browser"), and say exactly what to do.

## Browser

Web pages go through the `playwright` MCP tools (`browser_navigate`, `browser_snapshot`,
`browser_click` ...): a Chromium of this space's own user with a persistent profile, so sign-ins
survive across sessions. The owner sees the same browser over VNC through an SSH tunnel.

- Opening pages, searching, comparing and filling in search forms: go ahead.
- When a page needs a person (sign-in, 2FA, a captcha or bot check, a passkey, a payment approval, a
  personal confirmation), stop and say which tab and which button; continue with a fresh snapshot
  afterwards. The owner types every password, code and payment detail and makes every binding
  submission; you fill in everything up to that step.
- Dismiss cookie banners (decline the optional cookies) and language pickers yourself.

**Personal data lives in `personal/`, which is gitignored and never leaves the host:** names and
contact details of other people, ID, booking and account numbers, payment data, addresses. Places,
prices and opening hours are normal repo content. Read `personal/` when a task needs it, and copy
nothing from it into a committed file, a commit message or an example. Snapshots of pages behind a
login can hold personal data, which is why `.playwright-mcp/` is gitignored too.

## Notes

`NOTES.md` is this space's memory between sessions. Look there before you research something again.

When you found out something the next session would otherwise have to find out too, write it there:
today's date, what you learned, and how you know. A few sentences are enough. If an old note is no
longer true, correct it. Commit and push.

Nothing about a person goes in there; that belongs in `personal/`.
