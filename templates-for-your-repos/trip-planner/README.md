# Trip-planner template

A space's private repo for planning one trip and reporting it: the plan stays in your own document
and sheet, the space keeps a knowledge base of what it found out (closures, seasons, booking quirks)
and builds a static travel report with a map for family and friends.

| Path | What |
| --- | --- |
| `CLAUDE.md` | the space's rules: sources, browser, personal data, report |
| `docs/knowledge/` | route and places, bookings, tools |
| `site/` | the report builder (`site/README.md`) and publishing (`site/PUBLISH.md`) |
| `example/trip-report/` | a fictional trip to build and look at; delete it in your copy |

1. Create a private repo from this folder.
2. Fill in the `<...>` placeholders in `CLAUDE.md` and `docs/knowledge/INDEX.md`.
3. Add the space to `claude_spaces` with a browser (`browser: spaces`), deploy, add the deploy key,
   log the space in (the agent_spaces role in agent-homelab).
4. Try the report: `uv run --with pillow site/build.py example/trip-report /tmp/trip-dist`, then
   `python3 -m http.server 8766 --bind 127.0.0.1 -d /tmp/trip-dist`.

Keep the repo private: the plan and the knowledge base describe where you will be and when.
