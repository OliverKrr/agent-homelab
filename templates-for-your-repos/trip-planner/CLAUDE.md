# <Trip name>

<!-- Template from agent-homelab (templates-for-your-repos/trip-planner). Replace every <...>
placeholder, delete these comments, then commit. -->

Claude Code space for planning and reporting <the trip, one sentence: where, when, who in general
terms>. Sessions run over Remote Control on the home server as the unprivileged spaces user, with
push access to this repo only. `AGENTS.md` is a symlink to this file.

## Sources and rules

The plan lives in <the plan document, e.g. a Google Doc, with its ID>; calculations (day plan,
distances, driving times, budget) in <the sheet, with its ID>. This repo explains the plan; it does
not replace it.

- Read the plan at the start of every session. On a conflict with this repo, the plan wins.
- Change in the plan only what you are asked to. Your own ideas go under the plan's ideas section,
  marked as yours. Mark nothing as decided: write "proposed for decision" until every traveller has
  agreed.
- Web checks (road closures, opening hours, seasons, permits): official sources first, with the date
  you checked. Seasonal traps go into `NOTES.md`.
- <Language for answers and findings, number and date formats of the sheet.>
- **This repo is yours: change it without asking, and commit and push each change** once it is
  complete. Stage explicit paths, `git pull --rebase`, then `git push`. If the push fails, resolve a
  conflict you can, otherwise say so and leave the commit in place.
- Work on your own: research, open pages, keep the plan and this repo current. Stop only where a
  traveller's permission or hands are needed (see "Browser"), and say exactly what to do.

## Browser

Web pages go through the `playwright` MCP tools (`browser_navigate`, `browser_snapshot`,
`browser_click` ...): a Chromium of this space's own user with a persistent profile, so sign-ins
survive across sessions. The owner sees the same browser over VNC through an SSH tunnel.

- Opening pages, searching, comparing and filling in search forms: go ahead.
- When a page needs a person (sign-in, 2FA, a captcha or bot check, a passkey, a payment approval, a
  personal confirmation), stop and say which tab and which button; continue with a fresh snapshot
  afterwards. The travellers type every password, code and payment detail and make every booking;
  you fill in everything up to that step.
- **Booking proposals:** give direct links with the dates and the number of travellers already in
  the URL, so a booking takes a few taps on a phone, plus the name, the price including taxes and the
  cancellation deadline. Leave affiliate parameters out of every link. Prepare the favourite in the
  browser up to the payment step.
- Dismiss cookie banners (decline the optional cookies) and language or currency pickers yourself.

**Personal data lives in `personal/`, which is gitignored and never leaves the host:** the
travellers' names and contact details, passport, licence, visa and booking numbers, payment data,
addresses. Places, routes, prices and opening hours are normal repo content. Read `personal/` when a
task needs it, and copy nothing from it into a committed file, a commit message or an example.
Snapshots of pages behind a login can hold personal data, which is why `.playwright-mcp/` is
gitignored too.

## Trip report

`site/` builds a static travel report (map, route, a section per stage, photos and videos) for family
and friends; how it works is in `site/README.md`. Its content and photos live in
`personal/trip-report/` because they show people. Rebuild after every content change:
`uv run --with pillow site/build.py`. Publishing it behind a password is in `site/PUBLISH.md`.

## Notes

`NOTES.md` is this trip's memory between sessions. Look there before you research a road, a place or
a booking site again.

When you found out something the next session would otherwise have to find out too (a closed road, a
site that releases its places at a certain hour, why a stage was dropped), write it there: today's
date, what you learned, and the page you have it from. A few sentences are enough. If an old note is
no longer true, correct it. Commit and push.

Booking numbers and names stay in `personal/`.
