# agent-homelab: run from your control machine (macOS, Linux or WSL) with ansible, just and uv.

vault := "--vault-password-file .vaultpw"

# List the recipes
default:
    @just --list

# Install the Ansible collections the roles use (from the `ansible` package on PyPI, not from Galaxy)
setup:
    #!/usr/bin/env bash
    set -euo pipefail
    tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
    uv pip install --quiet --no-deps --target "$tmp" ansible
    dest=.ansible/collections/ansible_collections
    # the third is a dependency of community.general
    for c in ansible/posix community/general community/library_inventory_filtering_v1; do
        test -f "$tmp/ansible_collections/$c/MANIFEST.json"
        rm -rf "${dest:?}/$c" "$dest/${c/\//.}"-*.info
        mkdir -p "$dest/${c%/*}"
        cp -R "$tmp/ansible_collections/$c" "$dest/$c"
        echo "installed ${c/\//.}"
    done

# On a Mac: the Debian VM that is the host (check, up, always-on)
mac *args:
    ./mac/vm.sh {{args}}

# Dry run of the whole playbook (or --tags <role>) with a diff of every change
check *args:
    ansible-playbook playbook.yml {{vault}} --check --diff {{args}}

# Apply the playbook (all roles, or --tags <role>)
deploy *args:
    ansible-playbook playbook.yml {{vault}} {{args}}

# Update Claude Code on every agent now instead of at 04:15 (skips the wait for idle sessions)
update-claude:
    ansible-playbook playbook.yml {{vault}} --tags agent_host -e claude_code_update=true

# Edit the encrypted secrets.yml (run it yourself: agents on the host are kept away from the vault)
edit-secrets:
    ansible-vault edit secrets.yml {{vault}}

# Tests for the secret guard, base, memory-short, monitoring, host-notify, host-watch and the cve-watch scripts (the last only on Linux: test-linux)
test:
    uv run python -m unittest discover -s tests -v

# The same tests in a Debian container, for a control machine that is not Linux
test-linux:
    docker run --rm -v "$PWD:/repo:ro" -w /repo -e PYTHONDONTWRITEBYTECODE=1 debian:13 sh -c 'apt-get -qq update && apt-get -qq install -y jq python3-yaml >/dev/null && python3 -m unittest discover -s tests'

# yamllint and ansible-lint, as in CI
lint:
    uvx yamllint --strict .
    uvx --with ansible ansible-lint --offline
