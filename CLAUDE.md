# agent-homelab

Public Ansible blueprint: a home for Claude Code agents on a Raspberry Pi, on a Mac (in a Debian VM), or on both.
Somebody who wants to set it up is served by the skill `setup-agent-homelab`; this file is for changing the repo.

## Commands

```sh
just lint          # yamllint and ansible-lint, as CI does
just test          # tests of the scripts; the cve-watch ones need Linux: just test-linux
just mac up        # the Debian VM to try a change in (HOMELAB_VM=<name> for a throwaway one)
```

## Rules

- **Everything holds for a stranger.** No real host, domain, address, user or person in files or commit messages.
- **A host is always Debian.** A Mac is supported through its VM (`mac/`), so a role never needs a macOS branch.
- **Only what is in real use goes in.** A role or option is added when somebody runs it, not to complete a matrix.
- **A difference between setups is a variable** with a default in the role's `defaults/main.yml` and a comment that says
  why. What most people set is also in `group_vars/all.example.yml`, what belongs to one kind of host in `examples/`.
- **Other playbooks use single roles** at a pinned commit, some by `tasks_from`. Renaming a variable, path, unit or task
  file breaks them: keep the old name working or say it in the release notes.
- **A new role** also needs its line in `playbook.yml`, the README's table, the skill's table and `references/verify.md`.
- **Prove a change on a fresh VM:** deploy twice; the second run reports `changed=0`.
- A limit you know of goes into `SECURITY.md` or the README, not only into your answer.
- Lessons (`docs/lessons/`) say what you see, why, and where the blueprint handles it.
