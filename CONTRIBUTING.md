# Contributing

How to commit in this repository. Commit messages are not just history here: they decide the next
version and become the release notes ([ADR 0016](docs/adr/0016-release-automation.md)). A message
in the wrong format is silently ignored by the release tool, so the rules below matter.

## Cheat sheet

```
<type>(<scope>): <description>        ← header, required, max 100 characters (aim for 72)
                                       ← blank line
<body>                                 ← optional: what and why, wrapped at 72
                                       ← blank line
<footer>                               ← optional: BREAKING CHANGE: ..., Refs: ...
```

```
feat(optimizer): add exact fixed-route refuelling algorithm
fix(api): reject start points outside the contiguous US
docs(adr): record the routing provider decision
```

- **type**: what kind of change it is. Required. From the list below.
- **scope**: which part of the project it touches. Optional, in parentheses, lowercase.
- **description**: what the commit does, as an imperative sentence. Required.
- An exclamation mark before the colon (`feat(api)!:`) marks a breaking change. Read
  [Breaking changes](#breaking-changes) before using it.

## One commit, one change

A commit holds one logical change that leaves the repository working: CI must pass on every
commit, not just on the last one of a push. If the description needs "and" to join two unrelated
things, it is two commits. [Splitting changes](#splitting-changes) explains how to cut them.

## Types

| Type | Use it for | Release |
|---|---|---|
| `feat` | A new capability of the service, visible to API users or in how it runs | minor (0.1.0 to 0.2.0) |
| `fix` | A bug fix | patch (0.1.0 to 0.1.1) |
| `perf` | A change that makes something faster without changing behaviour | patch |
| `revert` | Undoing an earlier commit | patch |
| `refactor` | Restructuring code without changing behaviour | none |
| `style` | Formatting only: whitespace, line breaks, import order, `ruff format` output | none |
| `test` | Adding or correcting tests only | none |
| `docs` | Documentation only (README, ADRs, docstrings) | none |
| `build` | Docker, dependencies, `pyproject.toml`, the Makefile | none |
| `ci` | GitHub Actions workflows and CI scripts | none |
| `chore` | Anything else that does not touch the application (data files, tooling) | none |

When two types seem to fit, pick the one that describes the effect for a user of the API. A
refactor that also fixes a bug is a `fix`.

## Splitting changes

How to turn a working session into commits that each tell one story.

1. **Formatting goes apart from logic.** When `ruff format` or any reformatting touches a file,
   that goes in its own `style` commit, before or after the real change, never mixed with it.
   Otherwise the diff hides the actual change among hundreds of moved lines.
2. **Renames and moves go apart from edits.** A commit that only moves files lets git detect them
   as renames. Moving and editing in one commit shows as one file deleted and another added.
3. **Tests go with the code they test**, in the same commit. A `feat` or `fix` without its test is
   incomplete, and a test without its code breaks CI for that commit.
4. **Generated files go with their source.** `uv.lock` with the `pyproject.toml` change that
   produced it, `release/package-lock.json` with `release/package.json`. Never one without the
   other.
5. **The ADR goes before the code that applies it**, in its own `docs(adr)` commit. The history
   then shows the decision first and its implementation after.
6. **Datasets go in their own commit** (`chore(data)`), apart from the code that uses them. They
   are large and would bury any code change in the diff.
7. **Nothing unrelated slips in.** Stage files by name or with `git add -p`, never with a blind
   `git add -A`, and read `git diff --staged` before committing.
8. **Order follows dependencies.** If commit B uses something commit A adds, A goes first, so
   every commit passes CI on its own.

## Scope

Optional, lowercase letters, digits and hyphens. It names the part of the project, not the file.
Scopes in use:

| Scope | Part of the project |
|---|---|
| `api` | Endpoints, serializers, error responses |
| `map` | The HTML map page |
| `optimizer` | The refuelling algorithm |
| `routing` | Routing providers (OSRM, OpenRouteService) |
| `spatial` | Corridor filtering and linear referencing |
| `stations` | Station model, import and normalization |
| `geolocation` | Locating stations (exits, intersections, centroids) |
| `places` | Resolving start and finish locations |
| `cache` | Route caching |
| `data` | Committed datasets |
| `adr` | Architecture decision records |
| `deps` | Dependency updates |
| `docker` | Images and Compose |
| `release` | Release tooling and the release workflow |

Leave the scope out when a change spans the whole project.

## Description

- Imperative mood, as if completing "this commit will...": `add`, `fix`, `remove`, not `added`
  or `adds`.
- Starts with a lowercase letter, unless it starts with a name such as `OSRM`.
- No period at the end.
- Says what changes, not how: `reject points outside the contiguous US`, not `add an if`.
- English.

## Length

| Part | Limit | Enforced |
|---|---|---|
| Header (type, scope and description together) | 100 characters, aim for 72 (GitHub truncates longer ones in lists) | Yes, 100 |
| Blank line between header and body | Required when there is a body | Yes |
| Body lines | Wrap at 72 characters | No |

## Body

Optional. Use it when the header cannot carry the reason. Explain **what** changed and **why**,
not how: the diff already shows how. Plain sentences, wrapped at 72 characters. Lists with `-`
are fine.

## Footer

Optional, after a blank line, one token per line:

- `BREAKING CHANGE: <what breaks and what to do instead>`
- `Refs: #12` for related issues or pull requests

## Breaking changes

A breaking change (an `!` after the type or scope, or a `BREAKING CHANGE:` footer) releases a new
major version. While the project is in `0.y.z`, that means **1.0.0**, which is reserved for the
delivery of the exercise or for a real change of the API contract. Do not use it for internal
changes.

## Not allowed

- No AI attribution of any kind: no `Co-authored-by` trailers, no `Generated with` lines, no
  session links.
- No tags, GitHub releases or edits to `CHANGELOG.md` by hand. The release workflow owns them.
- No `--no-verify` to skip the hook.

## Good and bad examples

| Message | Problem |
|---|---|
| `feat(optimizer): add exact fixed-route refuelling algorithm` | Correct |
| `fix(api): return 422 when no station is within range` | Correct |
| `build(deps): bump django to 6.1.5` | Correct |
| `Added optimizer` | No type, past tense |
| `feat: Add optimizer.` | Capital letter and final period |
| `feature(optimizer): add algorithm` | `feature` is not a type |
| `feat(Optimizer): add algorithm` | Scope must be lowercase |
| `fix: stuff` | Says nothing |
| `feat(api)!: rename a field` | Releases 1.0.0. Only for real contract changes |

The last two pass the automated check: their format is valid, the problem is the content. No
script can judge whether a description says something, so that part is on whoever commits.

## Checks

`scripts/check-commit-message.sh` validates the type, the scope format, the header length, the
blank line after the header, the final period of the description and the absence of AI
attribution. It runs:

- **locally**, as a `commit-msg` hook. Enable it once per clone:

  ```bash
  git config core.hooksPath .githooks
  ```

- **in CI**, on every push and pull request, as the `commit-messages` job of `ci`. A failing
  message also blocks the release.

## Automated commits

Two kinds of commits are not written by hand:

- `chore(release): X.Y.Z [skip ci]`, made by the release workflow ([After a release](#after-a-release)).
- Dependency updates opened by Dependabot every week (`build(deps): bump ...`,
  `ci(deps): bump ...`). They keep `dependabot[bot]` as their author: it is the only exception to
  commits carrying the maintainer's identity. Merge them only with a green CI.

## After a release

Each release adds a `chore(release): X.Y.Z [skip ci]` commit to `main`. Pull before pushing
again:

```bash
git pull --rebase
```

## Tests

`make test` runs the whole suite, locally and in CI, and is the only way to run it. Every new test
must run under it. See [ADR 0017](docs/adr/0017-ci-gates-every-release.md).

## Test coverage

Coverage is measured on branches, not only lines: every `if` must be taken both ways. `make test`
fails below either threshold ([ADR 0019](docs/adr/0019-test-coverage-policy.md)):

| Code | Minimum branch coverage |
|---|---|
| Core: refuelling algorithm, corridor and linear referencing, address parsing and geolocation tiers, money calculations | 100% |
| Everything else | 90% |

- The thresholds (`COVERAGE_MIN`, `COVERAGE_CORE_MIN`) and the core paths (`COVERAGE_CORE_PATHS`)
  live in the `Makefile`. Thresholds can go up, never down: CI compares them with the base commit.
- A new module that belongs to the core is added to `COVERAGE_CORE_PATHS` in the same commit that
  creates it.
- Excluded files are listed in the coverage configuration, with a reason. In code, exclude a line
  only with a reason on the same line: `# pragma: no cover - <reason>`. A bare pragma fails CI.
- A test must assert something. Running a line is not testing it.
- Mutation testing of the optimizer (`make mutation`) checks that its tests catch injected faults.
  It is slow, runs on demand, and does not gate releases.

`scripts/check-ci-policy.sh` checks the thresholds, the ratchet and the pragmas. Run it before
pushing changes to the `Makefile`, the workflows or the tests.
