#!/usr/bin/env bash
# Tests the pinned release tooling end to end (ADR 0021).
#
# Installs release/ exactly from its lock file, then runs real releases with the repository's
# .releaserc.json (minus the GitHub plugin, which needs the GitHub API) against a throwaway local
# remote, and checks the version each commit type produces and the generated notes. A broken
# plugin or preset fails here, in CI, instead of in a real release.
#
# Runs in the pinned Node image: make release-check
set -euo pipefail

repo="$(git rev-parse --show-toplevel)"
npm ci --prefix "$repo/release" --no-audit --no-fund > /dev/null

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# The real configuration without the plugin that talks to GitHub.
node -e '
  const config = require(process.argv[1]);
  config.plugins = config.plugins.filter(
    (plugin) => (Array.isArray(plugin) ? plugin[0] : plugin) !== "@semantic-release/github");
  console.log(JSON.stringify(config));
' "$repo/.releaserc.json" > "$work/releaserc.json"

export GIT_AUTHOR_NAME="Release Check" GIT_AUTHOR_EMAIL="release-check@example.invalid"
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"

git init --quiet --bare --initial-branch=main "$work/remote.git"
git clone --quiet "$work/remote.git" "$work/clone" 2> /dev/null
cd "$work/clone"
git checkout --quiet -b main
cp "$work/releaserc.json" .releaserc.json
echo "base" > file.txt
git add --all
git commit --quiet -m "chore: initial commit"
git tag -a v0.0.1 -m "First version"
git push --quiet origin main v0.0.1

failures=0

# Commits a change with the given message, runs a release, and compares the published version.
# The published version is read from the tag the release creates, not from log text, which
# changes between semantic-release versions.
expect_release() {
  local message="$1" expected="$2" output tags_before new_tags published
  echo "$message" >> file.txt
  git add --all
  git commit --quiet -m "$message"
  git push --quiet origin main
  tags_before="$(git tag --list 'v*' | sort)"
  if ! output="$("$repo/release/node_modules/.bin/semantic-release" --no-ci \
    --repository-url "file://$work/remote.git" 2>&1)"; then
    echo "$output"
    echo "✗ semantic-release failed on \"$message\"" >&2
    exit 1
  fi
  new_tags="$(comm -13 <(echo "$tags_before") <(git tag --list 'v*' | sort))"
  if (($(grep -c . <<< "$new_tags") > 1)); then
    echo "✗ \"$message\" created more than one tag: ${new_tags//$'\n'/ }" >&2
    exit 1
  fi
  published="${new_tags#v}"
  published="${published:-none}"
  if [[ "$published" == "$expected" ]]; then
    echo "✓ ${message} -> ${published}"
  else
    echo "✗ ${message} -> ${published} (expected ${expected})" >&2
    failures=$((failures + 1))
  fi
}

# Expected behaviour from ADR 0016 and ADR 0018.
expect_release "ci: change the pipeline" none
expect_release "fix(api): correct a bug" 0.0.2
expect_release "feat(api): add a capability" 0.1.0
expect_release "style(api): reformat the code" none
expect_release "perf(api): make something faster" 0.1.1
expect_release "feat(api)!: change the contract" 1.0.0

check_notes() {
  local description="$1" pattern="$2" should_match="$3"
  if grep -qE "$pattern" CHANGELOG.md; then found=yes; else found=no; fi
  if [[ "$found" == "$should_match" ]]; then
    echo "✓ CHANGELOG.md ${description}"
  else
    echo "✗ CHANGELOG.md ${description}" >&2
    failures=$((failures + 1))
  fi
}
check_notes "has a Features section" '^### Features' yes
check_notes "lists breaking changes" 'BREAKING CHANGES' yes
check_notes "hides style commits" 'reformat the code' no
check_notes "hides ci commits" 'change the pipeline' no

if ((failures > 0)); then
  echo "Release tooling check: ${failures} problem(s)." >&2
  exit 1
fi
echo "Release tooling check: OK"
