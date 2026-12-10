# CLAUDE.md

Guidance for Claude Code in this repository.

## Project

A Django API that takes a start and a finish location in the contiguous US and returns the
route, the cost-optimal fuel stops along it (500 mile range, 10 mpg) and the total fuel cost,
using a provided list of truck stop prices. The routing API is called at most once per request.

## Where things are

- `docs/adr/` holds every design decision. Read the relevant ADRs before changing behaviour.
- `docs/roadmap.md` tracks what is done, next and open. Update it at the end of a session.
- `docs/dataset.md` documents the price list, with verified counts.
- `CONTRIBUTING.md` defines how to commit. Read it before every commit.
- Commands and layout will be added here once the skeleton exists (ADR 0015).

## Runtime (ADR 0015)

- Everything runs in Docker Compose: the app and PostgreSQL. `docker compose up` is the single
  entry point, and `make` targets wrap every task. Do not add a second way to run the project.
- Dependencies live in `pyproject.toml` and `uv.lock`. Change them with uv and rebuild the image.
- Pin exact versions: base images with patch version, the uv image, PostgreSQL, Python packages
  through the lock file. Never use `latest` tags.
- Use the newest stable Python and PostgreSQL that every dependency supports. When touching the
  runtime, re-check against endoflife.date and PyPI and record the date in ADR 0015.
- A deprecated, end-of-life or outdated runtime component is a bug: fix it or raise it, do not
  work around it.

## Rules

- **Language.** Everything in the repository is in English: code, comments, docstrings, docs,
  ADRs, commit messages. The only exception is the author's private, git-ignored notes.
- **Decisions before code.** A non-obvious behaviour needs an ADR. New ADRs start as `Proposed`.
  Only the author accepts them. Accepted ADRs are never edited, they are superseded.
- **Verify, then claim.** Do not say something works without running it. Show failing output
  as it is. Facts written in docs (versions, limits, counts) carry the date they were checked.
- **The author must be able to explain every line.** Prefer plain, readable code over clever
  code. No dependency without a reason recorded somewhere.
- **No network in tests.** Routing responses are recorded fixtures.
- **CI gates every release and runs exactly the local tests (ADR 0017).** `make test` is the
  only way to run the suite, locally and in the `test` job of `ci`. Every new test must run under
  `make test`, and pytest must discover it without editing the workflow. Never select or skip
  tests in CI (`-k`, `-m`, `--deselect`, checks on `CI` or `GITHUB_ACTIONS`), never call `pytest`
  from the workflow, never let a gating step fail (`continue-on-error`, `|| true`). Any check that
  must block a release is a job in `ci.yml`, not a separate workflow. A red `ci` means no
  release. `scripts/check-ci-policy.sh` enforces this in CI; run it before pushing changes to
  workflows, the `Makefile` or tests. The only exception is the live routing smoke test, which
  is not part of `make test` and does not gate releases.
- **Coverage (ADR 0019).** Branch coverage: 100% on the core (refuelling algorithm, corridor and
  linear referencing, address parsing and geolocation tiers, money calculations), 90% overall,
  enforced inside `make test`. Thresholds never go down. A new core module joins
  `COVERAGE_CORE_PATHS` in the commit that creates it. `# pragma: no cover` only with a reason on
  the same line. Details in `CONTRIBUTING.md`.
- **External services are used politely.** Nominatim and the public OSRM server: at most one
  request per second, an identifying User-Agent, results cached. Bulk data work happens
  offline in management commands, never inside a request.
- **Generated data is reproducible.** Any committed dataset produced by a script must be
  rebuildable by a command in this repository.
- **Original work.** Do not copy code or structure from other public solutions to this
  exercise.
- **Git.** Do not commit, push or create remotes unless asked.
- **Read `CONTRIBUTING.md` before every commit.** It is the single source of truth for commit
  messages (types, scopes, description, lengths, breaking changes, forbidden trailers). Read it
  in full before writing the first commit of a session, and check the message against it before
  each commit. A malformed message is silently ignored by semantic-release (ADR 0016). No AI
  attribution of any kind, and never `--no-verify`. `scripts/check-commit-message.sh` enforces
  the format as a `commit-msg` hook (`git config core.hooksPath .githooks`) and in CI.
- **Releases are automatic.** Never create tags, GitHub releases or edit `CHANGELOG.md` by hand.
  After a release, `main` gets a `chore(release)` commit: pull before pushing again.
