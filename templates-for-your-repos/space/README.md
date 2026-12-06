# Space template

The starting point for one space of the `agent_spaces` role: a private repo per topic that the
space's sessions own (they commit and push through the space's deploy key).

1. Create a private repo from this folder (copy it, or make it a GitHub template repo).
2. Fill in the `<...>` placeholders in `CLAUDE.md` and `docs/knowledge/INDEX.md`.
3. Add the space to `claude_spaces` (`repo: "<owner>/<repo>"`) and deploy `--tags agent_spaces`;
   add the deploy key it prints to the repo with write access, deploy again, log the space in.

Keep the repo private: the knowledge base describes your plans, and the space writes to it freely.
