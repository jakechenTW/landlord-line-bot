# GitHub CI and Release Design

## Goal

Add GitHub Actions automation that validates every proposed change and publishes
production container releases from semantic-version tags.

## Workflow architecture

Use two entry workflows with separate responsibilities and one reusable quality
workflow:

- `.github/workflows/ci.yml` is a read-only quality gate for pull requests and
  pushes to `main`.
- `.github/workflows/release.yml` is a tag-triggered release pipeline for tags
  matching `v*.*.*`. It validates the same source revision, publishes the
  production image to GitHub Container Registry (GHCR), and creates a GitHub
  Release only after validation and image publication succeed.
- `.github/workflows/_quality.yml` contains the shared Python and frontend jobs
  called by both entry workflows, preventing their validation commands from
  drifting apart.

Keeping the workflows separate makes the release-only `packages: write` and
`contents: write` permissions easy to audit. Both workflows use concurrency
groups so superseded CI runs are cancelled while releases are never cancelled
mid-publication.

## Continuous integration

CI runs on GitHub-hosted Ubuntu runners and uses the versions already declared
by the repository:

- Python 3.13 with dependencies installed from `uv.lock` using a frozen sync.
- Node.js with dependencies installed from `package-lock.json` using `npm ci`.

The quality gate runs:

1. `uv run playwright install --with-deps chromium`
2. `uv run ruff check .`
3. `uv run mypy apps`
4. `uv run pytest`
5. `npm test`
6. `npm run typecheck`
7. `npm run build`
8. A Docker BuildKit build of the production `Dockerfile` without pushing.

Python and Node work are separate jobs so failures are easy to identify and
independent checks can run concurrently. The Docker build depends on both
language jobs and proves the exact production packaging path after all source
checks pass. Dependency and Docker layer caches reduce repeated work.

The workflow uses least-privilege `contents: read` permissions. GitHub and
Docker actions are referenced by stable major versions. `astral-sh/setup-uv`
is pinned to the immutable commit for v8.1.0 because that project does not
publish a movable `v8` major tag.

## Release behavior

A pushed tag matching `v*.*.*`, such as `v1.2.3`, starts the release workflow.
The workflow rejects malformed semantic versions before publication; the
trigger glob is only an initial filter because GitHub tag filters are not full
regular expressions.

The validation jobs run the same Python and Node quality commands as CI. After
validation succeeds, the image job:

1. Logs in to `ghcr.io` with the built-in `GITHUB_TOKEN`.
2. Builds the existing production `Dockerfile` for `linux/amd64` and
   `linux/arm64`.
3. Pushes the image to the canonical lowercase repository
   `ghcr.io/jakechentw/landlord-line-bot`.
4. Applies the exact version tag, major/minor convenience tags, and an immutable
   Git SHA tag. It applies `latest` only for a stable release, not a prerelease.
5. Captures the pushed manifest digest in the job summary.

A final release job receives the pushed digest, creates a GitHub Release with
generated notes, and marks semantic-version prereleases accordingly. A failed
validation, build, or image push therefore cannot produce a release page that
points to a missing image. Because this job does not check out the repository,
it sets `GH_REPO` from `github.repository` so every GitHub CLI invocation has
deterministic repository context.

The release workflow defaults to `contents: read`. The image job receives only
`packages: write`, and the final release job receives only `contents: write`;
no long-lived registry credential or custom repository secret is required.

## Version and image contract

Release tags must follow semantic versioning:

```text
vMAJOR.MINOR.PATCH
vMAJOR.MINOR.PATCH-prerelease
```

For `v1.2.3`, the published image tags are:

```text
1.2.3
1.2
1
sha-<full-git-sha>
latest
```

For a prerelease such as `v1.2.3-rc.1`, the exact version and SHA tags are
published, but the `1`, `1.2`, and `latest` moving tags are not updated. The
GitHub Release is marked as a prerelease.

The deployment guide continues to recommend deploying by digest. It will
document how to push a tag and where to copy the resulting GHCR digest.

## Failure handling and security

- Workflows never load production application secrets.
- Pull-request CI has no write permissions and does not publish artifacts.
- Release publication occurs only for tags in this repository, not pull
  requests or forks.
- Every release stage depends explicitly on the preceding validation stage.
- Action versions and workflow permissions remain explicit and testable.

## Testing and acceptance

Repository tests parse the machine-readable workflow files with PyYAML and
assert:

- CI triggers on pull requests and pushes to `main`.
- Releases trigger only on `v*.*.*` tags.
- CI has read-only permissions.
- Release publication has `packages: write` and `contents: write`.
- All required Python, Node, and Docker commands are present.
- The release build targets AMD64 and ARM64 and pushes to the expected GHCR
  repository.
- The canonical lowercase GHCR image name is propagated to metadata, the image
  summary, and release notes without deriving it from mixed-case repository
  metadata.
- GitHub Release creation depends on successful validation and image
  publication, and the final job gives GitHub CLI explicit repository context.

Human-facing deployment prose is reviewed directly instead of being locked to
exact wording by brittle text assertions.

Local verification runs the workflow contract tests, the complete Python test
suite, Ruff, mypy, npm tests, npm typechecking, the frontend build, and a local
Docker build. GitHub is the final integration environment for hosted-runner
syntax, registry publication, and release creation.

## Documentation

Update `docs/operations/deployment.md` with:

- CI trigger and quality-gate behavior.
- The semantic-version tag command that starts a release.
- GHCR image tag and digest behavior.
- Required repository setting that permits GitHub Actions to write packages and
  contents with `GITHUB_TOKEN`.
- A reminder to use protected tags or restricted tag creation for production
  release authority.
