# 0017. CI gates every release, with the same test command as local development

- Status: Accepted
- Date: 2026-12-10

## Context

[0014](0014-testing-strategy-and-ci.md) requires the whole test suite to run in CI.
[0016](0016-release-automation.md) releases only after the workflow named `ci` succeeds for a push
to `main`. Two gaps remain:

- The release waits for `ci` only. A check placed in another workflow would not block a release.
- Nothing keeps the tests that run in CI equal to the tests that run locally. The usual ways they
  drift apart: the workflow keeps its own list of test commands, a test is skipped when it detects
  CI, a step is allowed to fail, or a new kind of test runs locally with a command CI never calls.

There are no tests yet, so this is the cheapest moment to fix the rule.

## Options considered

1. **A written rule only.** Free. Depends on everyone remembering it on every change.
2. **Separate CI steps per kind of test** (unit, property-based, integration), each with its own
   command in the workflow. Explicit, but every new kind of test needs a workflow change, which is
   exactly how CI falls behind.
3. **One test command, run identically in both places, plus an automated guard.** Local
   development and CI call the same `make test`, inside the same container. pytest discovers the
   tests, so a new test needs no workflow change. A script fails CI when the rule is broken.

## Decision

Option 3.

- **Every check that must block a release is a job in `.github/workflows/ci.yml`.** No other
  workflow gates a release. A red `ci` means no release.
- **One test entry point.** `make test` runs the whole suite (unit, property-based, integration)
  inside the project image ([0015](0015-persistence-and-runtime.md)). The `test` job of `ci` runs
  `make test` and nothing else. Locally, tests are run with the same command.
- **Discovery, not lists.** pytest collects tests from the configured paths. Adding a test never
  requires editing the workflow.
- **Forbidden:** test selection in CI (`-k`, `-m`, `--deselect`), calling `pytest` from the
  workflow instead of `make test`, skipping tests based on the CI environment (`CI`,
  `GITHUB_ACTIONS`), `continue-on-error` or `|| true` in `ci.yml`, and any kind of test that runs
  locally but not under `make test`.
- **Guard.** `scripts/check-ci-policy.sh` runs in `ci` and fails on any of the forbidden patterns
  it can detect: `continue-on-error` or `|| true` in `ci.yml`, a direct `pytest` call or selection
  flags in `ci.yml` or in the `test` target of the `Makefile`, Python code reading `CI` or
  `GITHUB_ACTIONS`, and a release workflow that stops depending on a successful `ci`.
- **Exception.** The smoke test against the live public routing server
  ([0014](0014-testing-strategy-and-ci.md)) is not part of `make test` and does not gate releases:
  an outage of a third-party server must not block a release. It has its own command and a
  manually triggered workflow.

## Consequences

- CI and local runs stay equal by construction, not by memory.
- The guard catches the common ways to break the rule, not every possible one (for example, a test
  directory left outside pytest's configured paths). Code review still matters.
- CI time grows with the suite, since nothing can be deselected.
- Pending, when the Django project exists: the `Makefile` with `make test`, the `test` job in
  `ci.yml`, and the smoke test with its own command and workflow.
