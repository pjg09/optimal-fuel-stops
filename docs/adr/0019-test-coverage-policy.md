# 0019. Test coverage policy

- Status: Accepted
- Date: 2026-12-10

## Context

[0014](0014-testing-strategy-and-ci.md) asks for coverage to be reported and
[0017](0017-ci-gates-every-release.md) makes `make test` the single gate for releases, but no
level of coverage is required. There is no universal standard: 80% of lines is a common
convention, and a percentage alone can mislead, because a test that runs a line without checking
its result still counts it as covered.

The core of this project is decision logic: the refuelling algorithm decides at every station
whether to buy just enough or fill the tank, the corridor decides which stations count, the
address parser decides which tier applies. Line coverage can reach 100% without ever taking the
`else` of those decisions. A wrong branch there produces a wrong answer, not a crash.

Checked on 2026-12-10 with coverage.py 7.18.0 on a sample project: with `branch = true`,
`coverage report --fail-under=90` exits with status 2 below the threshold, and
`coverage report --include="<path>/*" --fail-under=100` applies a threshold to a subset of files
("Coverage failure: total of 67 is less than fail-under=100").

## Options considered

1. **No threshold, report only.** Visible, enforced by nobody.
2. **One line-coverage threshold (for example 80%).** Common and simple. Blind to untested
   branches, and equally strict with the algorithm and with framework glue.
3. **Branch coverage with two thresholds**: 100% for the core, 90% overall, enforced inside
   `make test`, plus a ratchet so thresholds never go down. Strictest where errors are silent,
   tolerant where tests would add little.
4. **Coverage of changed lines only (diff coverage).** Useful in large legacy codebases. Adds a
   tool, and in a new, small codebase overall thresholds already cover new code.

## Decision

Option 3, plus mutation testing of the optimizer as a non-gating check.

- **Branch coverage** (`branch = true`), not only lines.
- **Core, 100%.** The refuelling algorithm, corridor filtering and linear referencing, address
  parsing and the geolocation tiers, and money calculations. Their exact paths are listed in the
  `Makefile` (`COVERAGE_CORE_PATHS`) when the code exists.
- **Overall, 90%.** Django views, serializers and the rest of the application.
- **Exclusions only in configuration, with a reason**: migrations, settings, `wsgi.py`,
  `asgi.py` and `manage.py`. In code, `# pragma: no cover` is allowed only with a reason on the
  same line: `# pragma: no cover - <reason>`.
- **Enforced inside `make test`.** After the suite, two coverage reports run with
  `--fail-under`: one on everything with `COVERAGE_MIN`, one on the core paths with
  `COVERAGE_CORE_MIN`. Both values live in the `Makefile` and nowhere else. Below either
  threshold, `make test` fails locally and in CI, and there is no release.
- **Guarded.** `scripts/check-ci-policy.sh` fails when the `test` target lacks either coverage
  report, when a threshold is lower than in the base commit (the ratchet), or when a
  `# pragma: no cover` has no reason.
- **Visible.** The coverage table goes to the GitHub Actions job summary. No external service.
- **Mutation testing of the optimizer** (mutmut): it injects small faults into the code (for
  example `<` turned into `<=`) and checks that some test fails. It measures whether tests check
  results, not just whether they run lines. It is slow, so it runs with its own command and a
  manually triggered workflow, does not gate releases (like the live routing smoke test of 0017),
  and its score is published in the README with the date.

## Consequences

- An untested branch in the core blocks a release.
- Lowering a threshold to turn CI green is caught by the ratchet. Raising it is always allowed.
- 100% on the core can demand a test for a defensive branch. That is intended: in the core, a
  branch nobody can test should not exist.
- Coverage still cannot tell a test with assertions from one without them. Mutation testing
  covers that for the optimizer only.
- Pending, with the Django project: the coverage configuration in `pyproject.toml`, the
  thresholds and core paths in the `Makefile`, the job summary, and the mutation command and
  workflow. mutmut support for the project's Python version is not verified yet.
