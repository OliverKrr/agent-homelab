# agent-homelab: run from your control machine (macOS, Linux or WSL) with ansible, just and uv.

vault := "--vault-password-file .vaultpw"

# List the recipes
default:
    @just --list

# Install the Ansible collections the roles use
setup:
    ansible-galaxy collection install -r requirements.yml -p .ansible/collections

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

# Tests for the secret guard hook
test:
    uv run python -m unittest discover -s tests -v

# yamllint and ansible-lint, as in CI
lint:
    uvx yamllint --strict .
    uvx --with ansible-core ansible-lint
