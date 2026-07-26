# Semantic Release Design

## Goal

Replace manual production tag creation with semantic-release so qualifying
Conventional Commits merged to `main` automatically produce a stable semantic
version, a matching multi-platform GHCR image, and a GitHub Release with
generated notes.

Git tags and GitHub Release notes are the sole version history. The automation
does not publish an npm or Python package, update the version in
`pyproject.toml`, create `CHANGELOG.md`, or push release commits.

## Existing release baseline

The repository already has:

- CI for pull requests and pushes to `main`, with shared Python and frontend
  validation followed by a non-publishing container build.
- A tag-triggered release workflow that validates `vMAJOR.MINOR.PATCH` tags,
  reruns quality checks, publishes a multi-platform GHCR image, and creates a
  GitHub Release.
- Conventional Commit-style history using types such as `feat`, `fix`, `docs`,
  `test`, `build`, and `ci`.
- An existing `v0.1.0` tag on `main`, which semantic-release can use as its
  initial release boundary.
- A private `package.json` used for frontend tooling and a Python project
  manifest whose current version is `0.1.0`.

The existing production image is
`ghcr.io/jakechentw/landlord-line-bot`.

## Release policy

Only `main` is a release branch. The initial implementation does not support
prerelease branches or distribution channels.

semantic-release uses Conventional Commits to select the next version:

- `fix` produces a patch release.
- `feat` produces a minor release.
- A `BREAKING CHANGE` footer or breaking `!` marker produces a major release.
- Commit types such as `docs`, `test`, `ci`, `build`, and `chore` do not produce
  a release by default.

Tags use semantic-release's `v${version}` format. The existing `v0.1.0` tag is
the source of truth for the first automated version calculation.

## Workflow architecture

The normal release path is part of the existing CI workflow:

1. A push to `main` starts the existing reusable Python and frontend quality
   checks.
2. The existing non-publishing container build runs after those checks.
3. A release job runs only for a successful push to `main`; it never runs for a
   pull request.
4. The release job checks out full history and tags, installs the locked npm
   dependencies, authenticates to GHCR, configures QEMU and Buildx, and runs the
   repository-local semantic-release binary.
5. semantic-release analyzes commits since the latest matching tag. If no
   release-bearing commit exists, it exits successfully without publishing an
   image, tag, or GitHub Release.
6. For a qualifying release, semantic-release generates notes and invokes the
   container publisher before the GitHub publisher.
7. The container publisher pushes all required image tags. Only after it
   succeeds does the GitHub plugin create the GitHub Release.

The release job receives only the permissions required to publish:
`contents: write` for the Git tag and GitHub Release and `packages: write` for
GHCR. Read-only CI jobs keep their existing least-privilege permissions. GitHub
issue and pull-request comments are disabled so the release job does not need
`issues: write` or `pull-requests: write`.

The workflow uses the repository-provided `GITHUB_TOKEN`; it introduces no
personal access token, GitHub App credential, npm token, or custom registry
secret.

## semantic-release configuration

`release.config.cjs` is the explicit release contract. It declares:

- `branches: ["main"]`
- `tagFormat: "v${version}"`
- the Conventional Commits analyzer
- the matching release-notes generator
- the container publication command
- the GitHub Release plugin

Declaring the plugin list explicitly prevents semantic-release's default npm
publisher from running. The container publication plugin precedes the GitHub
plugin in the publish lifecycle, so a failed container push cannot create a
GitHub Release.

semantic-release and every directly configured plugin are pinned in
`package-lock.json` through normal npm development dependencies. CI executes
the local locked binary rather than downloading an unpinned package at release
time.

## Container publication

A focused repository script accepts the semantic-release version and Git
commit, validates them, and publishes the existing Docker build for
`linux/amd64` and `linux/arm64`.

For stable version `1.2.3`, the publisher creates:

- `ghcr.io/jakechentw/landlord-line-bot:1.2.3`
- `ghcr.io/jakechentw/landlord-line-bot:1.2`
- `ghcr.io/jakechentw/landlord-line-bot:1`
- `ghcr.io/jakechentw/landlord-line-bot:sha-<full-git-sha>`
- `ghcr.io/jakechentw/landlord-line-bot:latest`

The script rejects malformed versions and commit identifiers before invoking
Docker. It records the immutable image digest in the GitHub Actions job summary.
Generated GitHub Release notes describe the commits in the release; the
deployment operator obtains the immutable image digest from the workflow
summary.

The script is idempotent for the same version and commit. Normal publication
and recovery of the newest stable tag replace the same mutable tag references
with the same source build rather than inventing a new version. Its explicit
immutable-only recovery mode publishes only the exact-version and full-SHA
tags.

## Recovery path

semantic-release creates and pushes the Git tag before it invokes publish
plugins. Consequently, an image publication failure can leave a version tag
without its GHCR image or GitHub Release.

The standalone release workflow remains as an explicit recovery entry point,
but it no longer handles normal releases. An authorized operator manually
dispatches the workflow from `main` with an existing exact
`vMAJOR.MINOR.PATCH` tag. The workflow:

1. Validates that the selected workflow ref is `refs/heads/main` and the input
   is an exact stable semantic-version tag.
2. Resolves and checks out the tagged commit.
3. While holding the shared publication lock, determines whether a newer
   stable tag exists on `main`.
4. Runs the same quality checks.
5. Calls the same container publication script with the tag version and tagged
   commit. A superseded recovery publishes only the immutable exact-version
   and full-SHA tags; recovery of the newest stable tag retains all stable
   aliases.
6. Creates the missing GitHub Release with generated notes only after image
   publication succeeds.

Recovery rejects a non-`main` workflow ref, an absent tag, a prerelease tag, or
a tag that does not point to a commit on `main`. Rerunning recovery for a
release that already exists fails without modifying that release, preventing
accidental duplicate release publication.

The automated path cannot rely on the recovery workflow's former tag-push
trigger: GitHub intentionally suppresses ordinary workflow runs caused by
events created with `GITHUB_TOKEN`. A personal access token could bypass that
suppression, but this design avoids the additional long-lived credential.

## Concurrency

Pull-request CI continues to cancel superseded runs for the same pull request.
Pushes to `main` that can release are serialized and are not cancelled once
publication can begin. This prevents two main-branch runs from calculating and
publishing competing versions from the same prior tag.

The release job always fetches complete history and current tags immediately
before semantic-release runs. semantic-release remains the only component that
calculates the next version.

## Error handling

- A failed Python, frontend, or non-publishing container check prevents
  semantic-release from running.
- A semantic-release configuration, authentication, or commit-analysis failure
  prevents all publication.
- A non-release commit set exits successfully and publishes nothing.
- An invalid version or commit passed to the container script fails before any
  Docker command.
- A failed GHCR build or push prevents GitHub Release creation and is repaired
  through the exact-tag recovery workflow.
- A GitHub Release failure after a successful image push leaves an image and
  tag that the same recovery workflow can complete.
- No failure path writes a release commit or modifies project manifests.

## Tests

Repository-level workflow contract tests cover:

- CI triggers and read-only default permissions.
- The release job's `main`-push condition, job dependencies, and narrowly
  scoped write permissions.
- Full-history checkout, locked npm installation, and execution of the local
  semantic-release binary.
- semantic-release branch, tag format, plugin selection, and container-before-
  GitHub plugin ordering.
- The absence of npm publication, version-file updates, and release commits.
- Manual recovery inputs, tag validation, main-history validation, dependency
  chain, and publication ordering.

Focused container publisher tests cover:

- Stable image tag calculation for representative major, minor, and patch
  versions.
- Exact full-SHA tagging.
- Rejection of malformed versions, prerelease versions, and malformed commit
  identifiers.
- Construction of the multi-platform Buildx invocation without contacting a
  registry.

The existing workflow, packaging, Python, frontend, type-check, and build test
suites remain required. Documentation is reviewed for the automatic normal
path, non-release commit behavior, immutable digest lookup, and recovery
procedure.

## Documentation changes

The deployment guide will replace manual tag creation instructions with the
automatic `main` release policy and Conventional Commit examples. It will
explain which commit types release, where to find the immutable image digest,
and how an authorized operator invokes exact-tag recovery.

The guide will also state that `pyproject.toml` is not the runtime release
version and that Git tags plus GitHub Releases are the authoritative version
history.

## Success criteria

- A successful qualifying push to `main` creates exactly one stable semantic
  version without human version selection.
- The matching multi-platform GHCR image is available under all required tags
  before the GitHub Release is published.
- GitHub Release notes are generated from the Conventional Commits since the
  previous release.
- A successful non-release push to `main` creates no image, tag, or GitHub
  Release.
- Normal publication uses only the built-in `GITHUB_TOKEN`.
- A partial release can be completed safely from its exact existing tag.
- No automated commit, npm publication, Python publication, changelog file, or
  manifest version update occurs.

## References

- [semantic-release release lifecycle](https://github.com/semantic-release/semantic-release)
- [semantic-release configuration](https://semantic-release.gitbook.io/semantic-release/usage/configuration)
- [semantic-release plugins](https://semantic-release.gitbook.io/semantic-release/usage/plugins)
- [semantic-release GitHub Actions recipe](https://semantic-release.gitbook.io/semantic-release/recipes/ci-configurations/github-actions)
- [GitHub `GITHUB_TOKEN` event behavior](https://docs.github.com/en/actions/concepts/security/github_token)
