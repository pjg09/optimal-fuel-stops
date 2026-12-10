# 0018. Add the `style` commit type

- Status: Accepted
- Date: 2026-12-10
- Amends: [0016](0016-release-automation.md) (the list of commit types)

## Context

[0016](0016-release-automation.md) fixed ten commit types and left out `style`. `CONTRIBUTING.md`
now requires formatting changes (for example the output of `ruff format`) to go in their own
commit, apart from any change of behaviour, so the diff of a real change is not buried under moved
lines. That commit needs a type.

## Options considered

1. **Use `refactor` for formatting.** No change to tooling. Less precise: a reader cannot tell a
   pure reformat from a restructuring that might change behaviour.
2. **Add `style`.** Standard in Conventional Commits for changes that do not affect meaning. Needs
   the commit message check and the release notes configuration updated.

## Decision

Option 2. `style` is added to the allowed types. It produces no release and is hidden from the
release notes, like `refactor`, `docs`, `test`, `build`, `ci` and `chore`. Updated:
`scripts/check-commit-message.sh`, `.releaserc.json` and `CONTRIBUTING.md`.

Verified on 2026-12-10 with a real release run of the pinned tooling against a local remote,
from `v0.0.1`: `style(optimizer): apply ruff format` produced no release, the following
`fix(api): …` produced `0.0.2`, and its notes listed only the fix.

## Consequences

- A formatting commit says exactly what it is, and reviewers can skip it.
- Eleven types instead of ten.
