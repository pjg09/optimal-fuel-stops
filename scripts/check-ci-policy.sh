#!/usr/bin/env bash
# Fails when the repository breaks the CI policy of ADR 0017 and the coverage policy of ADR 0019:
#   - every release is gated by a successful "ci" workflow,
#   - CI runs the same "make test" as local development, with no selection or skipping,
#   - no gating step is allowed to fail,
#   - "make test" enforces both coverage thresholds, and they never go down,
#   - every "# pragma: no cover" carries a reason.
# It catches the common violations, not every possible one.
#
# POLICY_BASE: commit to compare coverage thresholds against (the ratchet). Defaults to HEAD,
# so locally it compares the working tree with the last commit.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

CI_WORKFLOW=.github/workflows/ci.yml
RELEASE_WORKFLOW=.github/workflows/release.yml
errors=0

fail() {
  echo "✗ $1" >&2
  errors=$((errors + 1))
}

# Prints the lines of the given files that match an extended regex, with line numbers.
find_in() { grep -nE "$1" "${@:2}" 2>/dev/null; }

# 1. Gating steps must not be allowed to fail.
if find_in 'continue-on-error' "$CI_WORKFLOW"; then
  fail "$CI_WORKFLOW uses continue-on-error"
fi
if find_in '\|\|[[:space:]]*true' "$CI_WORKFLOW"; then
  fail "$CI_WORKFLOW swallows failures with '|| true'"
fi

# 2. CI runs tests only through "make test", without selecting tests.
if find_in '(^|[^a-z-])pytest([^a-z-]|$)' "$CI_WORKFLOW"; then
  fail "$CI_WORKFLOW calls pytest directly: run 'make test' instead"
fi
if find_in 'make test.*[[:space:]](-k|-m|--deselect)([[:space:]=]|$)' "$CI_WORKFLOW"; then
  fail "$CI_WORKFLOW selects tests"
fi
test_recipe=""
if [[ -f Makefile ]]; then
  # Recipe lines of the "test" target: from "test:" to the next line that is not a recipe.
  test_recipe="$(awk '/^test:/{in_target=1; next} in_target && /^\t/{print; next} in_target{exit}' Makefile)"
  # Only flags after "pytest" count: in "python -m pytest", -m is Python's own flag.
  if grep -nE 'pytest.*[[:space:]](-k|-m|--deselect)([[:space:]=]|$)' <<< "$test_recipe"; then
    fail "the 'test' target of the Makefile selects tests"
  fi
fi

# 3. Tests must not behave differently in CI.
mapfile -t python_files < <(git ls-files --cached --others --exclude-standard '*.py')
if (( ${#python_files[@]} > 0 )) &&
  find_in "(environ|getenv)[^)]*['\"](CI|GITHUB_ACTIONS)['\"]" "${python_files[@]}"; then
  fail "Python code reads the CI or GITHUB_ACTIONS variable"
fi

# 4. The release waits for a successful "ci" and for nothing else.
if ! grep -qE '^[[:space:]]*workflows:[[:space:]]*\[ci\][[:space:]]*$' "$RELEASE_WORKFLOW"; then
  fail "$RELEASE_WORKFLOW must be triggered by the 'ci' workflow only (workflows: [ci])"
fi
if ! grep -q "github.event.workflow_run.conclusion == 'success'" "$RELEASE_WORKFLOW"; then
  fail "$RELEASE_WORKFLOW must require a successful 'ci' run"
fi

# 5. Coverage thresholds (ADR 0019), once the Makefile has a "test" target.
# Prints the numeric value of a Makefile variable read from stdin ("NAME := 90" or "NAME = 90").
makefile_value() {
  sed -nE "s/^$1[[:space:]]*[:?]?=[[:space:]]*([0-9]+(\.[0-9]+)?)[[:space:]]*$/\1/p" | head -n 1
}
if [[ -f Makefile ]] && grep -q '^test:' Makefile; then
  if ! grep -qE -- '--fail-under=\$[({]COVERAGE_MIN[)}]' <<< "$test_recipe"; then
    fail "the 'test' target does not enforce COVERAGE_MIN with --fail-under"
  fi
  core_report="$(grep -E -- '--fail-under=\$[({]COVERAGE_CORE_MIN[)}]' <<< "$test_recipe" || true)"
  if ! grep -qE '\$[({]COVERAGE_CORE_PATHS[)}]' <<< "$core_report"; then
    fail "the 'test' target does not enforce COVERAGE_CORE_MIN on COVERAGE_CORE_PATHS"
  fi
  base_makefile="$(git show "${POLICY_BASE:-HEAD}:Makefile" 2>/dev/null || echo "")"
  for variable in COVERAGE_MIN COVERAGE_CORE_MIN; do
    value="$(makefile_value "$variable" < Makefile)"
    if [[ -z "$value" ]]; then
      fail "the Makefile does not define $variable"
      continue
    fi
    base_value="$(makefile_value "$variable" <<< "$base_makefile")"
    if [[ -n "$base_value" ]] && awk -v now="$value" -v before="$base_value" 'BEGIN { exit !(now < before) }'; then
      fail "$variable went down from $base_value to $value: thresholds never go down (ADR 0019)"
    fi
  done
fi

# 6. Every "# pragma: no cover" carries a reason: "# pragma: no cover - <reason>".
if (( ${#python_files[@]} > 0 )); then
  unexplained="$(grep -niE '#[[:space:]]*pragma:?[[:space:]]*no[[:space:]]*cover' "${python_files[@]}" 2>/dev/null |
    grep -viE 'pragma:?[[:space:]]*no[[:space:]]*cover[[:space:]]+-[[:space:]]+[^[:space:]]' || true)"
  if [[ -n "$unexplained" ]]; then
    echo "$unexplained"
    fail "'# pragma: no cover' without a reason (write '# pragma: no cover - <reason>')"
  fi
fi

if (( errors == 0 )); then
  echo "CI policy (ADR 0017, ADR 0019): OK"
fi
(( errors == 0 ))
