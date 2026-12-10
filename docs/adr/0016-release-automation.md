# 0016. Release automation with semantic-release and Conventional Commits

- Status: Accepted, amended by [0018](0018-style-commit-type.md) (commit types)
- Date: 2026-12-10

## Context

Versions should be published automatically when a change justifies it, and the commit history
is part of the evidence of the work. A release tool can compute the next version and the
release notes from commit messages, provided they follow a format it can parse. Two constraints
come from earlier decisions: nothing is released without a green CI run
([0014](0014-testing-strategy-and-ci.md)), and every tool is pinned to an exact stable version
([0015](0015-persistence-and-runtime.md)). Every commit in the history carries the author's
identity, with no AI attribution trailers.

The author wants the first version to be `0.0.1`, and `1.0.0` reserved for the delivery of the
exercise or for a commit that really breaks the API contract.

Facts checked on 2026-12-10:

- semantic-release 26.0.2 (published 2026-12-07) depends on `@semantic-release/commit-analyzer`
  14 and `@semantic-release/release-notes-generator` 15, which exist only as betas. 25.0.9 is the
  latest 25.x and uses the stable 13.0.1 and 14.1.1.
- Those stable plugins load `conventional-changelog-writer` 8.4.0. With the
  `conventional-changelog-conventionalcommits` preset 10.4.1, a real release run failed with
  `Missing helper: "conventional-changelog-conventionalcommits requires conventional-changelog-writer@9 or newer"`.
  Preset 9.3.1 works.
- Node 26.15.0 is the newest LTS.
- Without any tag, semantic-release starts at `1.0.0`.

## Options considered

1. **Manual versions and free-form messages.** No tooling. Versions and notes depend on memory.
2. **release-please.** Opens a release pull request that has to be merged. Releases are batched,
   and every release needs a manual step.
3. **semantic-release with Conventional Commits.** Releases on the same push that justifies it:
   tag, GitHub release and `CHANGELOG.md`. Malformed messages are ignored silently, so the format
   needs its own check.

## Decision

Option 3.

- **Format.** `<type>(<scope>)!: <description>`, header up to 100 characters, in English. Types:
  `feat`, `fix`, `perf`, `revert` (release) and `refactor`, `docs`, `test`, `build`, `ci`,
  `chore` (no release). Scope is optional, lowercase. Breaking changes use `!` or a
  `BREAKING CHANGE:` footer.
- **Versions.** SemVer tags `vX.Y.Z`. The first commit gets an annotated tag `v0.0.1` by hand,
  which is the first version and the base semantic-release counts from. This is the only tag
  created by hand. From there the standard rules apply: `fix` and `perf` bump the patch, `feat`
  the minor, and a breaking change produces `1.0.0`. At delivery, `1.0.0` comes from a commit
  whose `BREAKING CHANGE:` footer declares the API contract stable.
- **Trigger.** `.github/workflows/release.yml` runs on `workflow_run` after the workflow named
  `ci` (`.github/workflows/ci.yml`) succeeds for a push to `main`, and releases only if `main`
  still points at the commit CI tested.
- **Outputs.** Tag, GitHub release (no comments or labels on issues and pull requests), and
  `CHANGELOG.md` committed by the workflow as `chore(release): X.Y.Z [skip ci]` with the author's
  identity, as in the author's earlier project.
- **Pinned tooling.** `release/package.json` and `release/package-lock.json`: semantic-release
  25.0.9, `@semantic-release/changelog` 7.0.0, `@semantic-release/git` 11.0.1, preset 9.3.1. The
  lock file pins transitive dependencies too, where the preset incompatibility lives. GitHub
  Actions are pinned by commit SHA.
- **Format check.** `scripts/check-commit-message.sh` validates the header and rejects AI
  attribution (`Co-authored-by`, `Claude-Session`, `Generated with`, session links). It runs as a
  local `commit-msg` hook (`git config core.hooksPath .githooks`) and as the `commit-messages` job
  of `ci`, so a malformed message also blocks the release.

Verified on 2026-12-10 with real (not dry) runs of the pinned tooling against a local remote,
starting from the annotated tag `v0.0.1`:

| Commit, in order | Release |
|---|---|
| `ci: …` | none |
| `fix(stations): …` | 0.0.2 |
| `feat(optimizer): …` | 0.1.0 |
| `perf(spatial): …` | 0.1.1 |
| `refactor(api): …` | none |
| `feat(api)!: declare the route contract stable` | 1.0.0 |
| `fix(api): …` | 1.0.1 |

A previous run with the same tooling showed that a message outside the format produces no
release, and that every `chore(release)` commit carries `Pedro <pedroj1229@gmail.com>` as author
and committer.

## Consequences

- Every release is traceable to tested commits with a valid message, with notes generated from
  them.
- A `!` or a `BREAKING CHANGE:` footer published by mistake releases `1.0.0` before delivery.
  Breaking markers are reserved for real contract changes and for the delivery commit.
- The release commit lands on `main` after each release, so `git pull` is needed before the next
  push. If `main` gets branch protection, the workflow needs an exception.
- The workflow commits with the author's identity although a machine makes the commit. This is
  the author's explicit choice, documented here.
- The repository carries a small Node tool chain (`release/`) only for releases. It is not part
  of the application.
- Dependabot will propose the preset 10.x. It must be ignored until the stable plugins load
  `conventional-changelog-writer` 9, or the release notes break.
- Pending: verify the workflow end to end on GitHub after the first push. The `workflow_run`
  trigger and the GitHub release step could not be tested locally.
