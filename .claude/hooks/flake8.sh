#!/usr/bin/env bash
# PostToolUse hook: lint the Python file that was just edited and feed any problems back to Claude (exit code 2).
file=$(jq -r '.tool_input.file_path // empty')
root="${CLAUDE_PROJECT_DIR:-$(pwd)}"
case "$file" in "$root"/*.py) ;; *) exit 0 ;; esac  # only this project's Python files
[ -f "$file" ] || exit 0

flake8="$root/venv/bin/flake8"
[ -x "$flake8" ] || flake8=$(command -v flake8) || exit 0  # no flake8 available: don't block

if ! out=$(cd "$root" && "$flake8" "$file" 2>&1); then
  printf 'flake8 reported problems in %s:\n%s\n' "$file" "$out" >&2
  exit 2
fi
