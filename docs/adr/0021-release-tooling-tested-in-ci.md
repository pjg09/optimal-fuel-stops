# 0021. Release tooling is tested in CI

- Status: Accepted
- Date: 2026-12-10

## Context

The release tooling ([0016](0016-release-automation.md)) runs only when a release happens, after
`ci` passes. Nothing in `ci` exercised it, so a change that breaks it passed CI in green and the
failure would surface in a real release. Two cases are known:

- The `conventional-changelog-conventionalcommits` preset 10.x breaks the release notes with the
  stable plugins ("Missing helper ... requires conventional-changelog-writer@9").
- On 2026-12-10 Dependabot opened a pull request moving semantic-release from 25.0.9 to 26.0.2.
  Its CI was green.

## Options considered

1. **Rely on review.** No cost. Exactly what let the second case through: nothing flags it.
2. **`semantic-release --dry-run` on the repository in CI.** Short, but on a pull request branch
   semantic-release stops before generating notes (it only publishes from `main`), and its
   checks need write access to the repository. It would not catch either case.
3. **Real releases against a throwaway local remote.** Install `release/` from its lock file,
   take the repository's `.releaserc.json` without the GitHub plugin, run a scripted sequence of
   commits through real releases, and check the version each commit type produces and what the
   notes contain. Runs offline in about ten seconds.

## Decision

Option 3: `scripts/check-release.sh`, run by `make release-check` in the pinned Node image and by
the `release-check` job of `ci`, so it also gates releases ([0017](0017-ci-gates-every-release.md)).

It checks, from `v0.0.1`: `ci` and `style` publish nothing, `fix` gives 0.0.2, `feat` 0.1.0, `perf`
0.1.1, and a breaking `feat` 1.0.0; the changelog has a Features section and lists breaking
changes; `style` and `ci` commits stay out of it. The published version is read from the tag each
release creates, not from log text.

Verified on 2026-12-10:

| Tooling | Result |
|---|---|
| Pinned (semantic-release 25.0.9, preset 9.3.1) | passes |
| Preset 10.4.1 | fails: "Missing helper ... requires conventional-changelog-writer@9" |
| semantic-release 26.0.2 | fails: `style` and `ci` commits appear in the changelog |

## Consequences

- A dependency update that breaks releases is caught in its own pull request.
- The semantic-release 26 regression is now documented, not only the beta dependencies that
  motivated ignoring it.
- The GitHub plugin (creating the GitHub release) is not covered: it needs the real API. The first
  release (0.1.0) failed at a step around it, pushing a git note, and was completed by hand.
- The Node version is pinned twice, in `release.yml` (setup-node) and in the `Makefile`
  (`NODE_IMAGE`). `docs/runtime-versions.md` lists both, and they must change together.
