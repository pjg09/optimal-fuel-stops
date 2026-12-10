#!/usr/bin/env bash
# Validates commit messages against the project convention (ADR 0016, CONTRIBUTING.md):
#   - Conventional Commits header: <type>(<scope>)!: <description>, at most 100 characters,
#     no final period, followed by a blank line when there is a body.
#   - No AI attribution: no Co-authored-by, Claude-Session or "Generated with" lines,
#     and no session links.
#
# Usage:
#   scripts/check-commit-message.sh <message-file>      # as a commit-msg hook
#   scripts/check-commit-message.sh --range <rev-range> # in CI, e.g. origin/main..HEAD
set -euo pipefail

TYPES='feat|fix|perf|revert|refactor|style|docs|test|build|ci|chore'
HEADER_RE="^(${TYPES})(\([a-z0-9][a-z0-9-]*\))?!?: [^ ]"
GIT_DEFAULT_RE='^(Merge |Revert ")'  # messages git writes itself
FORBIDDEN_RE='^[[:space:]]*(co-authored-by|claude-session|generated[- ]with)[[:space:]]*:|claude\.ai/code|generated with \[?claude'
MAX_HEADER=100

errors=0

check_message() {
  local message="$1" label="$2" header
  # Drop what git strips anyway: everything below the scissors line and comment lines.
  message="$(printf '%s\n' "$message" | sed '/^# -\{24\} >8 -\{24\}$/,$d' | grep -v '^#' || true)"
  header="$(printf '%s\n' "$message" | sed -n '1p')"

  if [[ "$header" =~ $GIT_DEFAULT_RE ]]; then
    return 0
  fi
  if ! [[ "$header" =~ $HEADER_RE ]]; then
    echo "✗ ${label}: header is not a Conventional Commit: \"${header}\"" >&2
    echo "  expected <type>(<scope>)!: <description>, type one of: ${TYPES//|/, }" >&2
    errors=$((errors + 1))
  fi
  if (( ${#header} > MAX_HEADER )); then
    echo "✗ ${label}: header is ${#header} characters long (max ${MAX_HEADER})" >&2
    errors=$((errors + 1))
  fi
  if [[ "$header" == *. ]]; then
    echo "✗ ${label}: description ends with a period" >&2
    errors=$((errors + 1))
  fi
  if [[ -n "$(printf '%s\n' "$message" | sed -n '2p')" ]]; then
    echo "✗ ${label}: the header must be followed by a blank line" >&2
    errors=$((errors + 1))
  fi
  if grep -Eiq "$FORBIDDEN_RE" <<< "$message"; then
    echo "✗ ${label}: contains AI attribution (co-author trailer, session link or 'Generated with')" >&2
    errors=$((errors + 1))
  fi
}

if [[ "${1:-}" == "--range" ]]; then
  range="${2:?usage: $0 --range <rev-range>}"
  count=0
  while IFS= read -r sha; do
    check_message "$(git log -1 --format=%B "$sha")" "commit ${sha:0:7}"
    count=$((count + 1))
  done < <(git rev-list --no-merges "$range")
  echo "Checked ${count} commit(s) in ${range}: ${errors} problem(s)."
else
  file="${1:?usage: $0 <message-file> | --range <rev-range>}"
  check_message "$(cat "$file")" "commit message"
fi

(( errors == 0 ))
