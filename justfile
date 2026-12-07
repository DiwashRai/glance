# Glance task runner. Run `just` to list the recipes.

set windows-shell := ["pwsh", "-NoLogo", "-NoProfile", "-Command"]

export PYTHONUTF8 := "1"

run := "uv run --extra dev"

# List the recipes
default:
    @just --list

# Format, lint, types and the layout rules. Edits nothing.
check:
    {{ run }} ruff format --check .
    {{ run }} ruff check .
    {{ run }} pyright
    {{ run }} python scripts/layout.py

# Advisory report on app: length, complexity, cohesion, fan-out, comments. Never fails.
# `just health main` also shows what changed since main.
health base="":
    {{ run }} python scripts/health.py {{ base }}

# Tests
test:
    {{ run }} pytest

# Auto-fix lint issues and format the code
fix:
    {{ run }} ruff check . --fix
    {{ run }} ruff format .
