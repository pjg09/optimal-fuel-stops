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
- **External services are used politely.** Nominatim and the public OSRM server: at most one
  request per second, an identifying User-Agent, results cached. Bulk data work happens
  offline in management commands, never inside a request.
- **Generated data is reproducible.** Any committed dataset produced by a script must be
  rebuildable by a command in this repository.
- **Original work.** Do not copy code or structure from other public solutions to this
  exercise.
- **Git.** Do not commit, push or create remotes unless asked.
- **Commit messages (ADR 0016).** Conventional Commits in English:
  `<type>(<scope>)!: <description>`, header up to 100 characters. `feat`, `fix`, `perf` and
  `revert` produce a release, `refactor`, `docs`, `test`, `build`, `ci` and `chore` do not. A
  malformed message is silently ignored by semantic-release, so get it right. No AI attribution
  of any kind: no `Co-authored-by`, no session links, no "Generated with" lines.
  `scripts/check-commit-message.sh` enforces this as a `commit-msg` hook
  (`git config core.hooksPath .githooks`) and in CI.
- **Releases are automatic.** Never create tags, GitHub releases or edit `CHANGELOG.md` by hand.
  After a release, `main` gets a `chore(release)` commit: pull before pushing again.
